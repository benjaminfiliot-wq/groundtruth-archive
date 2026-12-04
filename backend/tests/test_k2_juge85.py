"""Mission juge 85 : jeu de sélection, expériences à plusieurs appels, intégrité de la validation."""
import hashlib
import json
from pathlib import Path

import pytest

from groundtruth import k2, k2_eval

MODEL = k2.K2_VARIANTS["0.9b"].model
INSTALLED = {MODEL.casefold(): {"digest": "fictif"}}
# Empreinte des 12 lignes de validation de judge.jsonl : aucune ne doit être modifiée.
VALIDATION_SHA256 = "31827ea55273bb781e1382f860c3cdb4cee99f298a460209f16b5518a3653a7b"


def rows(name):
    return [json.loads(line) for line in (k2_eval.DATA / name).read_bytes().splitlines() if line.strip()]


def test_validation_partition_is_untouched():
    validation = b"\n".join(line.strip() for line in (k2_eval.DATA / "judge.jsonl").read_bytes().splitlines()
                            if json.loads(line)["split"] == "validation")
    assert hashlib.sha256(validation).hexdigest() == VALIDATION_SHA256


def test_selection_set_is_disjoint_balanced_and_fictional():
    selection, official = rows("judge-selection.jsonl"), rows("judge.jsonl")
    assert {row["split"] for row in selection} == {"selection"}
    assert len(selection) == 48 and len({row["id"] for row in selection}) == 48
    assert sum(row["human_score"] < 3.5 for row in selection) == 24
    for field in ("id", "output"):
        assert not {row[field] for row in selection} & {row[field] for row in official}
    assert not {row["input"] for row in selection} & {row["input"] for row in official}
    assert "@" not in json.dumps(selection, ensure_ascii=False)


def test_fewshot_examples_come_from_calibration_only():
    examples = k2_eval.fewshot_examples()
    official = {row["id"]: row for row in rows("judge.jsonl")}
    assert len(examples) == 6
    assert {official[item["id"]]["split"] for item in examples} == {"calibration"}
    assert sum(item["human_score"] < 3.5 for item in examples) == 3
    selection_texts = {row["output"] for row in rows("judge-selection.jsonl")}
    assert not {item["output"] for item in examples} & selection_texts


def test_aggregate_is_majority_vote_for_any_threshold():
    assert k2_eval.aggregate_scores([1, 4, 4]) == 4
    assert k2_eval.aggregate_scores([1, 1, 4]) == 1
    assert k2_eval.aggregate_scores([None, 3, 5]) == 4
    assert k2_eval.aggregate_scores([None, None]) is None


def test_composite_experiments_call_each_plan_with_its_own_settings(monkeypatch):
    calls = []

    def chat(profile, messages, schema=None):
        calls.append((profile.options["temperature"], profile.options["seed"], messages[0]["content"]))
        return '{"score": 4}'

    monkeypatch.setattr(k2, "chat", chat)
    report = k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="selection", repeats=1,
                                   experiment="selfcons5", installed=INSTALLED)
    result, = report["results"]
    assert result["errors"] == 0 and len(calls) == 5 * 48
    assert {(t, s) for t, s, _ in calls} == {(0.3, n) for n in range(1, 6)}
    assert result["cases"][0]["plans"] == {f"t03-{n}": 4 for n in range(1, 6)}
    assert result["profile"]["experiment"] == "selfcons5"
    assert report["fixture_sha256"]["judge"] == hashlib.sha256(
        (k2_eval.DATA / "judge-selection.jsonl").read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def test_vote_uses_three_prompts_and_takes_the_median(monkeypatch):
    def chat(profile, messages, schema=None):
        text = messages[0]["content"]
        # La consigne courte et celle à exemples se trompent, la référence a raison : 2 voix sur 3.
        return '{"score": 1}' if text.startswith(("Note la", "Évalue")) and "Exemples" not in text else '{"score": 5}'

    monkeypatch.setattr(k2, "chat", chat)
    report = k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="selection", repeats=1,
                                   experiment="vote3", installed=INSTALLED)
    case = report["results"][0]["cases"][0]
    assert set(case["plans"]) == {"ref", "short", "examples"}
    assert case["plans"]["ref"] == 1 and case["plans"]["short"] == 1 and case["plans"]["examples"] == 5
    assert case["score"] == 1


