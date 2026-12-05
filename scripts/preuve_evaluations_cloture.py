"""Preuve cache v2 et mutations réelles sur les dix cas Rivélo déjà versionnés."""

import argparse
import hashlib
import os
from pathlib import Path
from time import perf_counter

from audit_evaluations import EMBED, K2, OLLAMA, ROOT, snapshot, write


def measure(out, lock):
    from groundtruth.benchmark import benchmark, mutate, skip_reason
    from groundtruth.cache import generation_identity
    from groundtruth.engine import compare_targets
    from groundtruth.models import load_pack, load_target

    lock()
    snapshot(out, "ollama-ps-start", "ps")
    tags = snapshot(out, "ollama-tags", "tags")
    model, = [item for item in tags["models"] if item["name"] == K2]
    path = ROOT / "packs" / "support-rag"
    target_path = ROOT / "targets" / "k2-v1-09b.yaml"
    pack, target = load_pack(path), load_target(str(target_path))
    identity = generation_identity(target)
    assert identity == (OLLAMA, model["digest"])
    assert len(pack.cases) == 10 and len(pack.mutations) == 4
    inputs = [p for p in path.rglob("*") if p.is_file()] + [target_path]
    write(out / "manifest.json", {"files_sha256_lf": {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_text(encoding="utf-8").encode()).hexdigest()
        for p in sorted(inputs)
    }, "generation_identity": identity, "seed": target.options["seed"], "mutations_repeats": 2})

    db = out / "support.sqlite"
    case, = [item for item in pack.cases if item.id == "export"]
    probe = pack.model_copy(update={"cases": [case]})
    alternate = target.model_copy(update={"options": {**target.options, "seed": 42}})
    results = {}
    for phase, candidate, counts in (("froid", target, (1, 1)), ("chaud", target, (2, 0)),
                                      ("seed-42", alternate, (1, 1)), ("seed-42-chaud", alternate, (2, 0))):
        lock()
        before = perf_counter()
        verdict = compare_targets(probe, target, candidate, db=db, repeats=1, workers=1)
        results[phase] = {"wall_s": perf_counter() - before, "verdict": verdict}
        write(out / "cache-v2.json", results)
        assert verdict["cache"] == dict(zip(("hits", "misses"), counts, strict=True)), phase
        assert verdict["error_cases"] == 0, phase
    for a, b in (("froid", "chaud"), ("seed-42", "seed-42-chaud")):
        assert results[a]["verdict"]["cases"] == results[b]["verdict"]["cases"]

    lock()
    runnable = sum(skip_reason(target, m) is None and mutate(target, m) != target for m in pack.mutations)
    start = perf_counter()
    report = benchmark(pack, target, repeats=2, workers=1, seed=target.options["seed"], no_cache=True)
    write(out / "mutations-k2.json", {"wall_s": perf_counter() - start,
          "scheduled_generations_without_retries": 2 * len(pack.cases) * (1 + runnable), "report": report})
    snapshot(out, "ollama-ps-end", "ps")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--slot-file", type=Path, required=True)
    parser.add_argument("--holder", required=True, help="Valeur exacte de la ligne Détenteur, sans le préfixe")
    args = parser.parse_args()

    def lock():
        if args.holder == "libre" or f"Détenteur : {args.holder}" not in args.slot_file.read_text(
                encoding="utf-8").splitlines():
            parser.error("Créneau Ollama exclusif non détenu")

    lock()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for name in tuple(os.environ):
        if name.startswith(("GROUNDTRUTH_", "OTEL_", "OLLAMA_")):
            del os.environ[name]
    os.environ.update(GROUNDTRUTH_DB=str(out / "support.sqlite"), GROUNDTRUTH_VECTOR_BACKEND="memory",
                      GROUNDTRUTH_AGENTS="off", GROUNDTRUTH_WEBHOOKS="", GROUNDTRUTH_RERANKER="none",
                      GROUNDTRUTH_EMBED_MODEL=EMBED, OLLAMA_BASE_URL=OLLAMA, OLLAMA_NUM_PARALLEL="1")
    measure(out, lock)


if __name__ == "__main__":
    main()
