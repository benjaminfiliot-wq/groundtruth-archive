from pathlib import Path

from groundtruth import providers
from groundtruth.engine import compare_targets
from groundtruth.models import Target, load_pack


def test_warmstart(monkeypatch, tmp_path):
    pack = load_pack(Path(__file__).parent / "fixtures" / "pack")
    target = Target(name="baseline", provider="ollama", model="fixture")
    candidate = target.model_copy(update={"system_prompt": "Candidate fictive"})
    calls = []

    def generate(*args):
        calls.append(args)
        return "sortie fictive"

    monkeypatch.setattr(providers, "generate", generate)
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    db = tmp_path / "campaign.db"
    count = len(pack.cases) * 2
    cold = compare_targets(pack, target, candidate, repeats=2, db=db)
    assert cold["cache"] == {"hits": 0, "misses": count * 2}
    seeded = target.model_copy(update={"options": {"seed": 42}})
    changed = candidate.model_copy(update={"model": "fixture-v2"})
    warm = compare_targets(pack, seeded, changed, repeats=2, db=db)
    assert warm["cache"] == {"hits": count, "misses": count}
    assert warm["baseline_latency_s"] == cold["baseline_latency_s"]
    assert warm["analysis"] is None
    assert warm["cases"][0]["candidate_output"] == warm["cases"][0]["sample_output"]
    assert len(calls) == count * 3
    forced = compare_targets(pack, target, candidate, repeats=2, db=db, no_cache=True)
    assert forced["cache"] == {"hits": 0, "misses": 0}
    assert len(calls) == count * 5