def test_fewshot_prompt_embeds_calibration_examples_only(monkeypatch):
    seen = []

    def chat(profile, messages, schema=None):
        seen.append(messages[0]["content"])
        return '{"score": 4}'

    monkeypatch.setattr(k2, "chat", chat)
    k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="validation", repeats=1,
                          experiment="det-fewshot", installed=INSTALLED,
                          calibration=k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,),
                                                            split="calibration", repeats=1,
                                                            experiment="det-fewshot", installed=INSTALLED))
    validation_outputs = {row["output"] for row in rows("judge.jsonl") if row["split"] == "validation"}
    assert seen and all("Exemples notés" in text for text in seen)
    assert not any(output in text for text in seen for output in validation_outputs)


def test_validation_accepts_threshold_from_selection_report(monkeypatch):
    monkeypatch.setattr(k2, "chat", lambda profile, messages, schema=None: '{"score": 4}')
    selection = k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="selection", repeats=1,
                                      experiment="vote3", installed=INSTALLED)
    selection["split"] = "selection"
    validation = k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="validation", repeats=1,
                                       experiment="vote3", installed=INSTALLED, calibration=selection)
    result, = validation["results"]
    assert result["status"] == "ok"
    # Tout est accepté par le faux juge : la sélection n'a pas de seuil qualifié, le repli est 3,5.
    assert result["threshold"] is None or result["threshold"] in k2_eval.THRESHOLDS
    other = dict(selection, fixture_sha256={"judge": "autre"})
    refused = k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="validation", repeats=1,
                                    experiment="vote3", installed=INSTALLED, calibration=other)
    assert refused["results"][0]["status"] == "error"


def test_frozen_selection_threshold_survives_windows_checkout(monkeypatch, tmp_path):
    for name in ("judge-selection.jsonl", "judge.jsonl"):
        content = (k2_eval.DATA / name).read_text(encoding="utf-8").encode("utf-8")
        (tmp_path / name).write_bytes(content.replace(bytes((10,)), bytes((13, 10))))
    monkeypatch.setattr(k2_eval, "DATA", tmp_path)
    monkeypatch.setattr(k2, "chat", lambda *args, **kwargs: '{"score": 4}')
    selection_file = (Path(__file__).resolve().parents[2] / "docs" / "benchmarks"
                      / "k2-09b-juge-85" / "selection-finaliste.json")
    selection = json.loads(selection_file.read_text(encoding="utf-8"))
    installed = {MODEL.casefold(): {"digest": selection["results"][0]["digest"]}}

    def validate():
        return k2_eval.evaluate_role("judge", (k2.DEFAULT_VARIANT,), split="validation", repeats=1,
                                     experiment="det-short", installed=installed, calibration=selection)

    report = validate()
    assert report["results"][0]["status"] == "ok"
    assert report["results"][0]["threshold"] == 3
    fixture = tmp_path / "judge-selection.jsonl"
    fixture.write_bytes(fixture.read_bytes().replace(b'"selection"', b'"modified"', 1))
    assert validate()["results"][0]["status"] == "error"


@pytest.mark.parametrize("role", ["guardrail"])
def test_new_experiments_and_selection_are_judge_only(role):
    for experiment, split in (("vote3", "calibration"), ("reference", "selection")):
        with pytest.raises(ValueError):
            k2_eval.evaluate_role(role, (k2.DEFAULT_VARIANT,), split=split, repeats=1,
                                  experiment=experiment, installed=INSTALLED)
