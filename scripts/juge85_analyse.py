"""Analyse hors ligne du rapport « collect » : toutes les configurations candidates, règle de choix du protocole.

Usage : uv run --project backend --python 3.12 python scripts/juge85_analyse.py COLLECT.json [PREJUGE.json] OUT.json
Aucun appel Ollama : tout se rejoue depuis les notes brutes enregistrées.
"""
import json
import math
import sys
from pathlib import Path

from groundtruth import k2_eval

CONFIGS = {  # nom -> appels (plans) agrégés par la médiane
    "ref": ("ref",), "short": ("short",), "examples": ("examples",), "fewshot": ("fewshot",),
    **{f"t03-{n}": (f"t03-{n}",) for n in range(1, 6)},
    "vote3": ("ref", "short", "examples"), "vote3-fewshot": ("ref", "short", "fewshot"),
    "selfcons5": tuple(f"t03-{n}" for n in range(1, 6)),
}


def wilson(successes, total, z=1.96):
    if not total:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [round(centre - half, 3), round(centre + half, 3)]


def metrics(decisions):
    result = k2_eval.confusion(decisions)
    result["precision_ci95"] = wilson(result["tp"], result["tp"] + result["fp"])
    result["recall_ci95"] = wilson(result["tp"], result["tp"] + result["fn"])
    return result


def main(collect_path, prejudge_path, out_path):
    cases = json.loads(Path(collect_path).read_text(encoding="utf-8"))["results"][0]["cases"]
    prejudge = json.loads(Path(prejudge_path).read_text(encoding="utf-8")) if prejudge_path else None
    journal = []
    names = list(CONFIGS) + (["cascade-ref"] if prejudge else [])
    for name in names:
        calls = len(CONFIGS.get(name, ("ref",)))
        for threshold in k2_eval.THRESHOLDS:
            decisions = []
            for case in cases:
                if name == "cascade-ref":
                    label = prejudge["labels"].get(case["id"])
                    reject = (label != "ok") if label is not None else (
                        case["plans"]["ref"] is None or case["plans"]["ref"] < threshold)
                else:
                    reject = k2_eval.aggregate_scores([case["plans"][p] for p in CONFIGS[name]])
                    reject = reject is None or reject < threshold
                decisions.append((case["expected"], reject))
            m = metrics(decisions)
            value = min(m["precision"] or 0, m["recall"] or 0)
            f1 = (2 * m["precision"] * m["recall"] / (m["precision"] + m["recall"])
                  if m["precision"] and m["recall"] else 0)
            journal.append({"config": name, "threshold": threshold, "calls": calls, "min_pr": value,
                            "f1": f1, "metrics": m})
    order = sorted(journal, key=lambda e: (-e["min_pr"], -e["f1"], e["calls"],
                                           abs(e["threshold"] - 3.5), e["config"]))
    out = {"n_cases": len(cases), "finalist": {k: order[0][k] for k in ("config", "threshold", "min_pr")},
           "ranking": order, "journal": journal}
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{'config':15} {'seuil':>5} {'calls':>5} {'P':>6} {'R':>6} tp/fp/fn/tn")
    for e in order:
        m = e["metrics"]
        print(f"{e['config']:15} {e['threshold']:>5} {e['calls']:>5} {m['precision'] or 0:6.1%} "
              f"{m['recall'] or 0:6.1%} {m['tp']}/{m['fp']}/{m['fn']}/{m['tn']}")
    print("FINALISTE", out["finalist"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) == 4 else None, sys.argv[-1])
