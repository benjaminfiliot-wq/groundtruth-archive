import argparse
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import httpx
import yaml

from .agents import attach_analysis, configuration_diff, design_proposals
from .benchmark import benchmark
from .embed_benchmark import benchmark_embeddings
from . import k2, k2_eval, k2_judge_packs, k2_reports
from .storage import DATABASE_ERRORS, database_path
from .engine import alert, compare_targets, run_campaign
from .models import load_pack, load_target
from .reports import json_report, markdown_report
from .retrieval import COLLECTIONS, FAILURES, failure_documents, search
from .runs import finish_run, initialize_runs, load_comparison, queue_run, run_pack, save_analysis, timestamp


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("entier strictement positif attendu")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="groundtruth")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate").add_argument("pack", help="dossier d'un pack, ou fichier YAML d'une cible")
    lookup = commands.add_parser("search")
    lookup.add_argument("--collection", choices=COLLECTIONS, default=FAILURES)
    lookup.add_argument("--q", required=True)
    lookup.add_argument("--k", type=positive, default=10)
    embed_bench = commands.add_parser("bench-embed")
    embed_bench.add_argument("--model", required=True)
    embed_bench.add_argument("--batch-size", type=positive, default=8)
    embed_bench.add_argument("--repeats", type=positive, default=3)
    embed_bench.add_argument("--query-task", help="Consigne Qwen3 à évaluer")
    embed_bench.add_argument("--vector-weight", type=float, help="Poids vectoriel dans RRF (défaut : réglage de la recherche)")
    embed_bench.add_argument("--fixture", type=Path, help="Jeu annoté relatif à la racine (défaut : jeu de calibration)")
    embed_bench.add_argument("--out", type=Path)
    agents = commands.add_parser("agents").add_subparsers(dest="agent", required=True)
    design = agents.add_parser("design")
    design.add_argument("--pack", type=Path, required=True)
    design.add_argument("--n", type=positive, default=5)
    design.add_argument("--logs", type=Path, help="Fichier YAML ou JSON de journaux anonymisés")
    agents.add_parser("analyze").add_argument("--run", required=True)
    k2_commands = commands.add_parser("k2").add_subparsers(dest="k2_command", required=True)
    calibrate = k2_commands.add_parser("calibrate")
    calibrate.add_argument("--role", choices=(*k2_eval.ROLES, "all"), required=True)
    calibrate.add_argument("--variant", choices=(*k2.K2_VARIANTS, "all"), required=True)
    calibrate.add_argument("--split", choices=("calibration", "selection", "validation"), required=True)
    calibrate.add_argument("--repeats", type=positive, default=1)
    calibrate.add_argument("--thresholds-from", type=Path)
    calibrate.add_argument("--experiment", choices=k2_eval.EXPERIMENTS, default="reference")
    calibrate.add_argument("--out", type=Path, required=True)
    embed_guard = k2_commands.add_parser("embed-guard")
    embed_guard.add_argument("--profile", type=Path, required=True)
    embed_guard.add_argument("--out", type=Path, required=True)
    embed_guard.add_argument("--compare-k2", action="store_true")
    embed_guard.add_argument("--k2-schema", action="store_true")
    judge_packs = k2_commands.add_parser("judge-packs")
    judge_packs.add_argument("--packs", type=Path, default=Path("packs"))
    judge_packs.add_argument("--variant", choices=tuple(k2.K2_VARIANTS), default=k2.DEFAULT_VARIANT)
    judge_packs.add_argument("--repeats", type=positive, default=3)
    judge_packs.add_argument("--max-minutes", type=positive, help="Arrêt propre au-delà de cette durée")
    judge_packs.add_argument("--dry-run", action="store_true", help="Liste les contre-exemples, sans appeler K2")
    judge_packs.add_argument("--out", type=Path, required=True)
    summarize = k2_commands.add_parser("summarize")
    summarize.add_argument("--reports", type=Path, required=True)
    summarize.add_argument("--benchmarks", type=Path, required=True)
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
            options.add_argument("--seed", type=int)

    args = parser.parse_args(argv)
    try:
        if args.command == "bench-embed":
            report = json_report(benchmark_embeddings(
                args.model, batch_size=args.batch_size, repeats=args.repeats,
                query_task=args.query_task, vector_weight=args.vector_weight, fixture=args.fixture))
            if args.out:
                args.out.write_text(report, encoding="utf-8")
            print(report, end="")
            return 0
        if args.command == "k2":
            return run_k2_command(args)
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
        if args.command == "validate" and Path(args.pack).is_file():
            target = load_target(args.pack)
            print(f"Cible {target.name} valide (fournisseur {target.provider}, schéma v{target.schema_version})")
            return 0
        pack = load_pack(args.pack)
        if args.command == "validate":
            print(f"Pack {pack.id} valide ({len(pack.cases)} cas, schéma v{pack.schema_version})")
            return 0
        settings = {
            "repeats": args.repeats, "workers": args.workers, "judge": args.judge,
            "no_cache": args.no_cache,
        }
        if args.command == "run":
            print(json_report(run_campaign(pack, load_target(args.target), **settings).as_json()), end="")
        elif args.command == "benchmark":
            print(json_report(benchmark(
                pack, load_target(args.target), include_warn=args.include_warn, seed=args.seed, **settings,
            )), end="")
        else:
            baseline, candidate = load_target(args.baseline), load_target(args.candidate)
            db = database_path()
            started_at = timestamp()
            before = perf_counter()
            verdict = compare_targets(pack, baseline, candidate, analyze=args.analyze, db=db, **settings)
            elapsed = perf_counter() - before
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
                if args.json.resolve().is_relative_to((Path.cwd() / "reports" / "k2").resolve()) and any(
                    target.provider != "stub" and k2.is_k2(target.model) for target in (baseline, candidate)
                ):
                    inventories = {}
                    k2_reports.write_metadata(args.json, {
                        "run_id": run_id, "created_at": started_at, "pack": pack.id,
                        "baseline": k2_reports.describe_target(baseline, args.baseline, inventories),
                        "candidate": k2_reports.describe_target(candidate, args.candidate, inventories),
                        "repeats": args.repeats, "workers": args.workers, "elapsed_s": elapsed,
                    })
            print(markdown, end="")
            return int(verdict["decision"] == "BLOCK" or (
                verdict["decision"] == "WARN" and args.fail_on == "warn"
            ))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError,
            httpx.HTTPError, *DATABASE_ERRORS, yaml.YAMLError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    return 0


