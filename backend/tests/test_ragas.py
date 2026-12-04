import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from groundtruth import providers, ragas_metrics
from groundtruth.benchmark import benchmark
from groundtruth.cache import cache_key
from groundtruth.checks import evaluate
from groundtruth.engine import run_campaign
from groundtruth.models import Case, Check, Target, load_pack, load_target


ROOT = Path(__file__).resolve().parents[2]


def test_support_pack_benchmark(monkeypatch):
    def unexpected_probe():
        pytest.fail("La cible stub ne doit pas solliciter Ollama")

    monkeypatch.setattr(providers, "ollama_available", unexpected_probe)
    monkeypatch.setenv("GROUNDTRUTH_JUDGE_MODEL", "juge-fictif")
    directory = ROOT / "packs" / "support-rag"
    pack = load_pack(directory)
    corpus = "\n".join(path.read_text(encoding="utf-8") for path in (directory / "corpus").glob("*.md"))
    assert len(pack.cases) >= 10
    assert all(passage in corpus for case in pack.cases for passage in case.context)
    target = load_target(str(ROOT / "targets" / "stub-v1.yaml"))
    campaign = run_campaign(pack, target, repeats=1)
    assert all(case.rate == 1 for case in campaign.cases)
    assert all(
        check.passed is None
        for case in campaign.cases for repeat in case.repeats for check in repeat.checks
        if check.type.startswith("ragas_")
    )
    results = benchmark(pack, target)
    assert {item["id"]: item["regressed_cases"] for item in results["mutations"] if item["detected"]} == {
        "contexte-ignore": [case.id for case in pack.cases if "reponse-absente" not in case.tags],
        "top-k-reduit": ["sync"],
        "reponse-sans-source": ["hors-ligne", "xlsx"],
    }
    assert results["block"]["false_positives"] == results["block_or_warn"]["false_positives"] == 0
    assert results["block"]["recall"] == 1


def test_context_rendering_and_cache_key():
    target = Target(name="test", provider="ollama", model="k2", prompts={"default": "{input}\n{context}"})
    assert providers.render_prompt(target, "test", "{context}", ["{input}", "deux"]) == (
        "{context}\n{input}\n\n---\n\ndeux"
    )
    key = cache_key(target, "test", "question", 0, ["un", "deux"])
    assert key != cache_key(target, "test", "question", 0, ["deux", "un"])
    target.options["context_top_k"] = 1
    assert providers.visible_context(target, "test", ["un", "deux"]) == ["un"]
    assert cache_key(target, "test", "question", 0, ["un", "deux"]) == cache_key(
        target, "test", "question", 0, ["un", "trois"]
    )
    target.prompts["default"] = "{input}"
    assert providers.visible_context(target, "test", ["un"]) == []


@pytest.mark.parametrize("min_score", [None, -0.01, 1.01, float("nan")])
def test_ragas_threshold_range(min_score):
    with pytest.raises(ValidationError):
        Check(type="ragas_faithfulness", min=min_score)


def test_ragas_judge_selection_and_visible_context(monkeypatch):
    pack = load_pack(ROOT / "packs" / "support-rag")
    case = next(case for case in pack.cases if case.id == "sync")
    pack = pack.model_copy(update={"cases": [case]})
    target = load_target(str(ROOT / "targets" / "k2-v1-09b.yaml"))
    target.options["context_top_k"] = 1
    monkeypatch.setattr(providers, "generate", lambda *args: case.reference)
    monkeypatch.setattr(providers, "ollama_available", lambda: True)
    used = []

    def score(kind, output, evaluated, model):
        used.append((evaluated.context, model))
        return 0.65

    monkeypatch.setattr(ragas_metrics, "score", score)
    monkeypatch.setenv("GROUNDTRUTH_JUDGE_MODEL", "juge-environnement")
    result = run_campaign(pack, target, repeats=1, judge="juge-cli", no_cache=True).as_json()
    checks = result["cases"][0]["repeats"][0]["checks"][-3:]
    assert [check["passed"] for check in checks] == [False, True, True]
    assert [check["score"] for check in checks] == [0.65] * 3
    assert used == [(case.context[:1], "juge-cli")] * 3
    monkeypatch.delenv("GROUNDTRUTH_JUDGE_MODEL")
    used.clear()
    run_campaign(pack, target, repeats=1, judge="juge-cli", no_cache=True)
    assert used == [(case.context[:1], "juge-cli")] * 3


