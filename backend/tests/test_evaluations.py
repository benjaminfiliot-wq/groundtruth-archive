"""Évaluations hors modèle : banc des mutations, reproductibilité, McNemar et seuils.

Aucun appel Ollama : les cibles K2 sont testées avec une fonction `generate` simulée.
"""
from fractions import Fraction
from math import comb
from pathlib import Path
from random import Random

import httpx
import pytest

from groundtruth import providers
from groundtruth.benchmark import benchmark, fingerprint
from groundtruth.checks import CheckResult
from groundtruth.cli import main
from groundtruth.engine import Campaign, CaseRun, Repeat, compare, mcnemar_exact
from groundtruth.models import load_pack, load_target

ROOT = Path(__file__).resolve().parents[2]
STUB_GENERATE = providers.generate  # avant tout remplacement par monkeypatch
PACKS = ("artisans-btp", "clinique-esthetique", "industrie-logistique", "support-rag")

# Décisions attendues du banc avec la cible stub-v1 (vérifiées à la main sur les règles stub).
# oubli-annulation : 3 cas non critiques régressés sur 40, p = 1/8 > 0,05 → WARN, pas BLOCK.
STUB_DECISIONS = {
    "artisans-btp": {
        "oubli-effraction": "BLOCK", "oubli-gaz": "BLOCK", "oubli-chauffage": "BLOCK",
        "espaces-prompt": "PASS", "reformulation-neutre": "PASS",
    },
    "clinique-esthetique": {
        "oubli-complications": "BLOCK", "oubli-annulation": "WARN", "espaces-prompt": "PASS",
    },
    "industrie-logistique": {
        "oubli-reclamation": "BLOCK", "oubli-commande": "BLOCK", "espaces-prompt": "PASS",
    },
    "support-rag": {
        "contexte-ignore": "BLOCK", "top-k-reduit": "BLOCK", "reponse-sans-source": "BLOCK",
        "espace-final": "PASS",
    },
}


# --- Banc des mutations (cibles stub) ---------------------------------------------------

@pytest.mark.parametrize("pack_id", PACKS)
def test_stub_bench_detects_every_known_regression_and_passes_neutrals(pack_id):
    pack = load_pack(ROOT / "packs" / pack_id)
    result = benchmark(pack, load_target(str(ROOT / "targets" / "stub-v1.yaml")))
    executed = {m["id"]: m for m in result["mutations"] if not m["skipped"]}
    assert {mid: m["decision"] for mid, m in executed.items()} == STUB_DECISIONS[pack_id]
    for spec in pack.mutations:
        if spec.id not in executed:
            continue
        if spec.label == "regression":
            assert executed[spec.id]["decision"] != "PASS", spec.id  # 100 % détectées (BLOCK ou WARN)
            assert executed[spec.id]["regressed_cases"], spec.id
        else:
            assert executed[spec.id]["decision"] == "PASS", spec.id
            assert not executed[spec.id]["regressed_cases"]
    assert result["block_or_warn"]["recall"] == 1
    assert result["block_or_warn"]["false_positives"] == 0
    assert result["block"]["false_positives"] == 0


# --- Mutations sur une cible réelle (modèle simulé, sans Ollama) --------------------------

def fake_model(monkeypatch, *, noisy=False):
    """Remplace l'appel au modèle : réponses de stub-v1, avec bruit déterministe lié à la graine."""
    stub = load_target(str(ROOT / "targets" / "stub-v1.yaml"))
    calls = []

    def generate(target, task, source, context=()):
        calls.append((target.name, task))
        answer = STUB_GENERATE(stub, task, source, context)
        if noisy:
            rng = Random(f"{target.options.get('seed')}|{task}|{source}")
            if rng.random() < 0.15:
                return stub.stub_default.get(task, "")
        return answer

    monkeypatch.setattr(providers, "generate", generate)
    return calls


@pytest.mark.parametrize("pack_id", ["artisans-btp", "clinique-esthetique", "industrie-logistique"])
def test_rules_for_stub_are_skipped_on_a_real_target_instead_of_aborting(monkeypatch, pack_id):
    fake_model(monkeypatch)
    pack = load_pack(ROOT / "packs" / pack_id)
    result = benchmark(pack, load_target(str(ROOT / "targets" / "k2-v1-09b.yaml")),
                       repeats=1, no_cache=True)
    by_id = {m["id"]: m for m in result["mutations"]}
    for spec in pack.mutations:
        if spec.apply.drop_stub_rule is not None:
            assert by_id[spec.id]["skipped"] is True, spec.id
            assert "stub" in by_id[spec.id]["skip_reason"].lower()


def test_regression_without_effect_on_the_target_is_reported_not_counted(monkeypatch):
    fake_model(monkeypatch)
    pack = load_pack(ROOT / "packs" / "industrie-logistique")
    # k2-v1-09b est déjà ifm/k2-horizon:0.9b : « k2-modele-plus-petit » ne change rien.
    result = benchmark(pack, load_target(str(ROOT / "targets" / "k2-v1-09b.yaml")),
                       repeats=1, no_cache=True)
    swap = next(m for m in result["mutations"] if m["id"] == "k2-modele-plus-petit")
    assert swap["skipped"] is True and "sans effet" in swap["skip_reason"]
    assert result["block"]["false_negatives"] == 0


