import hashlib
import json
from statistics import mean
from datetime import datetime, timezone
from time import perf_counter

from .engine import compare, run_campaign
from .models import DomainPack, Mutation, Target


def mutate(target: Target, mutation: Mutation) -> Target:
    action = mutation.apply
    candidate = target.model_copy(deep=True)

    def update_prompts(transform):
        candidate.system_prompt = transform(candidate.system_prompt)
        candidate.prompts = {task: transform(prompt) for task, prompt in candidate.prompts.items()}

    if action.drop_prompt_line is not None:
        index = action.drop_prompt_line - 1

        def drop_line(prompt):
            lines = prompt.splitlines(keepends=True)
            return "".join(lines[:index] + lines[index + 1:])

        update_prompts(drop_line)
    elif action.replace_prompt is not None:
        update_prompts(lambda prompt: prompt.replace(action.replace_prompt.source, action.replace_prompt.to))
    elif action.swap_model is not None:
        candidate.model = action.swap_model
    elif action.set_option is not None:
        candidate.options.update(action.set_option)
    elif action.drop_stub_rule is not None:
        rule = action.drop_stub_rule
        try:
            del candidate.stub_rules[rule.task][rule.index]
        except (KeyError, IndexError) as exc:
            raise ValueError(f"Règle stub absente pour la mutation {mutation.id}") from exc
    else:
        update_prompts(lambda prompt: prompt + " ")
    return candidate


def fingerprint(result: dict) -> str:
    """Empreinte du banc sans les champs horaires : même graine, mêmes décisions, même empreinte."""
    stable = {key: value for key, value in result.items()
              if key not in {"created_at", "mean_detection_time_s", "fingerprint"}}
    stable["mutations"] = [
        {key: value for key, value in mutation.items() if key != "detection_time_s"}
        for mutation in result["mutations"]
    ]
    return hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def skip_reason(target: Target, mutation: Mutation) -> str | None:
    if mutation.providers is not None and target.provider not in mutation.providers:
        return f"Fournisseur exclu : {target.provider}"
    if mutation.apply.drop_stub_rule is not None and target.provider != "stub":
        return f"Règle stub inapplicable : fournisseur {target.provider}"
    return None


def benchmark(pack: DomainPack, target: Target, *, repeats=1, workers=2,
              judge=None, include_warn=False, no_cache=False, db=None, seed=None) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    if seed is not None:
        target = target.model_copy(update={"options": {**target.options, "seed": seed}})
    settings = dict(repeats=repeats, workers=workers, judge=judge, no_cache=no_cache, db=db)
    baseline = run_campaign(pack, target, **settings)
    results = []
    for mutation in pack.mutations:
        identity = {"id": mutation.id, "label": mutation.label}
        mutated = mutate(target, mutation) if skip_reason(target, mutation) is None else None
        reason = skip_reason(target, mutation) or (
            "Mutation sans effet sur la cible" if mutated == target else None)
        if reason:
            results.append({
                **identity, "decision": None, "detected": False, "skipped": True,
                "skip_reason": reason, "detection_time_s": None, "regressed_cases": [],
            })
            continue
        start = perf_counter()
        candidate = run_campaign(pack, mutated, **settings)
        verdict = compare(pack, baseline, candidate)
        error_cases = verdict["error_cases"]
        reason = f"Comparaison incomplète : {error_cases} cas en erreur" if error_cases else None
        decision = verdict["decision"] if reason is None else None
        results.append({
            **identity, "decision": decision,
            "detected": decision == "BLOCK" or (include_warn and decision == "WARN"),
            "skipped": reason is not None, "skip_reason": reason,
            "detection_time_s": perf_counter() - start if reason is None else None,
            "regressed_cases": [
                case["case_id"] for case in verdict["cases"] if case["status"] == "regressed"
            ],
        })
    executed = [result for result in results if not result["skipped"]]
    report = {
        "pack": pack.id, "target": target.name, "created_at": created_at, "seed": seed,
        "block": metrics(executed, {"BLOCK"}),
        "block_or_warn": metrics(executed, {"BLOCK", "WARN"}),
        "mean_detection_time_s": mean(r["detection_time_s"] for r in executed) if executed else 0.0,
        "mutations": results,
    }
    return {**report, "fingerprint": fingerprint(report)}


def metrics(results, decisions):
    positives = [result for result in results if result["decision"] in decisions]
    true_positives = sum(result["label"] == "regression" for result in positives)
    regressions = sum(result["label"] == "regression" for result in results)
    false_positives = len(positives) - true_positives
    return {
        "precision": true_positives / len(positives) if positives else 0.0,
        "recall": true_positives / regressions if regressions else 0.0,
        "false_positives": false_positives,
        "true_positives": true_positives,
        "false_negatives": regressions - true_positives,
        "true_negatives": len(results) - regressions - false_positives,
    }
