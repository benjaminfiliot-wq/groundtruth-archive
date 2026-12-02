import argparse
import subprocess
import sys
from pathlib import Path

import httpx
import yaml

from .benchmark import benchmark
from .engine import alert, compare_targets, run_campaign
from .models import load_pack, load_target
from .reports import json_report, markdown_report


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("entier strictement positif attendu")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="groundtruth")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate").add_argument("pack")
    for command in ("run", "compare", "benchmark"):
        options = commands.add_parser(command)
        options.add_argument("--pack", required=True)
        options.add_argument("--repeats", type=positive, default=1 if command == "benchmark" else 3)
        options.add_argument("--workers", type=positive, default=2)
        options.add_argument("--judge")
        if command == "compare":
            options.add_argument("--baseline", required=True)
            options.add_argument("--candidate", required=True)
            options.add_argument("--out", type=Path)
            options.add_argument("--json", type=Path)
            options.add_argument("--fail-on", choices=("block", "warn"), default="block")
        else:
            options.add_argument("--target", required=True)
        if command == "benchmark":
            options.add_argument("--include-warn", action="store_true")

    args = parser.parse_args(argv)
    try:
        pack = load_pack(args.pack)
        if args.command == "validate":
            print(f"Pack {pack.id} valide ({len(pack.cases)} cas)")
            return 0
        settings = {"repeats": args.repeats, "workers": args.workers, "judge": args.judge}
        if args.command == "run":
            print(json_report(run_campaign(pack, load_target(args.target), **settings).as_json()), end="")
        elif args.command == "benchmark":
            print(json_report(benchmark(
                pack, load_target(args.target), include_warn=args.include_warn, **settings,
            )), end="")
        else:
            verdict = compare_targets(
                pack, load_target(args.baseline), load_target(args.candidate), **settings,
            )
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
            httpx.HTTPError, yaml.YAMLError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    return 0