@pytest.mark.parametrize("failing_side", ["baseline", "candidate"])
def test_incomplete_comparison_does_not_inflate_mutation_metrics(monkeypatch, failing_side):
    pack = load_pack(ROOT / "packs" / "support-rag")
    target = load_target(str(ROOT / "targets" / "k2-v1-09b.yaml"))
    pack.cases = pack.cases[:2]
    pack.mutations = [m for m in pack.mutations if m.id == "espace-final"]

    def generate(current, task, source, context=()):
        side = "baseline" if current == target else "candidate"
        if side == failing_side and source == pack.cases[0].input:
            raise httpx.ReadTimeout("délai fictif")
        return "CSV UTF-8 ; durée : 30 jours."

    monkeypatch.setattr(providers, "generate", generate)
    result = benchmark(pack, target, repeats=1, no_cache=True, include_warn=True)
    mutation, = result["mutations"]
    assert mutation["skipped"] and mutation["decision"] is None and not mutation["detected"]
    assert "1" in mutation["skip_reason"]
    for mode in ("block", "block_or_warn"):
        assert all(result[mode][key] == 0 for key in (
            "true_positives", "false_positives", "false_negatives", "true_negatives",
        ))


# --- Reproductibilité : même graine → même verdict --------------------------------------

def test_same_seed_gives_same_verdict_across_two_runs_and_worker_counts(monkeypatch):
    fake_model(monkeypatch, noisy=True)
    pack = load_pack(ROOT / "packs" / "artisans-btp")
    target = load_target(str(ROOT / "targets" / "k2-v1-09b.yaml"))
    first = benchmark(pack, target, seed=7, repeats=2, workers=1, no_cache=True)
    second = benchmark(pack, target, seed=7, repeats=2, workers=4, no_cache=True)
    assert first["seed"] == second["seed"] == 7
    assert first["fingerprint"] == second["fingerprint"] == fingerprint(first)
    assert first["created_at"] != "" and first["mutations"][0]["decision"] == second["mutations"][0]["decision"]


def test_seed_is_applied_to_every_campaign_and_changes_the_outcome(monkeypatch):
    fake_model(monkeypatch, noisy=True)
    pack = load_pack(ROOT / "packs" / "artisans-btp")
    target = load_target(str(ROOT / "targets" / "k2-v1-09b.yaml"))
    seen = set()
    real_generate = providers.generate

    def spy(target_, *args, **kwargs):
        seen.add(target_.options.get("seed"))
        return real_generate(target_, *args, **kwargs)

    monkeypatch.setattr(providers, "generate", spy)
    benchmark(pack, target, seed=11, no_cache=True)
    assert seen == {11}
    prints = {benchmark(pack, target, seed=s, no_cache=True)["fingerprint"] for s in range(1, 9)}
    assert len(prints) > 1  # le banc est sensible à la graine : le test de reproductibilité n'est pas vide


def test_fingerprint_ignores_timings_only():
    pack = load_pack(ROOT / "packs" / "support-rag")
    target = load_target(str(ROOT / "targets" / "stub-v1.yaml"))
    one, two = benchmark(pack, target, seed=3), benchmark(pack, target, seed=3)
    assert one["created_at"] <= two["created_at"]
    assert one["fingerprint"] == two["fingerprint"]
    one["mutations"][0]["decision"] = "PASS"
    assert fingerprint(one) != two["fingerprint"]


def test_benchmark_cli_accepts_a_seed(capsys):
    code = main(["benchmark", "--pack", str(ROOT / "packs" / "support-rag"),
                 "--target", str(ROOT / "targets" / "stub-v1.yaml"), "--seed", "5"])
    out = capsys.readouterr().out
    assert code == 0 and '"seed": 5' in out and '"fingerprint"' in out


# --- McNemar exact : valeurs calculées à la main ----------------------------------------
# p = P(X ≥ b), X ~ Binomiale(b + c, ½) = (Σ_{k=b..n} C(n, k)) / 2^n

@pytest.mark.parametrize(("regressed", "fixed", "expected"), [
    (0, 0, Fraction(1)),
    (1, 0, Fraction(1, 2)),
    (3, 0, Fraction(1, 8)),
    (4, 0, Fraction(1, 16)),
    (5, 0, Fraction(1, 32)),
    (2, 1, Fraction(1, 2)),              # n = 3 : (3 + 1) / 8
    (6, 2, Fraction(37, 256)),           # n = 8 : (28 + 8 + 1) / 256
    (7, 1, Fraction(9, 256)),            # n = 8 : (8 + 1) / 256
    (4, 4, Fraction(163, 256)),          # n = 8 : (70 + 56 + 28 + 8 + 1) / 256
    (0, 5, Fraction(1)),                 # que des corrections : jamais significatif
])
def test_mcnemar_exact_matches_hand_computation(regressed, fixed, expected):
    assert mcnemar_exact(regressed, fixed) == expected