@pytest.mark.parametrize(("kind", "replies", "expected"), [
    ("ragas_faithfulness", [
        {"statements": ["Exporter en CSV."]},
        {"statements": [{"statement": "Exporter en CSV.", "reason": "Présent", "verdict": 1}]},
    ], 1),
    ("ragas_answer_relevancy", [{"question": "Quel format ?", "noncommittal": 0}] * 3, 1),
    ("ragas_context_precision", [{"reason": "Hors sujet", "verdict": 0}, {"reason": "Utile", "verdict": 1}], 0.5),
])
def test_ragas_scores_via_ollama_openai_api(monkeypatch, kind, replies, expected):
    pytest.importorskip("ragas")
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    responses = iter(replies)
    paths = []

    def respond(request):
        assert str(request.url).startswith("http://localhost:11434/v1/")
        paths.append(request.url.path)
        body = json.loads(request.content)
        if request.url.path.endswith("/embeddings"):
            assert body["model"] == "bge-m3"
            inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
            return httpx.Response(200, json={"data": [
                {"object": "embedding", "index": index, "embedding": [1.0, 0.0]}
                for index in range(len(inputs))
            ]})
        assert body["model"] == "ifm/k2-horizon:0.9b"
        assert body["reasoning_effort"] == "none"
        assert body["max_tokens"] == 512
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": json.dumps(next(responses)),
            }}],
        })

    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    async def transport(_self, request):
        return respond(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    case = Case(id="test", task="support", input="Quel format ?", reference="CSV",
                context=["Projets archivés.", "Exporter en CSV."])
    assert ragas_metrics.score(kind, "Exporter en CSV.", case, "ifm/k2-horizon:0.9b") == pytest.approx(expected)
    assert paths.count("/v1/chat/completions") == len(replies)
    assert paths.count("/v1/embeddings") == (2 if kind == "ragas_answer_relevancy" else 0)


@pytest.mark.parametrize("status", [None, 404])
def test_ragas_skips_unavailable_judge(monkeypatch, pack, status):
    pytest.importorskip("ragas")

    def unavailable(request):
        if status is None:
            raise httpx.ConnectError("indisponible", request=request)
        return httpx.Response(status, json={"error": {"message": "Modèle absent"}})

    monkeypatch.setattr(ragas_metrics, "OllamaTransport", lambda _profile: httpx.MockTransport(unavailable))
    case = pack.cases[0].model_copy(update={"context": ["Cobalt."]})
    check = Check(type="ragas_faithfulness", min=0.5)
    assert evaluate(check, "Cobalt.", case, pack, ollama=True, judge="juge-fictif").passed is None


def test_juge_ragas_sans_reflexion(monkeypatch):
    from groundtruth.ragas_metrics import with_reasoning

    monkeypatch.delenv("GROUNDTRUTH_AGENT_THINK", raising=False)
    assert with_reasoning({"model": "k2"}) == {"model": "k2", "reasoning_effort": "none"}
    assert with_reasoning({"model": "k2", "reasoning_effort": "high"})["reasoning_effort"] == "high"
    monkeypatch.setenv("GROUNDTRUTH_AGENT_THINK", "true")
    assert "reasoning_effort" not in with_reasoning({"model": "k2"})


def test_transport_ollama_ajoute_reasoning_effort(monkeypatch):
    import asyncio

    from groundtruth import ragas_metrics

    monkeypatch.delenv("GROUNDTRUTH_AGENT_THINK", raising=False)
    sent = []

    async def fake_send(self, request):
        assert int(request.headers["content-length"]) == len(request.content)
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"choices": [], "usage": {}})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", fake_send)
    transport = ragas_metrics.OllamaTransport()
    for path in ("/v1/chat/completions", "/v1/embeddings"):
        request = httpx.Request("POST", f"http://ollama:11434{path}", json={"model": "k2", "input": "x"})
        asyncio.run(transport.handle_async_request(request))
    (_, chat), (_, embed) = sent
    assert chat == {"model": "k2", "input": "x", "reasoning_effort": "none"}
    assert "reasoning_effort" not in embed
