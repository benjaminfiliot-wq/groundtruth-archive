import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
    finally:
        connection.close()


def initialize_runs(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, finished_at TEXT,
                pack TEXT NOT NULL, baseline TEXT NOT NULL, candidate TEXT NOT NULL,
                status TEXT NOT NULL, decision TEXT, delta REAL, verdict TEXT
            );
            CREATE TABLE IF NOT EXISTS run_diffs (
                run_id TEXT PRIMARY KEY REFERENCES runs(id), lines TEXT NOT NULL
            );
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
    with connect(path) as connection:
        connection.execute(
            """UPDATE runs SET status = 'done', finished_at = ?, decision = ?,
               delta = ?, verdict = ? WHERE id = ?""",
            (timestamp(), verdict["decision"], verdict["delta"],
             json.dumps(verdict, ensure_ascii=False), run_id),
        )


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


def normalize_verdict(verdict):
    verdict.setdefault("analysis", None)
    verdict.setdefault("cache", {"hits": 0, "misses": 0})
    for case in verdict["cases"]:
        case.setdefault("baseline_output", None)
        case.setdefault("candidate_output", case.get("sample_output"))
    return verdict