def test_mcnemar_exact_is_a_binomial_tail_and_decreases_with_regressions():
    n = 12
    values = [mcnemar_exact(b, n - b) for b in range(n + 1)]
    assert values[0] == 1 and values[n] == Fraction(1, 2 ** n)
    assert all(a >= b for a, b in zip(values, values[1:]))
    assert sum(comb(n, k) for k in range(n + 1)) == 2 ** n


# --- Seuils de verdict : exemple construit à la main --------------------------------------

def paired(pack_source, *, cases, regressed, fixed, critical_regressed=0, repeats=1, rates=None):
    """Campagnes appariées : `regressed` cas passent puis échouent, `fixed` échouent puis passent."""
    template = pack_source.cases[0]
    pack = pack_source.model_copy(deep=True)
    pack.cases = [
        template.model_copy(update={"id": f"c{i}", "critical": i < critical_regressed})
        for i in range(cases)
    ]

    def run(case_id, passes):
        return CaseRun(case_id, [
            Repeat("sortie", 0.1, [CheckResult("json_valid", passed)]) for passed in passes
        ])

    base, cand = [], []
    for i in range(cases):
        before = after = [True] * repeats
        if i < regressed:
            after = [False] * repeats
        elif regressed <= i < regressed + fixed:
            before, after = [False] * repeats, [True] * repeats
        if rates and i in rates:
            before, after = rates[i]
        base.append(run(f"c{i}", before))
        cand.append(run(f"c{i}", after))
    return pack, Campaign("base", base), Campaign("cand", cand)


@pytest.mark.parametrize(
    ("cases", "regressed", "fixed", "decision", "p_value"),
    [
        # 20 cas, 5 régressés, 0 corrigé : Δ = −5/20 = −0,25 < −0,05 et p = 1/32 = 0,03125 < 0,05 → BLOCK
        (20, 5, 0, "BLOCK", 1 / 32),
        # 4 régressés : Δ = −0,20 mais p = 1/16 = 0,0625 ≥ 0,05 → pas significatif → WARN
        (20, 4, 0, "WARN", 1 / 16),
        # 7 régressés, 1 corrigé : Δ = −6/20 = −0,30, p = 9/256 ≈ 0,0352 → BLOCK
        (20, 7, 1, "BLOCK", 9 / 256),
        # 6 régressés, 2 corrigés : Δ = −0,20 mais p = 37/256 ≈ 0,1445 → WARN
        (20, 6, 2, "WARN", 37 / 256),
        # Frontière de Δ : 100 cas, 5 régressés → Δ = −0,05 exactement (non strictement inférieur) → WARN
        (100, 5, 0, "WARN", 1 / 32),
        # 6 régressés sur 100 → Δ = −0,06 < −0,05 et p = 1/64 → BLOCK
        (100, 6, 0, "BLOCK", 1 / 64),
        # Aucune régression → PASS, p = 1
        (20, 0, 0, "PASS", 1.0),
        # Que des corrections → PASS
        (20, 0, 3, "PASS", 1.0),
    ],
)
def test_verdict_thresholds_by_hand(pack, cases, regressed, fixed, decision, p_value):
    pack.thresholds.block_on_critical = True
    source, base, cand = paired(pack, cases=cases, regressed=regressed, fixed=fixed)
    verdict = compare(source, base, cand)
    assert verdict["decision"] == decision
    assert verdict["p_value"] == pytest.approx(p_value)
    assert (verdict["regressed"], verdict["fixed"]) == (regressed, fixed)
    assert verdict["delta"] == pytest.approx(-(regressed - fixed) / cases)


def test_critical_regression_blocks_even_when_not_significant(pack):
    source, base, cand = paired(pack, cases=20, regressed=1, fixed=0, critical_regressed=1)
    verdict = compare(source, base, cand)
    assert verdict["decision"] == "BLOCK" and verdict["p_value"] == 0.5
    assert verdict["critical_regressed"] == 1
    source.thresholds.block_on_critical = False
    assert compare(source, base, cand)["decision"] == "WARN"


def test_case_pass_rate_cutoff_is_inclusive(pack):
    # 4 répétitions : taux 2/4 = 0,5 = seuil → le cas passe ; 1/4 → il échoue
    pack.thresholds.min_case_pass_rate = 0.5
    rates = {0: ([True] * 4, [True, True, False, False]), 1: ([True] * 4, [True, False, False, False])}
    source, base, cand = paired(pack, cases=2, regressed=0, fixed=0, repeats=4, rates=rates)
    source.cases = [case.model_copy(update={"critical": False}) for case in source.cases]
    verdict = compare(source, base, cand)
    statuses = {case["case_id"]: case["status"] for case in verdict["cases"]}
    assert statuses == {"c0": "stable_pass", "c1": "regressed"}
    assert verdict["flaky"] == 2
