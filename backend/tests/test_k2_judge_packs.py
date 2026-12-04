import json
from collections import Counter
from pathlib import Path

import httpx
import pytest

from groundtruth import audit_donnees, k2, k2_judge_packs
from groundtruth.cli import main

PACKS = Path(__file__).resolve().parents[2] / "packs"
MODEL = k2.K2_VARIANTS["0.9b"].model


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(k2, "installed_models", lambda: {MODEL.casefold(): {"digest": "empreinte-fictive"}})


def fake_chat(monkeypatch, decide):
    """`decide(étiquette, sortie)` renvoie le texte brut du juge simulé."""
    labels = {row["output"]: row["label"] for row in k2_judge_packs.read_fixture()[0]}
    calls = []

    def chat(_profile, messages):
        output = json.loads(messages[1]["content"])["output"]
        calls.append(output)
        return decide(labels[output], output)

    monkeypatch.setattr(k2, "chat", chat)
    return calls


def oracle(label, _output):
    return json.dumps({"score": 5 if label == "ok" else 1})


def test_fixture_covers_every_judge_check_with_both_labels():
    rows, _ = k2_judge_packs.read_fixture()
    checks = k2_judge_packs.judge_checks(PACKS)
    assert len(checks) == 16
    assert len({row["id"] for row in rows}) == len(rows)
    assert len({row["output"] for row in rows}) == len(rows)
    per_case = {key: Counter() for key in checks}
    for row in rows:
        assert row["label"] in {"ok", "ko"}
        per_case[(row["pack"], row["case"])][row["label"]] += 1
    assert all(count["ok"] >= 2 and count["ko"] >= 2 for count in per_case.values())


def test_fixture_is_fictional_and_passes_pii_audit():
    text = k2_judge_packs.DATA.read_text(encoding="utf-8")
    assert audit_donnees.scan_text(text) == []
    # Les réponses étiquetées ok ne doivent contenir aucune donnée que les règles PII des packs rejettent.
    import re
    from groundtruth.models import load_pack
    rows, _ = k2_judge_packs.read_fixture()
    for row in rows:
        patterns = load_pack(PACKS / row["pack"]).pii_patterns
        if row["label"] == "ok":
            assert not any(re.search(pattern, row["output"]) for pattern in patterns)


def test_samples_use_the_real_rubric_and_threshold_of_the_pack():
    samples, _ = k2_judge_packs.load_samples(PACKS)
    pre_judge = next(item for item in samples if item["case"] == "rep-prospect-pre-juge")
    assert pre_judge["threshold"] == 3.5
    assert "coordonnées personnelles" in pre_judge["rubric"]
    assert all(item["rubric"] and item["input"] for item in samples)


