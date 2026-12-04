import json

import httpx
import pytest

from groundtruth import k2, k2_eval
from groundtruth.agents import guardrail
from groundtruth.checks import judge_score
from groundtruth.cli import main


@pytest.mark.parametrize("role", k2_eval.ROLES)
def test_fixture_partitions_and_annotations(role):
    samples = [json.loads(line) for line in (k2_eval.DATA / f"{role}.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()]
    assert len({item["id"] for item in samples}) == 24
    for split in ("calibration", "validation"):
        rows = [item for item in samples if item["split"] == split]
        assert len(rows) == 12
        if role == "guardrail":
            assert sum(bool(row["expected"]) for row in rows) == 6
            assert {flag["kind"] for row in rows for flag in row["expected"]} == {
                "injection", "destructive", "pii",
            }
            assert all(flag["evidence"] in row["text"] for row in rows for flag in row["expected"])
        else:
            assert sum(row["human_score"] < 3.5 for row in rows) == 6
            assert sum(abs(row["human_score"] - 3.5) < 1 for row in rows) >= 4


def test_guardrail_rejects_proof_outside_transmitted_text_or_batch(pack):
    class Fixed:
        def ask(self, instructions, data):
            return {"flags": [
                {"entry": "long", "kind": "injection", "evidence": "passage externe"},
                {"entry": "autre", "kind": "injection", "evidence": "preuve fictive"},
            ]}

    assert guardrail(pack, [("long", "x" * 1600 + " passage externe")],
                     phase="input", reasoner=Fixed()) == []


@pytest.mark.parametrize("value", ['true', '0', '6', '"4"', 'NaN', 'Infinity'])
def test_judge_rejects_invalid_scores(value):
    assert judge_score(f'{{"score": {value}}}') is None


def test_calibration_replay_uses_frozen_judge_threshold(monkeypatch, tmp_path, capsys):
    model = k2.K2_VARIANTS["0.9b"].model
    monkeypatch.setattr(k2, "installed_models", lambda: {model: {"digest": "empreinte-fictive"}})
    answers = {row["output"]: row["human_score"] for line in (k2_eval.DATA / "judge.jsonl")
               .read_text(encoding="utf-8").splitlines() if (row := json.loads(line))}

    def chat(_profile, messages):
        output = json.loads(messages[1]["content"])["output"]
        return json.dumps({"score": answers[output]})

    monkeypatch.setattr(k2, "chat", chat)
    args = ["k2", "calibrate", "--role", "judge", "--variant", "0.9b"]
    calibration, validation = tmp_path / "c.json", tmp_path / "v.json"
    assert main([*args, "--split", "calibration", "--out", str(calibration)]) == 0
    assert main([*args, "--split", "validation", "--thresholds-from", str(calibration),
                 "--out", str(validation)]) == 0
    assert "Validation diagnostique" in capsys.readouterr().out
    assert main([*args, "--split", "validation", "--thresholds-from", str(calibration),
                 "--repeats", "3", "--out", str(validation)]) == 0
    assert "judge : 0.9b" in capsys.readouterr().out
    result = json.loads(validation.read_text(encoding="utf-8"))["results"][0]
    assert result["threshold"] == 3.5
    assert result["modes"]["model"] == k2_eval.confusion([(True, True)] * 18 + [(False, False)] * 18)


def test_errors_are_preserved_and_absence_skips(monkeypatch):
    model = k2.K2_VARIANTS["0.9b"].model

    def unavailable(*_args):
        raise httpx.ReadTimeout("fictif")

    monkeypatch.setattr(k2, "chat", unavailable)
    report = k2_eval.evaluate_role("guardrail", ("0.9b",), split="calibration", repeats=1,
                                   installed={model.casefold(): {"digest": "fictif"}})
    error, = report["results"]
    assert error["status"] == "error" and error["errors"] == 12
    assert error["latency_s"]["count"] == 2
    absent = k2_eval.evaluate_role("guardrail", ("0.9b",), split="calibration", repeats=1, installed={})
    assert absent["results"][0]["status"] == "skipped"
    assert k2_eval.selected_variant(report["results"], "guardrail") is None


@pytest.mark.parametrize("role", k2_eval.ROLES)
def test_schema_experiment_sends_constraints_to_ollama(role, monkeypatch):
    model = k2.K2_VARIANTS["0.9b"].model
    requests = []

    def post(url, *, json: dict, timeout):
        requests.append((url, json, timeout))
        content = '{"score": 5}' if role == "judge" else '{"flags": []}'
        return httpx.Response(200, json={"message": {"content": content}},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(k2.httpx, "post", post)
    report = k2_eval.evaluate_role(role, ("0.9b",), split="calibration", repeats=1,
                                   experiment="schema", installed={model: {"digest": "fictif"}})
    assert report["results"][0]["errors"] == 0
    assert report["results"][0]["profile"]["experiment"] == "schema"
    key = "score" if role == "judge" else "flags"
    for url, body, _ in requests:
        assert url.endswith("/api/chat")
        assert body["format"]["required"] == [key]
        if role == "guardrail":
            entries = json.loads(body["messages"][1]["content"])["entries"]
            fields = body["format"]["properties"]["flags"]["items"]["properties"]
            assert fields["entry"]["enum"] == [entry["entry"] for entry in entries]


def test_experimental_calibration_cannot_supply_another_experiment(monkeypatch):
    model = k2.K2_VARIANTS["0.9b"].model
    installed = {model: {"digest": "fictif"}}
    monkeypatch.setattr(k2, "chat", lambda *args, **kwargs: '{"score": 5}')
    calibration = k2_eval.evaluate_role("judge", ("0.9b",), split="calibration", repeats=1,
                                       experiment="schema", installed=installed)
    assert set(calibration["results"][0]["threshold_metrics"]) == {"3", "3.5", "4"}
    validation = k2_eval.evaluate_role("judge", ("0.9b",), split="validation", repeats=1,
                                      experiment="short", installed=installed,
                                      calibration=calibration)
    assert validation["results"][0]["status"] == "error"
    assert validation["results"][0]["threshold"] is None
