import logging
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from statistics import mean
from time import perf_counter

import httpx

from . import k2, providers
from .cache import CampaignCache, cache_key
from .storage import database_path
from .checks import CheckResult, evaluate
from .models import RAGAS_CHECKS, DomainPack, Target


@dataclass(frozen=True)
class Repeat:
    output: str
    latency_s: float
    checks: list[CheckResult]
    cached: bool | None = None

    @property
    def passed(self) -> bool:
        return all(check.passed is not False for check in self.checks)


@dataclass(frozen=True)
class CaseRun:
    case_id: str
    repeats: list[Repeat]

    @property
    def rate(self) -> Fraction:
        return Fraction(sum(repeat.passed for repeat in self.repeats), len(self.repeats))


@dataclass(frozen=True)
class Campaign:
    target: str
    cases: list[CaseRun]

    @property
    def cache(self) -> dict[str, int]:
        statuses = [repeat.cached for case in self.cases for repeat in case.repeats]
        return {"hits": statuses.count(True), "misses": statuses.count(False)}

    @property
    def latency_s(self) -> float:
        return mean((r.latency_s for c in self.cases for r in c.repeats))

    def as_json(self) -> dict:
        return {
            "target": self.target,
            "latency_s": self.latency_s,
            "cache": self.cache,
            "cases": [
                {"case_id": case.case_id, "rate": float(case.rate), "repeats": [
                    {"output": repeat.output, "latency_s": repeat.latency_s,
                     "checks": [check.as_json() for check in repeat.checks],
                     "passed": repeat.passed} for repeat in case.repeats
                ]}
                for case in self.cases
            ],
        }


def run_campaign(pack: DomainPack, target: Target, *, repeats: int = 3,
                 workers: int = 2, judge: str | None = None, no_cache=False, db=None) -> Campaign:
    if repeats < 1 or workers < 1:
        raise ValueError("repeats et workers doivent etre positifs")
    tasks = {task.id: task for task in pack.tasks}
    check_sets = {case.id: tasks[case.task].checks + case.checks for case in pack.cases}
    explicit_judge = judge
    ragas_judge = None
    if target.provider != "stub":
        if judge or os.getenv("GROUNDTRUTH_K2_JUDGE_MODEL"):
            judge = k2.role_model("judge", judge)
        if judge or os.getenv("GROUNDTRUTH_K2_RAGAS_MODEL") or os.getenv("GROUNDTRUTH_JUDGE_MODEL"):
            ragas_judge = k2.role_model("ragas", judge if explicit_judge else None)
    else:
        judge = None
    needs_ollama = any(
        check.type == "semantic_similarity" or (check.type == "judge" and (
            judge or (target.provider != "stub" and os.getenv("GROUNDTRUTH_EMBED_GUARD_PROFILE"))
        ))
        or (check.type in RAGAS_CHECKS and ragas_judge)
        for checks in check_sets.values() for check in checks
    )
    ollama = bool(target.provider != "stub" and needs_ollama and providers.ollama_available())
    calibrated_threshold = k2.judge_threshold(judge) if ollama else None
    cache = CampaignCache(db or database_path()) if not no_cache and target.provider != "stub" else None

    def run_repeat(work):
        case, index = work
        key = cache_key(target, case.task, case.input, index, case.context) if cache else None
        entry = cache.get(key) if cache else None
        cached = entry is not None if cache else None
        if entry is None:
            before = perf_counter()
            output = providers.generate(target, case.task, case.input, case.context)
            entry = output, perf_counter() - before
            if cache:
                entry = cache.put(key, *entry)
        output, latency = entry
        evaluated_case = case.model_copy(update={
            "context": providers.visible_context(target, case.task, case.context),
        })
        checks = [
            evaluate(
                check, output, evaluated_case, pack, ollama=ollama,
                judge=ragas_judge if check.type in RAGAS_CHECKS else judge,
                calibrated_threshold=calibrated_threshold,
            )
            for check in check_sets[case.id]
        ]
        return Repeat(output, latency, checks, cached)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(run_repeat, ((case, index) for case in pack.cases for index in range(repeats)))
        return Campaign(target.name, [
            CaseRun(case.id, [next(results) for _ in range(repeats)]) for case in pack.cases
        ])


