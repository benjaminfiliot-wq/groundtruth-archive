import json

import httpx
import pytest

from groundtruth import k2, providers
from groundtruth.cache import cache_key
from groundtruth.checks import evaluate
from groundtruth.models import Check, Target


def test_default_roles_use_09b_budgets():
    budgets = {
        "target": (8192, 512, 188), "guardrail": (8192, 512, 60),
        "judge": (8192, 128, 45), "analyst": (16384, 768, 120),
        "designer": (16384, 1024, 120), "reranker": (8192, 256, 60),
        "ragas": (16384, 512, 90),
    }
    for role, expected in budgets.items():
        profile = k2.resolve_profile(role)
        assert profile.model == "ifm/k2-horizon:0.9b"
        assert (profile.options["num_ctx"], profile.options["num_predict"], profile.timeout_s) == expected


def test_roles_and_overrides(monkeypatch):
    tiny = k2.K2_VARIANTS["0.9b"].model
    alternate = k2.Variant("ifm/k2-horizon:fixture", 1.0)
    monkeypatch.setitem(k2.K2_VARIANTS, "fixture", alternate)
    monkeypatch.setenv("GROUNDTRUTH_AGENT_MODEL", alternate.model)
    monkeypatch.setenv("GROUNDTRUTH_K2_DESIGNER_MODEL", tiny)
    monkeypatch.setenv("GROUNDTRUTH_JUDGE_MODEL", alternate.model)
    monkeypatch.setenv("GROUNDTRUTH_MODEL_TIMEOUT", "21")
    monkeypatch.setenv("GROUNDTRUTH_AGENT_THINK", "medium")
    assert k2.resolve_profile("analyst").model == alternate.model
    assert k2.resolve_profile("designer").model == tiny
    assert k2.resolve_profile("judge", model=tiny).model == tiny
    ragas = k2.resolve_profile("ragas")
    assert ragas.model == alternate.model
    assert ragas.settings()["reasoning_effort"] == "medium"
    assert ragas.timeout_s == 21
    with pytest.raises(ValueError, match="hors registre"):
        k2.resolve_profile("judge", model="ifm/k2-horizon:absent")
    with pytest.raises(ValueError, match="Plafond"):
        k2.resolve_profile("judge", options={"num_predict": 129})


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_generate_dispatches_k2_profile(monkeypatch, provider):
    calls = []

    def post(url, *, json, timeout):
        calls.append((url, json, timeout))
        response = {"message": {"content": "ok"}}
        if provider == "openai":
            response = {"choices": [response]}
        return httpx.Response(200, json=response, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    target = Target(name="k2", provider=provider, model=k2.K2_VARIANTS["0.9b"].model,
                    base_url="http://127.0.0.1:11434", options={"num_predict": 1400})
    assert providers.generate(target, "test", "Bonjour") == "ok"
    url, body, timeout = calls[0]
    assert timeout == (410 if provider == "ollama" else 120)
    if provider == "ollama":
        assert url.endswith("/api/chat")
        assert body["think"] is False
        assert body["options"] == {"num_ctx": 8192, "num_predict": 1400}
    else:
        assert url.endswith("/v1/chat/completions")
        assert body["reasoning_effort"] == "none"
        assert body["max_tokens"] == 1400
        assert "num_ctx" not in body


def test_target_cache_migration_only_when_profile_changes(monkeypatch):
    import hashlib

    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    target = Target(name="k2", provider="ollama", model=k2.K2_VARIANTS["0.9b"].model,
                    options={"num_ctx": 32768, "num_predict": -1, "seed": 1}, think=False)
    parts = ("ollama", target.model, "", "cas", {"num_ctx": 32768, "num_predict": -1}, "cas", 0, False)
    previous = hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":")).encode()).hexdigest()
    assert cache_key(target, "tri", "cas", 0) == previous
    target.options.pop("num_predict")
    changed = cache_key(target, "tri", "cas", 0)
    assert changed != previous
    assert k2.target_profile(target).options["num_predict"] == 512
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:12345")
    assert cache_key(target, "tri", "cas", 0) != changed


def test_openai_preserves_structured_response_with_profile():
    profile = k2.resolve_profile("ragas")
    format_spec = {"type": "json_schema", "json_schema": {}}
    body = k2.prepare_openai_request(profile, {
        "response_format": format_spec, "reasoning_effort": "high", "max_completion_tokens": 4000,
    })
    assert body["response_format"] == format_spec
    assert body["max_tokens"] == 512 and body["reasoning_effort"] == "none"
    assert "max_completion_tokens" not in body


def test_judge_uses_profile_and_keeps_threshold_priority(monkeypatch, pack):
    model = k2.K2_VARIANTS["0.9b"].model

    def chat(profile, messages):
        assert profile.options["num_predict"] == 128
        assert profile.think is False
        assert json.loads(messages[1]["content"])["rubric"] == "Barème fictif"
        return '{"score":3.75}'

    monkeypatch.setattr(k2, "chat", chat)
    check = Check(type="judge", rubric="Barème fictif")
    case = pack.cases[0]
    assert evaluate(check, "Réponse", case, pack, ollama=True, judge=model, calibrated_threshold=4).passed is False
    explicit = check.model_copy(update={"min_score": 3.5})
    assert evaluate(explicit, "Réponse", case, pack, ollama=True, judge=model, calibrated_threshold=4).passed is True
