from fractions import Fraction

import httpx
import pytest

from groundtruth import providers
from groundtruth.benchmark import benchmark, mutate
from groundtruth.checks import evaluate
from groundtruth.engine import alert, compare, compare_targets, mcnemar_exact, run_campaign
from groundtruth.models import Check, Mutation


@pytest.mark.parametrize(("spec", "output", "expected"), [
    ({"type": "json_valid"}, 'texte {"n": 2} suite', True),
    ({"type": "json_valid"}, '{"n": NaN}', False),
    ({"type": "json_field_equals", "path": "a.0.n", "value": True}, '{"a": [{"n": 1}]}', False),
    ({"type": "json_field_equals", "path": "a.0.n", "value": None}, '{"a": [{"n": null}]}', True),
    ({"type": "json_field_equals", "path": "a.1", "value": None}, '{"a": [null]}', False),
    ({"type": "number_in_range", "path": "n", "min": 2, "max": 3}, '{"n": 2}', True),
    ({"type": "number_in_range", "path": "n", "min": 0, "max": 1}, '{"n": true}', False),
    ({"type": "contains_any", "values": ["COBALT", "ambre"]}, "cobalt", True),
    ({"type": "contains_all", "values": ["COBALT", "ambre"]}, "cobalt", False),
    ({"type": "not_contains", "values": ["COBALT"]}, "cobalt", False),
    ({"type": "regex", "pattern": r"balise-\d+"}, "une balise-7", True),
    ({"type": "max_length", "chars": 2}, "éclat", False),
    ({"type": "no_pii"}, "balise-fictive-cachee", False),
    ({"type": "semantic_similarity", "min": 0.8}, "cobalt", None),
    ({"type": "judge", "rubric": "clarté"}, "cobalt", None),
])
def test_checks(pack, spec, output, expected):
    pack.pii_patterns = ["balise-fictive-cachee"]
    assert evaluate(
        Check.model_validate(spec), output, pack.cases[0], pack, ollama=False, judge=None,
    ).passed is expected


def test_embeddings_and_judge(pack, monkeypatch):
    monkeypatch.setattr(providers, "embed_documents", lambda texts: [[1, 0], [1, 0]])
    notes = iter(['{"score": 4}', '{"score": 5}', 'pas du JSON'])
    monkeypatch.setattr(providers, "ollama_chat", lambda *args, **kwargs: next(notes))
    case = pack.cases[0]
    assert evaluate(Check(type="semantic_similarity", min=1), "x", case, pack,
                    ollama=True, judge=None).passed is True
    assert evaluate(Check(type="judge", rubric="précision", min_score=4.5), "x",
                    case, pack, ollama=True, judge="fictif").passed is False
    assert evaluate(Check(type="judge", rubric="précision", min_score=4.5), "x",
                    case, pack, ollama=True, judge="fictif").passed is True
    assert evaluate(Check(type="judge", rubric="précision", min_score=4.5), "x",
                    case, pack, ollama=True, judge="fictif").passed is False


def test_campaign_and_verdict(pack, baseline, candidate):
    base = run_campaign(pack, baseline, repeats=3, workers=2)
    assert [r["passed"] for r in base.as_json()["cases"][0]["repeats"][0]["checks"]] == [
        True, None, None, True,
    ]
    verdict = compare(pack, base, run_campaign(pack, candidate))
    assert (verdict["decision"], verdict["regressed"], verdict["delta"]) == ("BLOCK", 1, -0.5)
    assert verdict["cases"][0]["failed_checks"] == ["json_field_equals"]
    assert compare(pack, base, base)["decision"] == "PASS"
    pack.thresholds.block_on_critical = False
    assert compare_targets(pack, baseline, candidate)["decision"] == "WARN"
    assert compare_targets(pack, candidate, baseline)["fixed"] == 1


def test_stats_and_flaky(pack, baseline, candidate):
    assert [mcnemar_exact(b, c) for b, c in [(0, 0), (5, 0), (2, 1)]] == [
        1, Fraction(1, 32), Fraction(1, 2),
    ]
    pack.thresholds.block_on_critical = False
    pack.cases = [pack.cases[0].model_copy(update={"id": str(i)}) for i in range(5)]
    base = run_campaign(pack, baseline, repeats=2)
    cand = run_campaign(pack, candidate, repeats=2)
    cand.cases[0].repeats[0] = base.cases[0].repeats[0]
    verdict = compare(pack, base, cand)
    assert verdict["flaky"] == 1
    assert verdict["decision"] == "WARN"
    assert verdict["cases"][0]["status"] == "stable_pass"
    cand.cases[0].repeats[0] = cand.cases[0].repeats[1]
    assert compare(pack, base, cand)["decision"] == "BLOCK"


def test_benchmark(pack, baseline):
    result = benchmark(pack, baseline)
    assert result["block"] == {
        "precision": 1, "recall": 1, "false_positives": 0, "true_positives": 1,
        "false_negatives": 0, "true_negatives": 1,
    }
    assert result["mean_detection_time_s"] > 0
    pack.thresholds.block_on_critical = False
    result = benchmark(pack, baseline)
    assert result["block"]["recall"] == 0
    assert result["block_or_warn"]["recall"] == 1
    assert not result["mutations"][0]["detected"]
    assert benchmark(pack, baseline, include_warn=True)["mutations"][0]["detected"]


