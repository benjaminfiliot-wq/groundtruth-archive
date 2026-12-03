import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from .storage import connect, schema_connection


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize_runs(path):
    with schema_connection(path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, finished_at TEXT,
                pack TEXT NOT NULL, baseline TEXT NOT NULL, candidate TEXT NOT NULL,
                status TEXT NOT NULL, decision TEXT, delta DOUBLE PRECISION, verdict TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS run_diffs (
                run_id TEXT PRIMARY KEY REFERENCES runs(id), lines TEXT NOT NULL
            )
        """)


def queue_run(path, pack, baseline, candidate, diff):
    run_id = uuid4().hex
    with connect(path) as connection:
        connection.execute(
            """INSERT INTO runs (id, created_at, pack, baseline, candidate, status)
               VALUES (?, ?, ?, ?, ?, 'queued')""",
            (run_id, timestamp(), pack, baseline, candidate),
        )
        connection.execute("INSERT INTO run_diffs VALUES (?, ?)", (run_id, json.dumps(diff)))
    return run_id


def finish_run(path, run_id, verdict):
    from .retrieval import index_failures

    with connect(path) as connection:
        row = connection.execute(
            """UPDATE runs SET status = 'done', finished_at = ?, decision = ?,
               delta = ?, verdict = ? WHERE id = ? RETURNING pack""",
            (timestamp(), verdict["decision"], verdict["delta"],
             json.dumps(verdict, ensure_ascii=False), run_id),
        ).fetchone()
    if row:
        try:
            index_failures(run_id, row["pack"], verdict)
        except Exception as exc:
            # La recherche peut reconstruire les vecteurs depuis le verdict déjà validé.
            logging.getLogger(__name__).warning("Indexation différée pour %s (%s)", run_id, type(exc).__name__)


def load_comparison(path, run_id):
    initialize_runs(path)
    with connect(path) as connection:
        row = connection.execute(
            """SELECT r.status, r.verdict, d.lines FROM runs r
               LEFT JOIN run_diffs d ON d.run_id = r.id WHERE r.id = ?""", (run_id,),
        ).fetchone()
    if not row or row["status"] != "done" or not row["verdict"]:
        raise ValueError(f"Campagne terminée introuvable : {run_id}")
    return normalize_verdict(json.loads(row["verdict"])), json.loads(row["lines"] or "[]")


def save_analysis(path, run_id, verdict):
    with connect(path) as connection:
        connection.execute(
            "UPDATE runs SET verdict = ? WHERE id = ?",
            (json.dumps(verdict, ensure_ascii=False), run_id),
        )


def run_pack(path, run_id):
    with connect(path) as connection:
        return connection.execute("SELECT pack FROM runs WHERE id = ?", (run_id,)).fetchone()["pack"]


def normalize_verdict(verdict):
    verdict.setdefault("analysis", None)
    verdict.setdefault("cache", {"hits": 0, "misses": 0})
    for case in verdict["cases"]:
        case.setdefault("baseline_output", None)
        case.setdefault("candidate_output", case.get("sample_output"))
    return verdict
