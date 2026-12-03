import argparse
import subprocess
import sys
from pathlib import Path

import httpx
import yaml

from .agents import attach_analysis, configuration_diff, design_proposals
from .benchmark import benchmark
from .storage import DATABASE_ERRORS, database_path
from .engine import alert, compare_targets, run_campaign
from .models import load_pack, load_target
from .reports import json_report, markdown_report
from .retrieval import COLLECTIONS, FAILURES, failure_documents, search
from .runs import finish_run, initialize_runs, load_comparison, queue_run, run_pack, save_analysis


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("entier strictement positif attendu")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="groundtruth")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate").add_argument("pack")
    lookup = commands.add_parser("search")
    lookup.add_argument("--collection", choices=COLLECTIONS, default=FAILURES)
    lookup.add_argument("--q", required=True)
    lookup.add_argument("--k", type=positive, default=10)
    agents = commands.add_parser("agents").add_subparsers(dest="agent", required=True)
    design = agents.add_parser("design")
    design.add_argument("--pack", type=Path, required=True)
    design.add_argument("--n", type=positive, default=5)
    design.add_argument("--logs", type=Path, help="Fichier YAML ou JSON de journaux anonymisés")
    agents.add_parser("analyze").add_argument("--run", required=True)
    for command in ("run", "compare", "benchmark"):
        options = commands.add_parser(command)
        options.add_argument("--pack", required=True)
        options.add_argument("--repeats", type=positive, default=1 if command == "benchmark" else 3)
        options.add_argument("--workers", type=positive, default=2)
        options.add_argument("--judge")
        options.add_argument("--no-cache", action="store_true")
        if command == "compare":
            options.add_argument("--baseline", required=True)
            options.add_argument("--candidate", required=True)
            options.add_argument("--out", type=Path)
            options.add_argument("--json", type=Path)
            options.add_argument("--fail-on", choices=("block", "warn"), default="block")
            options.add_argument("--analyze", action="store_true")
        else:
            options.add_argument("--target", required=True)
        if command == "benchmark":
            options.add_argument("--include-warn", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "search":
            print(json_report(search(args.q, args.collection, k=args.k)), end="")
            return 0
        if args.command == "agents":
            if args.agent == "design":
                logs = yaml.safe_load(args.logs.read_text(encoding="utf-8")) if args.logs else None
                result = design_proposals(args.pack, load_pack(args.pack), args.n, logs=logs)
            else:
                db = database_path()
                verdict, diff = load_comparison(db, args.run)
                if verdict["decision"] == "PASS":
                    raise ValueError("L’analyse s’applique aux campagnes WARN ou BLOCK")
                if verdict["analysis"] is None:
                    history = failure_documents(db, pack_id=run_pack(db, args.run), exclude_run=args.run)
                    verdict = attach_analysis(verdict, diff, history=history)
                    save_analysis(db, args.run, verdict)
                result = verdict["analysis"]
            print(json_report(result), end="")
            return 0
        pack = load_pack(args.pack)
        if args.command == "validate":
            print(f"Pack {pack.id} valide ({len(pack.cases)} cas)")
            return 0
        settings = {
            "repeats": args.repeats, "workers": args.workers, "judge": args.judge,
            "no_cache": args.no_cache,
        }
        if args.command == "run":
            print(json_report(run_campaign(pack, load_target(args.target), **settings).as_json()), end="")
        elif args.command == "benchmark":
            print(json_report(benchmark(
                pack, load_target(args.target), include_warn=args.include_warn, **settings,
            )), end="")
        else:
            baseline, candidate = load_target(args.baseline), load_target(args.candidate)
            db = database_path()
            verdict = compare_targets(pack, baseline, candidate, analyze=args.analyze, db=db, **settings)
            initialize_runs(db)
            run_id = queue_run(db, pack.id, args.baseline, args.candidate,
                               configuration_diff(baseline, candidate))
            finish_run(db, run_id, verdict)
            print(f"Campagne {run_id}", file=sys.stderr)
            alert(verdict)
            markdown = markdown_report(verdict)
            if args.out:
                args.out.write_text(markdown, encoding="utf-8")
            if args.json:
                args.json.write_text(json_report(verdict), encoding="utf-8")
            print(markdown, end="")
            return int(verdict["decision"] == "BLOCK" or (
                verdict["decision"] == "WARN" and args.fail_on == "warn"
            ))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError,
            httpx.HTTPError, *DATABASE_ERRORS, yaml.YAMLError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    return 0
