import httpx
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from groundtruth import providers, telemetry
from groundtruth.api import create_app
from groundtruth.models import Target

from conftest import FIXTURES

OLLAMA_RESPONSE = {
    "model": "ifm/k2-horizon:0.9b",
    "message": {"role": "assistant", "content": '{"urgent": true}'},
    "prompt_eval_count": 200,
    "prompt_eval_duration": 500_000_000,  # 0,5 s -> 400 tokens/s
    "eval_count": 120,
    "eval_duration": 2_000_000_000,  # 2 s -> 60 tokens/s
    "load_duration": 100_000_000,
}


def sample(name, **labels):
    return telemetry.REGISTRY.get_sample_value(name, labels) or 0.0


def response(data, status=200):
    return httpx.Response(status, json=data, request=httpx.Request("POST", "http://ollama.invalid"))


@pytest.fixture
def spans():
    exporter = InMemorySpanExporter()
    telemetry.configure(exporter, force=True)
    yield exporter
    telemetry.configure(force=True)


@pytest.fixture
def ollama(monkeypatch):
    def serve(data=OLLAMA_RESPONSE, status=200):
        monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: response(data, status))

    return serve


def test_tokens_per_second_ignore_les_champs_inexploitables():
    assert telemetry.tokens_per_second(120, 2_000_000_000) == 60
    assert telemetry.tokens_per_second(0, 1) is None
    assert telemetry.tokens_per_second(10, 0) is None
    assert telemetry.tokens_per_second(None, 5) is None
    assert telemetry.tokens_per_second(10, None) is None


def test_appel_ollama_cree_un_span_et_des_metriques(spans, ollama):
    model = "ifm/k2-horizon:0.9b"
    before = {
        "read": sample("groundtruth_model_tokens_per_second_sum", model=model, phase="lecture"),
        "write": sample("groundtruth_model_tokens_per_second_sum", model=model, phase="ecriture"),
        "calls": sample("groundtruth_model_call_seconds_count", model=model),
    }
    ollama()
    assert providers.ollama_chat(model, [{"role": "user", "content": "Bonjour"}]) == '{"urgent": true}'

    (span,) = spans.get_finished_spans()
    attributes = span.attributes
    assert span.name == f"chat {model}"
    assert attributes["gen_ai.request.model"] == model
    assert attributes["gen_ai.system"] == "ollama"
    assert attributes["gen_ai.usage.input_tokens"] == attributes["gen_ai.usage.prompt_tokens"] == 200
    assert attributes["gen_ai.usage.output_tokens"] == attributes["gen_ai.usage.completion_tokens"] == 120
    assert attributes["groundtruth.prompt_eval_seconds"] == 0.5
    assert attributes["groundtruth.eval_seconds"] == 2.0
    assert attributes["groundtruth.prompt_tokens_per_second"] == 400
    assert attributes["groundtruth.tokens_per_second"] == 60
    assert attributes["groundtruth.load_seconds"] == 0.1

    assert sample("groundtruth_model_tokens_per_second_sum", model=model, phase="lecture") - before["read"] == 400
    assert sample("groundtruth_model_tokens_per_second_sum", model=model, phase="ecriture") - before["write"] == 60
    assert sample("groundtruth_model_call_seconds_count", model=model) - before["calls"] == 1


def test_reponse_sans_durees_ne_produit_pas_de_debit(spans, ollama):
    model = "sans-durees"
    ollama({"message": {"content": "ok"}, "eval_count": 5, "prompt_eval_count": 3})
    providers.ollama_chat(model, [])
    (span,) = spans.get_finished_spans()
    assert span.attributes["gen_ai.usage.output_tokens"] == 5
    assert "groundtruth.tokens_per_second" not in span.attributes
    assert sample("groundtruth_model_tokens_per_second_count", model=model, phase="ecriture") == 0
    assert sample("groundtruth_model_call_seconds_count", model=model) == 1


def test_erreur_http_marque_le_span_en_erreur_et_mesure_quand_meme(spans, ollama):
    model = "en-panne"
    ollama({"error": "boom"}, status=500)
    with pytest.raises(httpx.HTTPStatusError):
        providers.ollama_chat(model, [])
    (span,) = spans.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    assert sample("groundtruth_model_call_seconds_count", model=model) == 1


