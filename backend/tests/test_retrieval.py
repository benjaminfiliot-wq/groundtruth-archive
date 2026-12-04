import json
import shutil

from fastapi.testclient import TestClient

from groundtruth import k2, providers
from groundtruth.agents import Reasoner, design_proposals
from groundtruth.api import create_app
from groundtruth.cli import main
from groundtruth.retrieval import Document, bm25, fuse, search_documents
from groundtruth.storage import database_path
from groundtruth.vectors import DIMENSIONS, FAILURES, vector_backend

from conftest import FIXTURES


def test_bm25_and_rrf():
    docs = [Document("a", "Défaut de voyant", {}), Document("b", "Visite fictive", {})]
    assert bm25("DEFAUT", docs) == ["a"]
    ranking, scores = fuse(["a", "b"], ["c", "b"])
    assert ranking == ["b", "a", "c"]
    assert scores["b"] == 2 / 62


def test_hybrid_reranking_and_invalid_json(monkeypatch):
    docs = [Document("lex", "défaut", {}), Document("vec", "voyant", {})]
    query_vector = [1.0] + [0.0] * (DIMENSIONS - 1)
    other_vector = [0.0, 1.0] + [0.0] * (DIMENSIONS - 2)
    monkeypatch.setattr(providers, "embed_documents", lambda texts, **kwargs: [
        other_vector if text == "défaut" else query_vector for text in texts
    ])
    before = search_documents("DEFAUT", FAILURES, docs)
    assert [item["id"] for item in before] == ["lex", "vec"]
    # Réglage par défaut : k = 10, poids 1 pour BM25 et 10 pour les vecteurs.
    assert before[0]["rrf_score"] == 1 / 11 + 10 / 12
    assert before[1]["rrf_score"] == 10 / 11

    def chat(profile, messages, *, json_format):
        assert profile.model == "ifm/k2-horizon:0.9b"
        assert json_format and profile.think is False and profile.options["num_predict"] == 256
        assert json.loads(messages[1]["content"])["documents"] == ["défaut", "voyant"]
        return '{"scores":[2,9]}'

    monkeypatch.setenv("GROUNDTRUTH_RERANKER", "k2")
    monkeypatch.setattr(k2, "chat", chat)
    assert [item["id"] for item in search_documents("DEFAUT", FAILURES, docs)] == ["vec", "lex"]
    monkeypatch.setattr(k2, "chat", lambda *args, **kwargs: '{"scores":[true,11]}')
    assert [item["rerank_score"] for item in search_documents("DEFAUT", FAILURES, docs)] == [10, 0]


def test_search_api_and_cli_share_saved_failures(tmp_path, capsys):
    args = [
        "compare", "--pack", str(FIXTURES / "pack"), "--repeats", "1",
        "--baseline", str(FIXTURES / "baseline.yaml"),
    ]
    assert main([*args, "--candidate", str(FIXTURES / "baseline.yaml")]) == 0
    assert main([*args, "--candidate", str(FIXTURES / "candidate.yaml")]) == 1
    run_id = capsys.readouterr().err.strip().split()[-1]
    assert main(["search", "--q", "VOYANT", "--k", "2"]) == 0
    results = json.loads(capsys.readouterr().out)
    result, = results
    assert result["payload"]["run_id"] == run_id
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/search", params={"q": "VOYANT", "k": 2}).json() == results
        assert client.get("/search", params={"q": " ", "k": 2}).status_code == 422
        assert client.get("/search", params={"q": "x", "collection": "inconnue"}).status_code == 422


def test_warn_history_reaches_both_agents(tmp_path, capsys, monkeypatch, pack):
    directory = tmp_path / "pack"
    shutil.copytree(FIXTURES / "pack", directory)
    with (directory / "pack.yaml").open("a", encoding="utf-8") as file:
        file.write("\nthresholds: {block_on_critical: false}\n")
    args = [
        "compare", "--pack", str(directory), "--repeats", "1",
        "--baseline", str(FIXTURES / "baseline.yaml"), "--candidate", str(FIXTURES / "candidate.yaml"),
    ]
    assert main(args) == 0
    past_run = capsys.readouterr().err.strip().split()[-1]
    contexts = []

    def ask(_reasoner, _instructions, data, **_options):
        if "echecs_anterieurs" in data:
            contexts.append(data["echecs_anterieurs"])

    monkeypatch.setattr(Reasoner, "ask", ask)
    assert main([*args, "--analyze"]) == 0
    design_proposals(directory, pack, 1, logs=["voyant"], db=database_path())
    assert len(contexts) == 2
    for examples in contexts:
        assert any(item["payload"]["run_id"] == past_run for item in examples)
        assert all(item["payload"]["decision"] == "WARN" for item in examples)


def test_vector_backend_precedence(monkeypatch):
    assert vector_backend() == "memory"
    monkeypatch.setenv("GROUNDTRUTH_DATABASE_URL", "postgresql://localhost/fictif")
    assert vector_backend() == "pgvector"
    monkeypatch.setenv("GROUNDTRUTH_QDRANT_URL", "http://localhost:6333")
    assert vector_backend() == "qdrant"
    monkeypatch.setenv("GROUNDTRUTH_VECTOR_BACKEND", "memory")
    assert vector_backend() == "memory"
