import asyncio
import json
from contextlib import closing
from math import ceil
from pathlib import Path

import httpx
import pytest
from qdrant_client import QdrantClient

from groundtruth import providers
from groundtruth.cache import cache_key
from groundtruth.checks import evaluate
from groundtruth.cli import main
from groundtruth.embed_benchmark import paired_hybrid_intervals, ranking_metrics
from groundtruth.models import Case, Check
from groundtruth.ragas_metrics import OllamaTransport
from groundtruth.retrieval import Document, semantic_ranking
from groundtruth.vectors import CASES, DIMENSIONS, QdrantStore, model_collection

ROOT = Path(__file__).resolve().parents[2]
QWEN = "qwen3-embedding:0.6b"
VECTOR = [1.0] + [0.0] * (DIMENSIONS - 1)
QWEN_OPTIONS = {"num_ctx": 2048}


def test_default_embedding_model(monkeypatch):
    monkeypatch.delenv("GROUNDTRUTH_EMBED_MODEL", raising=False)
    assert providers.embedding_model() == QWEN


def test_model_separates_cache_and_retrieval_collections(monkeypatch, baseline):
    requests = []

    def post(url, *, json, timeout):
        requests.append(json)
        return httpx.Response(200, json={"embeddings": [VECTOR] * len(json["input"])},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    with closing(QdrantClient(":memory:")) as client:
        monkeypatch.setattr("groundtruth.retrieval.vector_store",
                            lambda *, model: QdrantStore(client, model=model))
        documents = [Document("cas", "document fictif", {})]
        monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3:latest")
        bge_key = cache_key(baseline, "test", "source", 0)
        assert semantic_ranking("requête fictive", documents, CASES, limit=1) == ["cas"]
        monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
        assert cache_key(baseline, "test", "source", 0) != bge_key
        assert semantic_ranking("requête fictive", documents, CASES, limit=1) == ["cas"]
        assert client.count(CASES).count == 1
        assert client.count(model_collection(CASES, QWEN)).count == 1
        assert semantic_ranking("autre requête", documents, CASES, limit=1) == ["cas"]

    assert requests == [
        {"model": "bge-m3", "input": ["requête fictive"]},
        {"model": "bge-m3", "input": ["document fictif"]},
        {"model": QWEN, "options": QWEN_OPTIONS,
         "input": [f"Instruct: {providers.RETRIEVAL_TASK}\nQuery: requête fictive"]},
        {"model": QWEN, "options": QWEN_OPTIONS, "input": ["document fictif"]},
        {"model": QWEN, "options": QWEN_OPTIONS,
         "input": [f"Instruct: {providers.RETRIEVAL_TASK}\nQuery: autre requête"]},
    ]


def test_ranking_metrics_include_missing_relevant_documents():
    assert ranking_metrics(["zero", "a", "other"], ["a", "b"]) == pytest.approx({
        "recall_at_5": 0.5, "mrr_at_10": 0.5, "ndcg_at_10": 0.3868528072,
    })


def test_symmetric_semantic_check_uses_configured_model_without_instruction(monkeypatch, pack):
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)

    def post(url, *, json, timeout):
        assert json == {"model": QWEN, "options": QWEN_OPTIONS,
                        "input": ["sortie fictive", "référence fictive"]}
        return httpx.Response(200, json={"embeddings": [VECTOR, VECTOR]},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    case = Case(id="test", task="test", input="entrée", reference="référence fictive")
    check = Check(type="semantic_similarity", min=0.9)
    assert evaluate(check, "sortie fictive", case, pack, ollama=True, judge=None).passed is True


def test_ragas_formats_original_and_generated_questions(monkeypatch):
    seen = []

    async def handle(self, request):
        assert request.url.path == "/api/embed"
        body = json.loads(request.content)
        assert body["options"] == QWEN_OPTIONS
        seen.append(body["input"])
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0]], "prompt_eval_count": 8})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)

    async def send():
        async with httpx.AsyncClient(transport=OllamaTransport()) as client:
            for inputs in ("originale", ["générée"]):
                response = await client.post("http://localhost:11434/v1/embeddings",
                                             json={"model": QWEN, "input": inputs})
                assert response.json()["data"] == [{"object": "embedding", "index": 0, "embedding": [1.0, 0.0]}]
                assert response.json()["usage"]["total_tokens"] == 8

    asyncio.run(send())
    prefix = "Instruct: Find questions with the same intent.\nQuery: "
    assert seen == [prefix + "originale", [prefix + "générée"]]


def test_cli_measures_both_rankings_without_k2(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(providers, "embed_documents", lambda texts, **kwargs: [VECTOR] * len(texts))

    def get(url, *, timeout):
        assert url.endswith("/api/ps")
        return httpx.Response(200, json={"models": [
            {"name": QWEN, "digest": "fictif", "size": 20, "size_vram": 15},
        ]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    report = tmp_path / "report.json"
    assert main(["bench-embed", "--model", QWEN, "--repeats", "1", "--out", str(report)]) == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data == json.loads(capsys.readouterr().out)
    assert data["queries"] >= 40
    assert data["memory"]["host_bytes_estimate"] == 5
    assert data["metrics"].keys() == {"vector", "hybrid"}
    assert len(data["latency"]["queries"]["samples_ms"]) == ceil(data["queries"] / data["batch_size"])


def test_paired_bootstrap_uses_matching_queries():
    def report(scores):
        return {
            "fixture_sha256": "jeu", "corpus_sha256": "corpus",
            "results": [{"text": query, "relevant": [query], "negative": "autre",
                         "hybrid": {"ndcg_at_10": score, "mrr_at_10": score}}
                        for query, score in scores],
        }

    reference = report([("a", 0.25), ("b", 0.5)])
    candidate = report([("b", 0.75), ("a", 0.5)])
    assert paired_hybrid_intervals(reference, candidate, samples=20) == {
        key: {"delta": 0.25, "ci95": [0.25, 0.25]} for key in ("ndcg_at_10", "mrr_at_10")
    }
    candidate["results"][0]["negative"] = "étiquette modifiée"
    with pytest.raises(ValueError, match="annotations différentes"):
        paired_hybrid_intervals(reference, candidate, samples=20)