def mcnemar_exact(regressed: int, fixed: int) -> Fraction:
    total = regressed + fixed
    return Fraction(sum(comb(total, k) for k in range(regressed, total + 1)), 2 ** total)


def compare(pack: DomainPack, baseline: Campaign, candidate: Campaign) -> dict:
    base_by_id = {case.case_id: case for case in baseline.cases}
    cand_by_id = {case.case_id: case for case in candidate.cases}
    ids = {case.id for case in pack.cases}
    if ids != base_by_id.keys() or ids != cand_by_id.keys():
        raise ValueError("Les campagnes doivent couvrir les memes cas du pack")

    limits = pack.thresholds
    cutoff = Fraction(str(limits.min_case_pass_rate))
    cases = []
    baseline_passed = candidate_passed = 0
    for case in pack.cases:
        base, cand = base_by_id[case.id], cand_by_id[case.id]
        base_rate, cand_rate = base.rate, cand.rate
        base_pass, cand_pass = base_rate >= cutoff, cand_rate >= cutoff
        baseline_passed += base_pass
        candidate_passed += cand_pass
        status = {
            (True, True): "stable_pass", (False, False): "stable_fail",
            (True, False): "regressed", (False, True): "fixed",
        }[base_pass, cand_pass]
        sample = next((r for r in cand.repeats if not r.passed), cand.repeats[0])
        baseline_sample = next((r for r in base.repeats if r.passed), base.repeats[0])
        cases.append({
            "case_id": case.id, "task": case.task, "critical": case.critical,
            "baseline_rate": float(base_rate), "candidate_rate": float(cand_rate),
            "status": status, "flaky": 0 < base_rate < 1 or 0 < cand_rate < 1,
            "failed_checks": sorted({
                check.type for r in cand.repeats for check in r.checks if check.passed is False
            }),
            "sample_output": sample.output,
            "baseline_output": baseline_sample.output,
            "candidate_output": sample.output,
        })

    regressions = [case for case in cases if case["status"] == "regressed"]
    critical = [case for case in regressions if case["critical"]]
    fixed = sum(case["status"] == "fixed" for case in cases)
    p_value = mcnemar_exact(len(regressions), fixed)
    delta = Fraction(candidate_passed - baseline_passed, len(cases))
    reasons = []
    if critical and limits.block_on_critical:
        reasons.extend(f"cas critique régressé : {case['case_id']}" for case in critical)
    if delta < -Fraction(str(limits.max_pass_rate_drop)) and p_value < Fraction(str(limits.alpha)):
        reasons.append("baisse significative du taux de réussite")
    decision = "PASS"
    if reasons:
        decision = "BLOCK"
    elif regressions:
        decision = "WARN"
        reasons.append(f"{len(regressions)} cas en régression")
    return {
        "decision": decision, "reasons": reasons,
        "baseline_pass_rate": baseline_passed / len(cases),
        "candidate_pass_rate": candidate_passed / len(cases),
        "delta": float(delta), "p_value": float(p_value),
        "regressed": len(regressions), "fixed": fixed,
        "critical_regressed": len(critical), "flaky": sum(case["flaky"] for case in cases),
        "baseline_latency_s": baseline.latency_s, "candidate_latency_s": candidate.latency_s,
        "cases": cases,
        "cache": {key: baseline.cache[key] + candidate.cache[key] for key in ("hits", "misses")},
        "analysis": None,
    }


def compare_targets(pack, baseline, candidate, *, repeats=3, workers=2, judge=None,
                    no_cache=False, db=None, analyze=False) -> dict:
    from .agents import compare_with_agents

    settings = dict(repeats=repeats, workers=workers, judge=judge, no_cache=no_cache, db=db)
    return compare_with_agents(
        pack, baseline, candidate, lambda target: run_campaign(pack, target, **settings),
        compare, analyze=analyze, db=db,
    )


def alert(verdict: dict) -> None:
    if verdict["decision"] == "PASS":
        return
    for url in os.getenv("GROUNDTRUTH_WEBHOOKS", "").split(","):
        if url.strip():
            try:
                httpx.post(url.strip(), json=verdict, timeout=5).raise_for_status()
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                logging.getLogger(__name__).warning("Échec du webhook (%s)", type(exc).__name__)