@pytest.mark.parametrize(("action", "field", "expected"), [
    ({"drop_prompt_line": 1}, "system_prompt", ""),
    ({"replace_prompt": {"from": "voyants", "to": "balises"}}, "system_prompt", "Signale les balises."),
    ({"swap_model": "autre"}, "model", "autre"),
    ({"set_option": {"num_ctx": 512}}, "options", {"num_ctx": 512}),
    ({"noop_whitespace": True}, "system_prompt", "Signale les voyants. "),
])
def test_mutations(baseline, action, field, expected):
    mutation = Mutation.model_validate({"id": "test", "label": "neutral", "apply": action})
    assert getattr(mutate(baseline, mutation), field) == expected
    assert getattr(baseline, field) != expected


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_provider_requests(baseline, monkeypatch, provider):
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        payload = {"message": {"content": "test"}}
        if provider == "openai":
            payload = {"choices": [payload]}
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    target = baseline.model_copy(update={"provider": provider, "base_url": "http://local.invalid"})
    assert providers.generate(target, "tri", "{texte}") == "test"
    path = "api/chat" if provider == "ollama" else "chat/completions"
    assert calls[0][0] == f"http://local.invalid/{path}"
    assert calls[0][1]["json"]["messages"][1]["content"] == "Entrée : {texte}"


def test_webhooks(monkeypatch):
    calls = []

    def post(url, *, json, timeout):
        calls.append((url, json))
        return httpx.Response(500 if len(calls) == 1 else 200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("GROUNDTRUTH_WEBHOOKS", "http://un.invalid, , http://deux.invalid")
    alert({"decision": "PASS"})
    assert not calls
    verdict = {"decision": "WARN"}
    alert(verdict)
    assert calls == [("http://un.invalid", verdict), ("http://deux.invalid", verdict)]

@pytest.mark.parametrize("fails_twice", [False, True])
def test_model_timeout_retries_and_preserves_other_cases(
    pack, baseline, monkeypatch, caplog, fails_twice,
):
    from groundtruth import engine
    from groundtruth.reports import markdown_report

    reference = run_campaign(pack, baseline, repeats=1)
    target = baseline.model_copy(update={"provider": "ollama"})
    inputs = []
    delays = []
    real_generate = providers.generate

    def generate(_target, task, source, context):
        inputs.append(source)
        if source == pack.cases[0].input and len(inputs) <= (2 if fails_twice else 1):
            raise httpx.ReadTimeout("details must stay out of the report")
        return real_generate(baseline, task, source, context)

    monkeypatch.delenv("OLLAMA_NUM_PARALLEL", raising=False)
    monkeypatch.setattr(engine, "sleep", delays.append)
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.setattr(providers, "generate", generate)
    campaign = run_campaign(pack, target, repeats=1, workers=4, no_cache=True)
    assert inputs == [pack.cases[0].input, *(case.input for case in pack.cases)]
    assert delays == [0.25]
    assert "OLLAMA_NUM_PARALLEL" in caplog.text

    verdict = compare(pack, reference, campaign)
    if fails_twice:
        repeat = campaign.as_json()["cases"][0]["repeats"][0]
        assert (repeat["passed"], repeat["checks"], repeat["error"]) == (False, [], "ReadTimeout")
        assert verdict["cases"][0]["errors"] == {
            "baseline": [], "candidate": [{"repeat": 1, "reason": "ReadTimeout"}],
        }
        assert verdict["cases"][0]["status"] == "error"
        assert verdict["compared_cases"] == len(pack.cases) - 1
        assert verdict["decision"] == "WARN"
        assert verdict["regressed"] == 0
        assert "ReadTimeout" in markdown_report(verdict)
        sent = []
        monkeypatch.setenv("GROUNDTRUTH_WEBHOOKS", "http://local.invalid/webhook")
        monkeypatch.setattr(httpx, "post", lambda url, **kwargs: (
            sent.append(kwargs["json"]) or httpx.Response(200, request=httpx.Request("POST", url))
        ))
        alert(verdict)
        assert sent == [verdict]
    else:
        assert verdict["error_cases"] == 0
        assert verdict["decision"] == "PASS"


def test_campaign_entirely_in_error_blocks(pack, baseline, monkeypatch):
    from groundtruth import engine

    reference = run_campaign(pack, baseline, repeats=1)
    target = baseline.model_copy(update={"provider": "ollama"})

    def generate(*_args):
        raise httpx.ReadTimeout("fictif")

    monkeypatch.delenv("OLLAMA_NUM_PARALLEL", raising=False)
    monkeypatch.setattr(engine, "sleep", lambda _delay: None)
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.setattr(providers, "generate", generate)
    campaign = run_campaign(pack, target, repeats=1, no_cache=True)
    verdict = compare(pack, reference, campaign)
    assert verdict["compared_cases"] == 0
    assert verdict["error_cases"] == len(pack.cases)
    assert verdict["decision"] == "BLOCK"
    assert any("Aucun cas comparable" in reason for reason in verdict["reasons"])
