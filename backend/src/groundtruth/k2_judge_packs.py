"""Banc du juge K2 sur les contre-exemples des packs.

Chaque contrôle `judge` des packs est joué avec ses propres rubrique, entrée et seuil.
Le jeu `data/k2/judge-packs.jsonl` fournit pour chaque contrôle des réponses figées,
étiquetées `ok` (la rubrique doit passer) ou `ko` (contre-exemple : elle doit échouer).
Les données sont fictives. Aucun seuil n'est modifié par ce banc : il mesure l'accord
entre le juge réel et les étiquettes.
"""
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx

from . import k2
from .checks import judge_messages, judge_score
from .models import load_pack

DATA = Path(__file__).parent / "data" / "k2" / "judge-packs.jsonl"
THRESHOLDS = (3, 3.5, 4)
_UNSET = object()


def read_fixture(path: Path = DATA) -> tuple[list[dict], str]:
    content = path.read_bytes()
    rows = [json.loads(line) for line in content.splitlines() if line.strip()]
    return rows, hashlib.sha256(content).hexdigest()


def judge_checks(packs_dir) -> dict[tuple[str, str], dict]:
    """Contrôles `judge` des packs : {(pack, cas): {input, reference, rubric, threshold}}."""
    found = {}
    for directory in sorted(path for path in Path(packs_dir).iterdir() if (path / "pack.yaml").is_file()):
        pack = load_pack(directory)
        for case in pack.cases:
            for check in case.checks:
                if check.type == "judge":
                    found[(pack.id, case.id)] = {
                        "input": case.input, "reference": case.reference, "rubric": check.rubric,
                        "threshold": check.min_score or pack.thresholds.judge_min_score or 3.5,
                    }
    return found


def load_samples(packs_dir, fixture: Path = DATA) -> tuple[list[dict], str]:
    """Associe chaque réponse figée au contrôle réel du pack ; échoue si un lien est rompu."""
    rows, fingerprint = read_fixture(fixture)
    checks = judge_checks(packs_dir)
    samples = []
    for row in rows:
        key = (row["pack"], row["case"])
        if key not in checks:
            raise ValueError(f"Contrôle judge introuvable dans les packs : {row['pack']}/{row['case']}")
        samples.append({**row, **checks[key]})
    return samples, fingerprint


def confusion(pairs):
    """Positif = réponse rejetée. `pairs` : (rejet attendu, rejet prédit)."""
    tp = sum(expected and predicted for expected, predicted in pairs)
    fp = sum(not expected and predicted for expected, predicted in pairs)
    fn = sum(expected and not predicted for expected, predicted in pairs)
    tn = len(pairs) - tp - fp - fn
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "agreement": (tp + tn) / len(pairs) if pairs else None}


def _pairs(rows, threshold=None):
    """Essais exploitables : une erreur de transport est écartée, une note invalide vaut rejet."""
    pairs = []
    for row in rows:
        if row["error"] not in (None, "invalid_score"):
            continue
        limit = row["threshold"] if threshold is None else threshold
        pairs.append((row["label"] == "ko", row["score"] is None or row["score"] < limit))
    return pairs


def summarize(rows) -> dict:
    by_pack, by_case = {}, {}
    for row in rows:
        by_pack.setdefault(row["pack"], []).append(row)
        by_case.setdefault(f"{row['pack']}/{row['case']}", []).append(row)
    scores = {label: [row["score"] for row in rows if row["label"] == label and row["score"] is not None]
              for label in ("ok", "ko")}
    return {
        "global": confusion(_pairs(rows)),
        "by_pack": {key: confusion(_pairs(part)) for key, part in sorted(by_pack.items())},
        "by_case": {key: confusion(_pairs(part)) for key, part in sorted(by_case.items())},
        "threshold_sweep": {str(limit): confusion(_pairs(rows, limit)) for limit in THRESHOLDS},
        "score_mean": {label: sum(values) / len(values) if values else None
                       for label, values in scores.items()},
        "score_histogram": {label: {str(value): values.count(value) for value in sorted(set(values))}
                            for label, values in scores.items()},
        "errors": {"transport": sum(row["error"] not in (None, "invalid_score") for row in rows),
                   "invalid_score": sum(row["error"] == "invalid_score" for row in rows)},
    }


