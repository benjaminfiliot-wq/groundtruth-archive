import os
import shutil
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from groundtruth import providers
from groundtruth.api import create_app
from groundtruth.cache import CampaignCache
from groundtruth.retrieval import DEFAULT_HYBRID, VECTOR_SCOPE
from groundtruth.storage import database_path
from groundtruth.vectors import CASES, DIMENSIONS, FAILURES, PgvectorStore, model_collection, vector_store

from conftest import FIXTURES, eventually, finished_run

pytestmark = pytest.mark.postgres


@pytest.fixture
def postgres(monkeypatch):
    url = os.getenv("GROUNDTRUTH_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("GROUNDTRUTH_TEST_POSTGRES_URL absent")
    try:
        connection = psycopg.connect(url, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres indisponible")
    with connection:
        available = connection.execute(
            "SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"
        ).fetchone()
        if not available:
            pytest.skip("Extension pgvector indisponible")
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
    schema = f"gt_test_{uuid4().hex}"
    with psycopg.connect(url) as connection:
        connection.execute(psycopg.sql.SQL("CREATE SCHEMA {}").format(psycopg.sql.Identifier(schema)))
    monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema},public")
    monkeypatch.setenv("GROUNDTRUTH_DATABASE_URL", url)
    try:
        yield url
    finally:
        monkeypatch.delenv("PGOPTIONS")
        with psycopg.connect(url) as connection:
            connection.execute(psycopg.sql.SQL("DROP SCHEMA {} CASCADE").format(psycopg.sql.Identifier(schema)))


def test_postgres_api_cache_and_failure_index(postgres, tmp_path, monkeypatch):
    assert database_path() == postgres
    cache = CampaignCache(database_path())
    assert cache.get("fictif") is None
    assert cache.put("fictif", "première sortie", 0.123456789) == ("première sortie", 0.123456789)
    assert cache.put("fictif", "autre sortie", 2) == cache.get("fictif") == ("première sortie", 0.123456789)

    vector = [1.0] + [0.0] * (DIMENSIONS - 1)
    monkeypatch.setattr(providers, "embed_documents", lambda texts, **kwargs: [vector for _ in texts])
    monkeypatch.setattr(providers, "embed_query", lambda texts, **kwargs: [vector for _ in texts])
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    targets = tmp_path / "targets"
    targets.mkdir()
    for name in ("baseline.yaml", "candidate.yaml"):
        shutil.copyfile(FIXTURES / name, targets / name)

    with TestClient(create_app(tmp_path)) as client:
        run = client.post("/runs", json={
            "pack": "fictif", "baseline": "baseline.yaml", "candidate": "candidate.yaml", "repeats": 1,
        }).json()["id"]
        assert finished_run(client, run)["verdict"]["decision"] == "BLOCK"
        assert client.post("/reviews", json={"run_id": run, "case_id": "voyant", "label": "ko"}).json()["id"] == 1
        assert client.get("/reviews/queue").status_code == 200
        store = vector_store()
        assert isinstance(store, PgvectorStore)
        collection = model_collection(FAILURES, providers.embedding_model())
        key, = eventually(lambda: store.indexed_keys(collection, VECTOR_SCOPE))
        assert key.startswith(f"{run}:voyant:")
        result, = client.get("/search", params={"q": "voyant"}).json()
        assert result["payload"]["run_id"] == run
        # Premier rang des deux classements (BM25 et vecteurs) : poids / (k + 1) pour chacun, avec le réglage livré.
        expected = (DEFAULT_HYBRID.lexical_weight + DEFAULT_HYBRID.vector_weight) / (DEFAULT_HYBRID.rrf_k + 1)
        assert result["rrf_score"] == pytest.approx(expected)
        assert not (tmp_path / "data").exists()


def test_pgvector_upsert_scope_and_cosine(postgres):
    store = PgvectorStore(postgres)
    left = [1.0] + [0.0] * (DIMENSIONS - 1)
    right = [0.0, 1.0] + [0.0] * (DIMENSIONS - 2)
    store.upsert(CASES, "pack", "proche", right)
    store.upsert(CASES, "pack", "proche", left)
    store.upsert(CASES, "pack", "loin", right)
    store.upsert(CASES, "autre", "hors-pack", left)
    assert store.indexed_keys(CASES, "pack") == {"proche", "loin"}
    assert store.search(CASES, "pack", left, threshold=0.9, limit=2) == ["proche"]
    assert store.search(CASES, "pack", left, threshold=-1, limit=2, keys={"loin"}) == ["loin"]
