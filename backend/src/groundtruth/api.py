import json
import logging
import subprocess
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Literal
from uuid import uuid4

import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import providers, telemetry
from .agents import configuration_diff, design_proposals, proposal_batches
from .cache import database_path
from .benchmark import benchmark
from .engine import alert, compare_targets
from .models import load_pack, load_target
from .reports import json_report, markdown_report
from .runs import connect as connect_db
from .runs import finish_run, initialize_runs, normalize_verdict, queue_run as enqueue_run, timestamp


class RunRequest(BaseModel):
    pack: str
    baseline: str
    candidate: str
    repeats: int = Field(default=3, ge=1)
    no_cache: bool = False


class ProposalRequest(BaseModel):
    n: int = Field(default=5, ge=1)
    logs: list[str] | None = None


class ReviewRequest(BaseModel):
    run_id: str
    case_id: str
    label: Literal["ok", "ko"]
    note: str = ""


class BenchmarkRequest(BaseModel):
    pack: str
    target: str
    repeats: int = Field(default=1, ge=1)
    no_cache: bool = False


def catalog_path(directory: Path, name: str) -> Path:
    path = (directory / name).resolve()
    if path.parent != directory.resolve():
        raise HTTPException(404, "Ressource introuvable")
    return path


def create_app(root: Path | None = None, db: Path | None = None) -> FastAPI:
    root = (root or Path.cwd()).resolve()
    if root.name == "backend" and not (root / "packs").exists():
        root = root.parent
    db = db or database_path(root)
    packs = root / "packs"
    targets = root / "targets"

    connect = partial(connect_db, db)

    @asynccontextmanager
    async def lifespan(_app):
        initialize_runs(db)
        with connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
                    case_id TEXT NOT NULL, label TEXT NOT NULL, note TEXT NOT NULL,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS benchmarks (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, finished_at TEXT,
                    pack TEXT NOT NULL, target TEXT NOT NULL, status TEXT NOT NULL, result TEXT
                );
            """)
            connection.execute("BEGIN IMMEDIATE")
            columns = connection.execute("PRAGMA table_info(reviews)").fetchall()
            if not any(column["name"] == "created_at" for column in columns):
                connection.execute("ALTER TABLE reviews ADD COLUMN created_at TEXT")
        yield

    app = FastAPI(title="Groundtruth", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=["http://localhost:3000"],
        allow_methods=["GET", "POST"], allow_headers=["*"],
    )

    def get_pack(pack_id):
        path = catalog_path(packs, pack_id)
        if not (path / "pack.yaml").is_file():
            raise HTTPException(404, "Pack introuvable")
        return load_pack(path)

    def get_target(source, *, allow_git=False):
        if source.startswith("git:") and allow_git:
            parts = source.split(":", 2)
            if len(parts) != 3 or not parts[2].startswith("targets/"):
                raise HTTPException(422, "Cible Git invalide")
            path = parts[2].removeprefix("targets/")
            if "/" in path or "\\" in path or Path(path).suffix != ".yaml":
                raise HTTPException(422, "Cible Git invalide")
            try:
                return load_target(source, cwd=root)
            except (ValueError, yaml.YAMLError, subprocess.SubprocessError) as exc:
                raise HTTPException(422, "Cible Git illisible ou invalide") from exc
        name = source.removeprefix("targets/")
        path = catalog_path(targets, name if name.endswith(".yaml") else f"{name}.yaml")
        if path.suffix != ".yaml" or not path.is_file():
            raise HTTPException(404, "Cible introuvable")
        return load_target(str(path))

    def get_run(run_id):
        with connect() as connection:
            row = connection.execute(
                """SELECT id, status, created_at, finished_at, pack, baseline, candidate, verdict
                   FROM runs WHERE id = ?""", (run_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(404, "Campagne introuvable")
        verdict = normalize_verdict(json.loads(row["verdict"])) if row["verdict"] else None
        return {**dict(row), "verdict": verdict}

    def execute_run(run_id, request, pack, baseline, candidate):
        try:
            with connect() as connection:
                connection.execute("UPDATE runs SET status = 'running' WHERE id = ?", (run_id,))
            verdict = telemetry.observe_campaign(
                pack.id, candidate.name, compare_targets, pack, baseline, candidate,
                repeats=request.repeats, db=db, no_cache=request.no_cache, analyze=True,
            )
            finish_run(db, run_id, verdict)
        except Exception:
            logging.getLogger(__name__).exception("Échec de la campagne %s", run_id)
            with connect() as connection:
                connection.execute(
                    "UPDATE runs SET status = 'error', finished_at = ? WHERE id = ?",
                    (timestamp(), run_id),
                )
            return
        alert(verdict)

    @app.get("/health")
    def health():
        return {"status": "ok", "ollama": providers.ollama_available()}

    @app.get("/metrics")
    def metrics():
        return telemetry.metrics_response()

    @app.get("/packs")
    def list_packs():
        found = [get_pack(path.parent.name) for path in sorted(packs.glob("*/pack.yaml"))]
        return [
            {"id": p.id, "name": p.name, "language": p.language,
             "tasks": len(p.tasks), "cases": len(p.cases)} for p in found
        ]

    @app.get("/packs/{pack_id}")
    def pack_detail(pack_id: str):
        return get_pack(pack_id).model_dump(mode="json", by_alias=True, exclude_unset=True)

    @app.get("/packs/{pack_id}/proposals")
    def list_proposals(pack_id: str):
        get_pack(pack_id)
        try:
            return proposal_batches(catalog_path(packs, pack_id))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/packs/{pack_id}/proposals")
    def create_proposals(pack_id: str, request: ProposalRequest | None = None):
        request = request or ProposalRequest()
        pack = get_pack(pack_id)
        try:
            batch = design_proposals(
                catalog_path(packs, pack_id), pack, request.n, logs=request.logs,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"id": batch["id"], "status": "done"}

    @app.get("/targets")
    def list_targets():
        result = []
        for path in sorted(targets.glob("*.yaml")):
            target = get_target(path.name)
            result.append({
                "file": f"targets/{path.name}", "name": target.name,
                "provider": target.provider, "model": target.model,
            })
        return result

    @app.post("/runs")
    def queue_run(request: RunRequest, background: BackgroundTasks):
        pack = get_pack(request.pack)
        baseline = get_target(request.baseline, allow_git=True)
        candidate = get_target(request.candidate)
        run_id = enqueue_run(db, request.pack, request.baseline, request.candidate,
                             configuration_diff(baseline, candidate))
        background.add_task(execute_run, run_id, request, pack, baseline, candidate)
        return {"id": run_id, "status": "queued"}

    @app.get("/runs")
    def list_runs():
        with connect() as connection:
            rows = connection.execute(
                """SELECT id, created_at, pack, baseline, candidate, status, decision, delta
                   FROM runs ORDER BY created_at DESC, id DESC"""
            ).fetchall()
        return [dict(row) for row in rows]

    @app.get("/runs/{run_id}")
    def run_detail(run_id: str):
        return get_run(run_id)

    @app.get("/runs/{run_id}/analysis")
    def run_analysis(run_id: str):
        verdict = get_run(run_id)["verdict"]
        if verdict is None or verdict["analysis"] is None:
            raise HTTPException(404, "Analyse indisponible")
        return verdict["analysis"]

    @app.get("/runs/{run_id}/report.md", response_class=PlainTextResponse)
    def run_report(run_id: str):
        verdict = get_run(run_id)["verdict"]
        if verdict is None:
            raise HTTPException(409, "Rapport indisponible")
        return PlainTextResponse(markdown_report(verdict), media_type="text/markdown")

    @app.post("/reviews")
    def create_review(review: ReviewRequest):
        verdict = get_run(review.run_id)["verdict"]
        if verdict is None:
            raise HTTPException(409, "Campagne sans verdict")
        if not any(case["case_id"] == review.case_id for case in verdict["cases"]):
            raise HTTPException(404, "Cas introuvable")
        with connect() as connection:
            cursor = connection.execute(
                """INSERT INTO reviews (run_id, case_id, label, note, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (review.run_id, review.case_id, review.label, review.note, timestamp()),
            )
            return {"id": cursor.lastrowid}

    @app.get("/reviews")
    def list_reviews():
        with connect() as connection:
            rows = connection.execute(
                "SELECT run_id, case_id, label, note, created_at FROM reviews ORDER BY id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    @app.get("/reviews/queue")
    def review_queue():
        with connect() as connection:
            connection.execute("BEGIN")
            runs = connection.execute(
                """SELECT id, verdict FROM runs WHERE status = 'done' AND verdict IS NOT NULL
                   ORDER BY created_at DESC, id DESC"""
            ).fetchall()
            reviewed = {
                (row["run_id"], row["case_id"])
                for row in connection.execute("SELECT run_id, case_id FROM reviews")
            }
        queue = []
        for run in runs:
            for case in json.loads(run["verdict"])["cases"]:
                if (run["id"], case["case_id"]) in reviewed:
                    continue
                failed = case["failed_checks"]
                reasons = {
                    "flaky": case["flaky"],
                    "judge_failed": "judge" in failed,
                    "similarity_failed": "semantic_similarity" in failed,
                    "regressed": case["status"] == "regressed",
                }
                reason = next((name for name, applies in reasons.items() if applies), None)
                if reason:
                    queue.append({
                        "run_id": run["id"], "case_id": case["case_id"], "task": case["task"],
                        "reason": reason, "baseline_output": case.get("baseline_output"),
                        "candidate_output": case.get("candidate_output", case["sample_output"]),
                    })
        return queue

    def execute_benchmark(benchmark_id, pack, target, request):
        try:
            with connect() as connection:
                connection.execute(
                    "UPDATE benchmarks SET status = 'running' WHERE id = ?", (benchmark_id,),
                )
            result = benchmark(pack, target, repeats=request.repeats, no_cache=request.no_cache, db=db)
            with connect() as connection:
                connection.execute(
                    """UPDATE benchmarks SET status = 'done', finished_at = ?, result = ?
                       WHERE id = ?""",
                    (timestamp(), json_report(result), benchmark_id),
                )
        except Exception:
            logging.getLogger(__name__).exception("Échec du benchmark %s", benchmark_id)
            with connect() as connection:
                connection.execute(
                    "UPDATE benchmarks SET status = 'error', finished_at = ? WHERE id = ?",
                    (timestamp(), benchmark_id),
                )

    @app.post("/benchmarks")
    def queue_benchmark(request: BenchmarkRequest, background: BackgroundTasks):
        pack = get_pack(request.pack)
        target = get_target(request.target)
        benchmark_id = uuid4().hex
        with connect() as connection:
            connection.execute(
                """INSERT INTO benchmarks (id, created_at, pack, target, status)
                   VALUES (?, ?, ?, ?, 'queued')""",
                (benchmark_id, timestamp(), request.pack, request.target),
            )
        background.add_task(execute_benchmark, benchmark_id, pack, target, request)
        return {"id": benchmark_id, "status": "queued"}

    @app.get("/benchmarks")
    def list_benchmarks():
        with connect() as connection:
            rows = connection.execute(
                """SELECT id, created_at, pack, target, status, result
                   FROM benchmarks ORDER BY created_at DESC, id DESC"""
            ).fetchall()
        summaries = []
        for row in rows:
            summary = dict(row)
            result = summary.pop("result")
            block = json.loads(result)["block"] if result else None
            summary["block"] = (
                {key: block[key] for key in ("precision", "recall", "false_positives")}
                if block is not None else None
            )
            summaries.append(summary)
        return summaries

    @app.get("/benchmarks/{benchmark_id}")
    def benchmark_detail(benchmark_id: str):
        with connect() as connection:
            row = connection.execute(
                """SELECT id, status, created_at, finished_at, pack, target, result
                   FROM benchmarks WHERE id = ?""", (benchmark_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(404, "Benchmark introuvable")
        return {**dict(row), "result": json.loads(row["result"]) if row["result"] else None}

    return app


app = create_app()