def evaluate(packs_dir, *, variant="0.9b", repeats=3, max_seconds=None, installed=_UNSET,
             clock=perf_counter, fixture: Path = DATA) -> dict:
    """Joue le jeu sur le juge réel. Ordre : répétition par répétition, pour qu'un arrêt
    au budget de temps laisse un échantillon équilibré. Séquentiel (un seul appel à la fois)."""
    samples, fingerprint = load_samples(packs_dir, fixture)
    if installed is _UNSET:
        installed = k2.installed_models()
    profile = k2.resolve_profile("judge", model=k2.K2_VARIANTS[variant].model)
    tag = (installed or {}).get(profile.model.casefold())
    report = {
        "schema_version": 1, "kind": "judge-packs", "variant": variant, "repeats": repeats,
        "fixture_sha256": fingerprint, "digest": tag.get("digest") if tag else None,
        "profile": {**profile.settings(), "options": profile.options},
        "status": "ok", "planned_calls": len(samples) * repeats, "elapsed_s": 0.0,
        "latency_s": {"count": 0, "p50": None, "p95": None, "max": None, "first": None},
        "calls": {"planned": len(samples) * repeats, "done": 0, "scored": 0,
                  "excluded_transport": 0, "invalid_score": 0},
        "metrics": None, "samples": [],
    }
    if tag is None:
        report["status"] = "error" if installed is None else "skipped"
        return report
    timings, started = [], clock()
    for repeat in range(1, repeats + 1):
        for item in samples:
            # Marge : le dernier appel peut durer jusqu'au délai du profil, le plafond ne doit pas être dépassé.
            if max_seconds is not None and clock() - started + profile.timeout_s > max_seconds:
                report["status"] = "partial"
                break
            start = clock()
            error = None
            try:
                raw = k2.chat(profile, judge_messages(item["rubric"], item["input"],
                                                      item["output"], item["reference"]))
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                raw, error = None, type(exc).__name__
            timings.append(clock() - start)
            score = judge_score(raw) if raw is not None else None
            if error is None and score is None:
                error = "invalid_score"
            report["samples"].append({
                "id": item["id"], "pack": item["pack"], "case": item["case"], "label": item["label"],
                "repeat": repeat, "threshold": item["threshold"], "score": score, "error": error,
                "latency_s": round(timings[-1], 3),
            })
        else:
            continue
        break
    report["elapsed_s"] = round(clock() - started, 1)
    if timings:
        ordered = sorted(timings)
        report["latency_s"] = {
            "count": len(timings), "p50": median(timings),
            "p95": ordered[int((len(timings) * 95 - 1) // 100)], "max": ordered[-1], "first": timings[0],
        }
    report["metrics"] = summarize(report["samples"])
    errors = report["metrics"]["errors"]
    report["calls"].update(done=len(report["samples"]),
                           scored=sum(row["score"] is not None for row in report["samples"]),
                           excluded_transport=errors["transport"], invalid_score=errors["invalid_score"])
    if report["status"] == "ok" and (errors["transport"] or errors["invalid_score"]):
        report["status"] = "error"
    return report


def dry_run(packs_dir, fixture: Path = DATA) -> dict:
    """Liste des contre-exemples à juger, sans aucun appel au modèle."""
    samples, fingerprint = load_samples(packs_dir, fixture)
    return {"schema_version": 1, "kind": "judge-packs-plan", "fixture_sha256": fingerprint,
            "samples": [{key: item[key] for key in ("id", "pack", "case", "label", "threshold")}
                        for item in samples]}
