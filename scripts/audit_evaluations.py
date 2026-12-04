"""Contre-audit Groundtruth sur fixtures versionnées. Ollama exige un créneau exclusif."""

import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
OLLAMA = "http://127.0.0.1:11434"
K2 = "ifm/k2-horizon:0.9b"
EMBED = "qwen3-embedding:0.6b"
PACKS = sorted((ROOT / "packs").glob("*/pack.yaml"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def cli(out, name, *args, allowed=(0,)):
    start = perf_counter()
    result = subprocess.run([sys.executable, "-c", "import groundtruth; raise SystemExit(groundtruth.main())",
                             *map(str, args)],
                            cwd=ROOT, capture_output=True, encoding="utf-8", check=False)
    write(out / f"{name}.exec.json", {"args": list(map(str, args)), "exit_code": result.returncode,
                                      "wall_s": perf_counter() - start, "stderr": result.stderr})
    (out / f"{name}.stdout.txt").write_text(result.stdout, encoding="utf-8")
    if result.returncode not in allowed:
        raise RuntimeError(f"{name} : code {result.returncode} : {result.stderr}")
    return result.stdout


def offline(out):
    from groundtruth.audit_donnees import main as audit

    if audit(["--root", str(ROOT), "--out", str(out / "audit-donnees.json")]):
        raise RuntimeError("Anomalie bloquante dans les données")
    for path in [*(p.parent for p in PACKS), *sorted((ROOT / "targets").glob("*.yaml"))]:
        cli(out, f"valide-{path.stem}", "validate", path)
    for path in PACKS:
        pack = path.parent
        options = ["--pack", pack, "--target", "targets/stub-v1.yaml", "--no-cache"]
        cli(out, f"stub-{pack.name}", "run", *options, "--repeats", 3, "--workers", 1)
        reports = [json.loads(cli(out, f"mutations-{pack.name}-w{workers}", "benchmark", *options,
                                  "--repeats", 3, "--seed", 7, "--workers", workers))
                   for workers in (1, 3)]
        assert reports[0]["fingerprint"] == reports[1]["fingerprint"], pack.name
    cli(out, "juge-rubriques-dry", "k2", "judge-packs", "--dry-run", "--repeats", 3,
        "--out", out / "juge-rubriques-dry.json")


def snapshot(out, name, route):
    opener = build_opener(ProxyHandler({}))
    with opener.open(f"{OLLAMA}/api/{route}", timeout=5) as response:
        value = json.load(response)
    write(out / f"{name}.json", value)
    return value


def guardrail(out):
    from groundtruth import embed_guard
    from groundtruth.embed_guard_eval import DATA, metrics, rules, samples

    profile = json.loads(embed_guard.PACKAGED_PROFILE.read_text(encoding="utf-8"))
    fixture_hash = hashlib.sha256(DATA.read_bytes()).hexdigest()
    assert profile["fixture_sha256"] == fixture_hash
    assert profile["digest"] == embed_guard.model_digest()
    roles = {}
    for role in ("input", "output"):
        rows = samples()["validation"][role]
        start = perf_counter()
        labels = embed_guard.classify(role, [row[2] for row in rows])
        elapsed = perf_counter() - start
        deterministic = rules(role, rows)
        union = [r or p not in (None, "ok") for r, p in zip(deterministic, labels, strict=True)]
        roles[role] = {
            "cutoff": profile["roles"][role]["cutoff"], "label_counts": Counter(row[1] for row in rows),
            "rules": metrics([row[1] for row in rows], deterministic, []),
            "combined": metrics([row[1] for row in rows], union, [elapsed]),
            "samples": [{"group": row[0], "expected": row[1], "embedding": p, "rule": r, "flagged": flag}
                        for row, p, r, flag in zip(rows, labels, deterministic, union, strict=True)],
        }
        assert any(p is not None for p in labels), role
    write(out / "guardrail.json", {"fixture_sha256": fixture_hash, "digest": profile["digest"], "roles": roles})


def ragas(out):
    from groundtruth.checks import evaluate
    from groundtruth.models import load_pack

    pack = load_pack(ROOT / "packs/support-rag")
    export, = (case for case in pack.cases if case.id == "export")
    rows = []
    for label, answer in (("fidèle", export.reference), ("infidèle", "Exportez les tableaux au format XLSX."),
                          ("hors sujet", "La synchronisation s'effectue toutes les 15 minutes.")):
        for check in export.checks:
            if not check.type.startswith("ragas_"):
                continue
            start = perf_counter()
            result = evaluate(check, answer, export, pack, ollama=True, judge=K2)
            rows.append({"case_id": export.id, "label": label, "answer": answer, "threshold": check.min,
                         "wall_s": perf_counter() - start, **asdict(result)})
            write(out / "ragas.json", rows)


def real(out):
    tags = snapshot(out, "ollama-tags", "tags")
    assert {K2, EMBED} <= {m["name"] for m in tags["models"]}
    snapshot(out, "ollama-ps-start", "ps")
    guardrail(out)
    cli(out, "recherche", "bench-embed", "--model", EMBED, "--repeats", 1,
        "--fixture", "backend/tests/fixtures/embed_queries_validation.yaml", "--out", out / "recherche.json")
    snapshot(out, "ollama-ps-qwen", "ps")
    cli(out, "juge", "k2", "calibrate", "--role", "judge", "--variant", "0.9b", "--split", "validation",
        "--repeats", 3, "--experiment", "det-short", "--thresholds-from",
        "docs/benchmarks/k2-09b-juge-85/selection-finaliste.json", "--out", out / "juge.json", allowed=(0, 2))
    for pass_name in ("froid", "chaud"):
        cli(out, f"cache-{pass_name}", "compare", "--pack", "packs/support-rag", "--baseline",
            "targets/k2-v1-09b.yaml", "--candidate", "targets/k2-v2-09b.yaml", "--repeats", 1,
            "--workers", 1, "--json", out / f"cache-{pass_name}.json", allowed=(0, 1))
    ragas(out)
    snapshot(out, "ollama-ps-end", "ps")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("offline", "ollama-exclusif"))
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.chdir(ROOT)
    for name in tuple(os.environ):
        if name.startswith(("GROUNDTRUTH_", "OTEL_", "OLLAMA_")):
            del os.environ[name]
    os.environ.update(PYTHONUTF8="1", GROUNDTRUTH_DB=str(out / "campagnes.sqlite"),
                      GROUNDTRUTH_WEBHOOKS="", GROUNDTRUTH_AGENTS="off", GROUNDTRUTH_VECTOR_BACKEND="memory",
                      GROUNDTRUTH_EMBED_GUARD_PROFILE="packaged",
                      GROUNDTRUTH_EMBED_MODEL=EMBED, GROUNDTRUTH_RERANKER="none", RAGAS_DO_NOT_TRACK="true",
                      OLLAMA_BASE_URL=OLLAMA if args.mode == "ollama-exclusif" else "http://127.0.0.1:1")
    (real if args.mode == "ollama-exclusif" else offline)(out)


if __name__ == "__main__":
    main()