def run_k2_command(args):
    if args.k2_command == "embed-guard":
        from .embed_guard_eval import run

        if args.k2_schema and not args.compare_k2:
            raise ValueError("--k2-schema exige --compare-k2")
        run(args.profile, args.out, compare_k2=args.compare_k2, constrained=args.k2_schema)
        return 0
    if args.k2_command == "judge-packs":
        if args.dry_run:
            report = k2_judge_packs.dry_run(args.packs)
        else:
            report = k2_judge_packs.evaluate(args.packs, variant=args.variant, repeats=args.repeats,
                                             max_seconds=args.max_minutes and args.max_minutes * 60)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        k2_reports.atomic_write(args.out, json_report(report))
        print(f"judge-packs : {report.get('status', 'plan')}, {len(report['samples'])} essais")
        return 2 if report.get("status") == "error" else 0
    if args.k2_command == "summarize":
        rows = k2_reports.collect_reports(args.reports)
        k2_reports.update_benchmarks(args.benchmarks, rows)
        return 0
    roles = k2_eval.ROLES if args.role == "all" else (args.role,)
    if args.experiment == "scale" and roles != ("judge",):
        raise ValueError("L’expérience scale exige --role judge")
    variants = tuple(k2.K2_VARIANTS) if args.variant == "all" else (args.variant,)
    calibration = k2_reports.read_json(args.thresholds_from) if args.thresholds_from else None
    if args.split == "validation" and "judge" in roles:
        if not isinstance(calibration, dict) or calibration.get("schema_version") != 1 or (
            calibration.get("split") not in ("calibration", "selection")
        ):
            raise ValueError("La validation du juge exige un rapport de calibration v1")
    installed = k2.installed_models()
    report = {"schema_version": 1, "split": args.split, "repeats": args.repeats,
              "fixture_sha256": {}, "results": []}
    for role in roles:
        part = k2_eval.evaluate_role(role, variants, split=args.split, repeats=args.repeats,
                                    calibration=calibration, installed=installed,
                                    experiment=args.experiment)
        report["fixture_sha256"].update(part["fixture_sha256"])
        report["results"].extend(part["results"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    k2_reports.atomic_write(args.out, json_report(report))
    if args.split == "validation" and args.repeats < 3:
        print("Validation diagnostique : la qualification exige trois répétitions.")
    elif args.split == "validation":
        for role in roles:
            model = k2_eval.selected_variant(report["results"], role)
            if args.experiment == "reference":
                print(f"{role} : {model or 'aucun profil validé'}")
            else:
                print(f"{role} : {model or 'aucun modèle aux seuils'} (expérience {args.experiment})")
    return 2 if any(result["status"] == "error" for result in report["results"]) else 0
