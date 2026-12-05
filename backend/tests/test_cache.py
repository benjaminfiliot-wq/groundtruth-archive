from pathlib import Path

from groundtruth import k2, providers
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
    monkeypatch.setattr(k2, "installed_models", lambda url: {
        name: {"digest": name + "-digest"} for name in ("fixture", "fixture-v2")
    })
    db = tmp_path / "campaign.db"
    count = len(pack.cases) * 2
    cold = compare_targets(pack, target, candidate, repeats=2, db=db)
    assert cold["cache"] == {"hits": 0, "misses": count * 2}
    seeded = target.model_copy(update={"options": {"seed": 42}})
    changed = candidate.model_copy(update={"model": "fixture-v2"})
    warm = compare_targets(pack, seeded, changed, repeats=2, db=db)
    assert warm["cache"] == {"hits": 0, "misses": count * 2}
    assert warm["analysis"] is None
    assert warm["cases"][0]["candidate_output"] == warm["cases"][0]["sample_output"]
    assert len(calls) == count * 4
    forced = compare_targets(pack, target, candidate, repeats=2, db=db, no_cache=True)
    assert forced["cache"] == {"hits": 0, "misses": 0}
    assert len(calls) == count * 6


def test_cache_requires_model_provenance_and_isolates_server_and_digest(monkeypatch, tmp_path):
    pack = load_pack(Path(__file__).parent / "fixtures" / "pack")
    target = Target(name="baseline", provider="ollama", model="fixture")
    state = {"digest": "first"}
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.setattr(k2, "installed_models", lambda url: {"fixture:latest": state.copy()})
    monkeypatch.setattr(providers, "generate", lambda *a: state.get("digest", "inconnu"))

    def run(current):
        return compare_targets(pack, current, current, repeats=1, db=tmp_path / "isolated.db")

    n = len(pack.cases)
    assert run(target)["cache"] == {"hits": n, "misses": n}
    state["digest"] = "second"
    result = run(target)
    assert result["cache"] == {"hits": n, "misses": n}
    assert all(c["candidate_output"] == "second" for c in result["cases"])
    alternate = target.model_copy(update={"base_url": "http://127.0.0.1:11998"})
    assert run(alternate)["cache"] == {"hits": n, "misses": n}
    assert run(alternate)["cache"] == {"hits": n * 2, "misses": 0}
    del state["digest"]
    result = run(target)
    assert result["cache"] == {"hits": 0, "misses": 0}
    assert all(c["candidate_output"] == "inconnu" for c in result["cases"])