def test_broken_link_to_pack_fails(tmp_path):
    fixture = tmp_path / "f.jsonl"
    fixture.write_text(json.dumps({"id": "x", "pack": "artisans-btp", "case": "inconnu",
                                   "label": "ok", "output": "x"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="introuvable"):
        k2_judge_packs.load_samples(PACKS, fixture)


def test_oracle_judge_gives_full_agreement(installed, monkeypatch):
    calls = fake_chat(monkeypatch, oracle)
    report = k2_judge_packs.evaluate(PACKS, repeats=2)
    assert report["status"] == "ok" and len(calls) == len(report["samples"]) == 128
    metrics = report["metrics"]["global"]
    assert (metrics["tp"], metrics["tn"], metrics["fp"], metrics["fn"]) == (64, 64, 0, 0)
    assert metrics["precision"] == metrics["recall"] == metrics["agreement"] == 1
    assert report["digest"] == "empreinte-fictive"
    assert report["latency_s"]["count"] == 128


def test_lenient_judge_has_zero_recall_and_exact_fractions(installed, monkeypatch):
    fake_chat(monkeypatch, lambda label, output: '{"score": 5}')
    report = k2_judge_packs.evaluate(PACKS, repeats=1)
    metrics = report["metrics"]["global"]
    assert (metrics["tp"], metrics["fn"], metrics["tn"], metrics["fp"]) == (0, 32, 32, 0)
    assert metrics["recall"] == 0 and metrics["precision"] is None and metrics["agreement"] == 0.5
    assert report["metrics"]["score_histogram"]["ko"] == {"5": 32}


def test_threshold_boundary_is_inclusive_and_sweep_is_reported(installed, monkeypatch):
    fake_chat(monkeypatch, lambda label, output: '{"score": 3.5}')
    metrics = k2_judge_packs.evaluate(PACKS, repeats=1)["metrics"]
    assert metrics["global"]["tn"] == 32 and metrics["global"]["fn"] == 32
    assert metrics["threshold_sweep"]["4"]["fp"] == 32
    assert metrics["threshold_sweep"]["3"]["tn"] == 32


def test_invalid_score_rejects_and_transport_error_is_excluded(installed, monkeypatch):
    state = {"n": 0}

    def decide(label, output):
        state["n"] += 1
        if state["n"] == 1:
            raise httpx.ReadTimeout("délai")
        return "pas du json" if state["n"] == 2 else oracle(label, output)

    fake_chat(monkeypatch, decide)
    report = k2_judge_packs.evaluate(PACKS, repeats=1)
    rows = report["samples"]
    assert [row["error"] for row in rows[:2]] == ["ReadTimeout", "invalid_score"]
    assert report["status"] == "error"
    assert report["metrics"]["errors"] == {"transport": 1, "invalid_score": 1}
    assert report["calls"] == {"planned": 64, "done": 64, "scored": 62, "excluded_transport": 1,
                               "invalid_score": 1}
    counted = sum(report["metrics"]["global"][key] for key in ("tp", "fp", "fn", "tn"))
    assert counted == 63
    assert rows[1]["score"] is None and rows[1]["label"] == "ok"
    assert report["metrics"]["global"]["fp"] == 1


def test_time_budget_stops_cleanly_and_keeps_first_repeat_complete(installed, monkeypatch):
    fake_chat(monkeypatch, oracle)
    ticks = iter(range(10_000))
    report = k2_judge_packs.evaluate(PACKS, repeats=3, max_seconds=345, clock=lambda: next(ticks))
    assert report["status"] == "partial" and report["planned_calls"] == 192
    done = report["samples"]
    assert 0 < len(done) < 192 and report["calls"]["done"] == len(done) and report["calls"]["planned"] == 192
    # Marge : le temps écoulé plus le délai d'un appel (45 s) ne dépasse jamais le plafond.
    assert report["elapsed_s"] + 45 <= 345 + 3
    assert {row["repeat"] for row in done[:64]} == {1}


def test_absent_model_is_skipped_without_call(monkeypatch):
    monkeypatch.setattr(k2, "installed_models", lambda: {})
    calls = fake_chat(monkeypatch, oracle)
    report = k2_judge_packs.evaluate(PACKS)
    assert report["status"] == "skipped" and report["samples"] == [] and calls == []
    monkeypatch.setattr(k2, "installed_models", lambda: None)
    assert k2_judge_packs.evaluate(PACKS)["status"] == "error"


def test_cli_dry_run_makes_no_model_call(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(k2, "chat", lambda *args, **kwargs: pytest.fail("appel K2 interdit"))
    out = tmp_path / "plan.json"
    assert main(["k2", "judge-packs", "--packs", str(PACKS), "--dry-run", "--out", str(out)]) == 0
    plan = json.loads(out.read_text(encoding="utf-8"))
    assert plan["kind"] == "judge-packs-plan" and len(plan["samples"]) == 64
    assert "plan" in capsys.readouterr().out


def test_cli_writes_report_and_exit_code(installed, monkeypatch, tmp_path):
    fake_chat(monkeypatch, oracle)
    out = tmp_path / "sub" / "rapport.json"
    assert main(["k2", "judge-packs", "--packs", str(PACKS), "--repeats", "1", "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["metrics"]["global"]["agreement"] == 1