def test_embeddings_et_format_openai(spans, monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: response({
        "embeddings": [[0.1, 0.2]], "prompt_eval_count": 7, "total_duration": 1,
    }))
    assert providers.embed(["texte"]) == [[0.1, 0.2]]
    monkeypatch.setattr(httpx, "post", lambda *a, **k: response({
        "choices": [{"message": {"content": "salut"}}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 4},
    }))
    target = Target(name="x", provider="openai", model="m", base_url="http://llm.invalid")
    assert providers.generate(target, "default", "bonjour") == "salut"
    embedding, chat = spans.get_finished_spans()
    assert embedding.name == "embeddings bge-m3"
    assert embedding.attributes["gen_ai.usage.input_tokens"] == 7
    assert chat.attributes["gen_ai.system"] == "openai"
    assert chat.attributes["gen_ai.usage.output_tokens"] == 4


def test_le_fournisseur_stub_n_appelle_aucun_modele(spans, baseline):
    providers.generate(baseline, "tri", "voyant allume")
    assert spans.get_finished_spans() == ()


def test_otlp_seulement_si_endpoint_defini(monkeypatch):
    created = []

    def factory():
        created.append(1)
        return InMemorySpanExporter()

    monkeypatch.setattr(telemetry, "_otlp_exporter", factory)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    try:
        telemetry.configure(force=True)
        assert created == []
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector.invalid:4318")
        telemetry.configure(force=True)
        assert created == [1]
    finally:
        monkeypatch.undo()
        telemetry.configure(force=True)


def test_exporteur_otlp_reel_lit_l_endpoint_sans_reseau(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector.invalid:4318")
    exporter = telemetry._otlp_exporter()
    assert exporter._endpoint == "http://collector.invalid:4318/v1/traces"
    exporter.shutdown()


def test_campagne_decision_et_cache():
    verdict = {"decision": "WARN", "cache": {"hits": 12, "misses": 58}}
    before = {
        "warn": sample("groundtruth_decisions_total", decision="WARN"),
        "hits": sample("groundtruth_cache_hits_total"),
        "misses": sample("groundtruth_cache_misses_total"),
        "campaigns": sample("groundtruth_campaign_seconds_count", pack="p", target="t"),
    }
    assert telemetry.observe_campaign("p", "t", lambda *a, **k: verdict, 1, repeats=2) is verdict
    assert sample("groundtruth_decisions_total", decision="WARN") - before["warn"] == 1
    assert sample("groundtruth_cache_hits_total") - before["hits"] == 12
    assert sample("groundtruth_cache_misses_total") - before["misses"] == 58
    assert sample("groundtruth_campaign_seconds_count", pack="p", target="t") - before["campaigns"] == 1
    telemetry.record_verdict({"decision": "PASS"})  # sans cache : le contrat § 4.1 le permet


def test_route_metrics_apres_une_campagne(tmp_path):
    import shutil
    from conftest import finished_run

    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    (tmp_path / "targets").mkdir()
    for name in ("baseline.yaml", "candidate.yaml"):
        shutil.copyfile(FIXTURES / name, tmp_path / "targets" / name)
    before = sample("groundtruth_decisions_total", decision="BLOCK")
    with TestClient(create_app(tmp_path, tmp_path / "db.sqlite")) as client:
        run = client.post("/runs", json={
            "pack": "fictif", "baseline": "baseline.yaml", "candidate": "candidate.yaml", "repeats": 1,
        }).json()
        assert finished_run(client, run["id"])["status"] == "done"
        metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain")
    for name in (
        "groundtruth_model_tokens_per_second", "groundtruth_model_call_seconds",
        "groundtruth_campaign_seconds", "groundtruth_decisions_total",
        "groundtruth_cache_hits_total", "groundtruth_cache_misses_total",
    ):
        assert f"# TYPE {name} " in metrics.text
    assert sample("groundtruth_decisions_total", decision="BLOCK") - before == 1
    assert 'groundtruth_queue_runs{status="queued"} 0.0' in metrics.text
    assert 'groundtruth_queue_runs{status="running"} 0.0' in metrics.text
    assert "groundtruth_queue_oldest_wait_seconds 0.0" in metrics.text
    assert "groundtruth_last_run_error_timestamp_seconds 0.0" in metrics.text
    assert "_created" not in metrics.text
    assert 'groundtruth_campaign_seconds_count{pack="fictif",target="' in metrics.text


def test_traced_call_rejects_non_object_model_response():
    with pytest.raises(httpx.DecodingError):
        telemetry.traced_call("modele-fictif", lambda: response([]))
