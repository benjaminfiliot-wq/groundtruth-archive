import json
import os
from hashlib import sha256
from math import hypot, isfinite
from typing import Protocol
from uuid import NAMESPACE_URL, uuid5

import httpx
from qdrant_client import QdrantClient, models

from . import providers
from .storage import schema_connection, connect

DIMENSIONS = 1024
CASES = "gt_cases"
FAILURES = "gt_failures"


def model_collection(collection: str, model: str) -> str:
    if model == providers.LEGACY_EMBED_MODEL:
        return collection
    identity = model
    if providers.is_qwen_embedding(model):
        identity = f"{model}\nnum_ctx={providers.QWEN_EMBED_CONTEXT}"
    return f"{collection}_{sha256(identity.encode()).hexdigest()}"


class VectorStore(Protocol):
    def upsert(self, collection: str, scope: str, key: str, vector: list[float],
               payload: dict | None = None) -> None: ...

    def indexed_keys(self, collection: str, scope: str) -> set[str]: ...

    def search(self, collection: str, scope: str, vector: list[float], *,
               threshold: float, limit: int, keys: set[str] | None = None) -> list[str]: ...


class MemoryStore:
    def __init__(self):
        self.vectors = {}

    def upsert(self, collection, scope, key, vector, payload=None):
        norm = hypot(*vector)
        self.vectors.setdefault((collection, scope), {})[key] = [
            value / norm for value in vector
        ]

    def indexed_keys(self, collection, scope):
        return set(self.vectors.get((collection, scope), {}))

    def search(self, collection, scope, vector, *, threshold, limit, keys=None):
        norm = hypot(*vector)
        matches = []
        for key, stored in self.vectors.get((collection, scope), {}).items():
            if keys is not None and key not in keys:
                continue
            score = sum(left * right / norm for left, right in zip(stored, vector, strict=True))
            if score >= threshold:
                matches.append((score, key))
        return [key for _, key in sorted(matches, key=lambda match: (-match[0], match[1]))[:limit]]


class QdrantStore:
    def __init__(self, client: QdrantClient, *, model=providers.LEGACY_EMBED_MODEL):
        self.client = client
        for collection in (CASES, FAILURES):
            name = model_collection(collection, model)
            if not client.collection_exists(name):
                try:
                    client.create_collection(
                        name, vectors_config=models.VectorParams(
                            size=DIMENSIONS, distance=models.Distance.COSINE,
                        ),
                    )
                except Exception:
                    if not client.collection_exists(name):
                        raise

    def upsert(self, collection, scope, key, vector, payload=None):
        point_id = str(uuid5(NAMESPACE_URL, f"{len(scope)}:{scope}{key}"))
        self.client.upsert(collection, [models.PointStruct(
            id=point_id, vector=vector, payload={**(payload or {}), "scope": scope, "key": key},
        )])

    @staticmethod
    def scope_filter(scope, keys=None):
        conditions = [models.FieldCondition(key="scope", match=models.MatchValue(value=scope))]
        if keys is not None:
            conditions.append(models.FieldCondition(key="key", match=models.MatchAny(any=sorted(keys))))
        return models.Filter(must=conditions)

    def indexed_keys(self, collection, scope):
        keys = set()
        offset = None
        while True:
            points, offset = self.client.scroll(
                collection, scroll_filter=self.scope_filter(scope), offset=offset,
                with_payload=["key"], limit=256,
            )
            keys.update(point.payload["key"] for point in points)
            if offset is None:
                return keys

    def search(self, collection, scope, vector, *, threshold, limit, keys=None):
        result = self.client.query_points(
            collection, query=vector, score_threshold=threshold, limit=limit,
            query_filter=self.scope_filter(scope, keys),
            search_params=models.SearchParams(exact=True),
        )
        return [point.payload["key"] for point in result.points]


class PgvectorStore:
    def __init__(self, database):
        self.database = database
        with schema_connection(database) as connection:
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
            connection.execute(f"""
                CREATE TABLE IF NOT EXISTS gt_vectors (
                    collection TEXT NOT NULL, id TEXT NOT NULL,
                    embedding vector({DIMENSIONS}) NOT NULL, payload JSONB NOT NULL,
                    PRIMARY KEY (collection, id)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS gt_vectors_cosine ON gt_vectors
                USING hnsw (embedding vector_cosine_ops)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS gt_vectors_scope ON gt_vectors
                (collection, (payload->>'scope'))
            """)

    def upsert(self, collection, scope, key, vector, payload=None):
        point_id = str(uuid5(NAMESPACE_URL, f"{len(scope)}:{scope}{key}"))
        with connect(self.database) as connection:
            connection.execute("""
                INSERT INTO gt_vectors (collection, id, embedding, payload)
                VALUES (?, ?, ?::vector, ?::jsonb)
                ON CONFLICT (collection, id) DO UPDATE
                SET embedding = excluded.embedding, payload = excluded.payload
            """, (collection, point_id, json.dumps(vector),
                  json.dumps({**(payload or {}), "scope": scope, "key": key})))

    def indexed_keys(self, collection, scope):
        with connect(self.database) as connection:
            return {row["key"] for row in connection.execute("""
                SELECT payload->>'key' AS key FROM gt_vectors
                WHERE collection = ? AND payload->>'scope' = ?
            """, (collection, scope))}

    def search(self, collection, scope, vector, *, threshold, limit, keys=None):
        encoded = json.dumps(vector)
        with connect(self.database) as connection:
            connection.execute("SET LOCAL hnsw.iterative_scan = strict_order")
            return [row["key"] for row in connection.execute("""
                SELECT payload->>'key' AS key FROM gt_vectors
                WHERE collection = ? AND payload->>'scope' = ?
                  AND (?::text[] IS NULL OR payload->>'key' = ANY(?::text[]))
                  AND (embedding <=> ?::vector) <= ?
                ORDER BY embedding <=> ?::vector LIMIT ?
            """, (collection, scope, sorted(keys) if keys is not None else None,
                  sorted(keys) if keys is not None else None,
                  encoded, 1 - threshold, encoded, limit))]


def vector_backend() -> str:
    qdrant_url = os.getenv("GROUNDTRUTH_QDRANT_URL")
    database = os.getenv("GROUNDTRUTH_DATABASE_URL")
    return os.getenv("GROUNDTRUTH_VECTOR_BACKEND") or (
        "qdrant" if qdrant_url else "pgvector" if database else "memory"
    )


def vector_store(*, model: str | None = None) -> VectorStore:
    backend = vector_backend()
    qdrant_url = os.getenv("GROUNDTRUTH_QDRANT_URL")
    database = os.getenv("GROUNDTRUTH_DATABASE_URL")
    if backend == "memory":
        return MemoryStore()
    if backend == "qdrant" and qdrant_url:
        return QdrantStore(QdrantClient(url=qdrant_url), model=model or providers.embedding_model())
    if backend == "pgvector" and database:
        return PgvectorStore(database)
    raise ValueError(f"Configuration du stockage vectoriel invalide : {backend}")


def valid_embeddings(vectors, count: int) -> bool:
    return len(vectors) == count and all(
        len(vector) == DIMENSIONS and all(isfinite(x) for x in vector) and hypot(*vector) > 0
        for vector in vectors
    )


def embeddings(texts: list[str], *, model: str | None = None, query=False) -> list[list[float]] | None:
    try:
        if query:
            vectors = providers.embed_query(texts, model=model)
        else:
            vectors = providers.embed_documents(texts, model=model)
        if valid_embeddings(vectors, len(texts)):
            return vectors
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return None
