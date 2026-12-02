import os
from math import hypot, isfinite
from typing import Protocol
from uuid import NAMESPACE_URL, uuid5

import httpx
from qdrant_client import QdrantClient, models

from . import providers

DIMENSIONS = 1024
CASES = "gt_cases"
FAILURES = "gt_failures"


class VectorStore(Protocol):
    def upsert(self, collection: str, scope: str, key: str, vector: list[float]) -> None: ...

    def search(self, collection: str, scope: str, vector: list[float], *,
               threshold: float, limit: int) -> list[str]: ...


class MemoryStore:
    def __init__(self):
        self.vectors = {}

    def upsert(self, collection, scope, key, vector):
        norm = hypot(*vector)
        self.vectors.setdefault((collection, scope), {})[key] = [
            value / norm for value in vector
        ]

    def search(self, collection, scope, vector, *, threshold, limit):
        norm = hypot(*vector)
        matches = []
        for key, stored in self.vectors.get((collection, scope), {}).items():
            score = sum(left * right / norm for left, right in zip(stored, vector, strict=True))
            if score >= threshold:
                matches.append((score, key))
        return [key for _, key in sorted(matches, key=lambda match: (-match[0], match[1]))[:limit]]


class QdrantStore:
    def __init__(self, client: QdrantClient):
        self.client = client
        for name in (CASES, FAILURES):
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

    def upsert(self, collection, scope, key, vector):
        point_id = str(uuid5(NAMESPACE_URL, f"{len(scope)}:{scope}{key}"))
        self.client.upsert(collection, [models.PointStruct(
            id=point_id, vector=vector, payload={"scope": scope, "key": key},
        )])

    def search(self, collection, scope, vector, *, threshold, limit):
        result = self.client.query_points(
            collection, query=vector, score_threshold=threshold, limit=limit,
            query_filter=models.Filter(must=[models.FieldCondition(
                key="scope", match=models.MatchValue(value=scope),
            )]),
            search_params=models.SearchParams(exact=True),
        )
        return [point.payload["key"] for point in result.points]


def vector_store() -> VectorStore:
    url = os.getenv("GROUNDTRUTH_QDRANT_URL")
    return QdrantStore(QdrantClient(url=url)) if url else MemoryStore()


def embeddings(texts: list[str]) -> list[list[float]] | None:
    try:
        vectors = providers.embed(texts)
        if len(vectors) == len(texts) and all(
            len(vector) == DIMENSIONS and all(isfinite(x) for x in vector) and hypot(*vector) > 0
            for vector in vectors
        ):
            return vectors
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return None
