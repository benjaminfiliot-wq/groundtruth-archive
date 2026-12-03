import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Event, Thread
from uuid import uuid4

from .storage import DATABASE_ERRORS, connect, scheduler_lock, schema_connection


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
        columns = {
            "finished_at": "TEXT",
            "trigger": "TEXT NOT NULL DEFAULT 'manuel'",
            "request_id": "TEXT",
            "failure_reason": "TEXT",
            "job": "TEXT",
            "exclusive": "INTEGER",
            "queue_position": "BIGINT",
        }
        column_query = (
            "SELECT attname AS name FROM pg_attribute WHERE attrelid = 'runs'::regclass AND attnum > 0 AND NOT attisdropped"
            if isinstance(path, str) else "PRAGMA table_info(runs)"
        )
        existing = {row["name"] for row in connection.execute(column_query)}
        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE runs ADD COLUMN {name} {definition}")
        connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS runs_request_id ON runs(request_id)")
        connection.execute("""
            CREATE INDEX IF NOT EXISTS runs_waiting ON runs(exclusive, queue_position)
            WHERE status = 'queued' AND job IS NOT NULL
        """)


def existing_request(connection, request_id):
    if request_id is None:
        return None
    row = connection.execute(
        "SELECT id, status FROM runs WHERE request_id = ?", (request_id,),
    ).fetchone()
    return {**dict(row), "duplicate": True} if row is not None else None


def enqueue_job(path, request, diff, job, exclusive):
    # La création et l'attribution de la position FIFO sont sérialisées.
    with schema_connection(path) as connection:
        if previous := existing_request(connection, request.request_id):
            return previous
        run_id = uuid4().hex
        connection.execute(
            """INSERT INTO runs
               (id, created_at, pack, baseline, candidate, status, trigger, request_id,
                job, exclusive, queue_position)
               VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?,
                       (SELECT COALESCE(MAX(queue_position), 0) + 1 FROM runs))""",
            (run_id, timestamp(), request.pack, request.baseline, request.candidate,
             request.trigger, request.request_id, job, int(exclusive)),
        )
        connection.execute("INSERT INTO run_diffs VALUES (?, ?)", (run_id, json.dumps(diff)))
    return {"id": run_id, "status": "queued", "duplicate": False}


def claim_job(path, exclusive):
    with connect(path) as connection:
        row = connection.execute(
            """SELECT id, job FROM runs
               WHERE status = 'queued' AND job IS NOT NULL AND exclusive = ?
               ORDER BY queue_position LIMIT 1""",
            (int(exclusive),),
        ).fetchone()
        if row is not None:
            connection.execute("UPDATE runs SET status = 'running' WHERE id = ?", (row["id"],))
        return row


def dispatch_jobs(path, execute, stopping, changed):
    logger = logging.getLogger(__name__)
    active = {True: set(), False: set()}
    capacity = {True: 1, False: 4}
    with ThreadPoolExecutor(max_workers=sum(capacity.values())) as pool:
        while not stopping.is_set():
            changed.clear()
            for exclusive, pending in active.items():
                for future in tuple(pending):
                    if future.done():
                        pending.remove(future)
                        if error := future.exception():
                            logger.error("Échec du traitement d'une campagne", exc_info=error)
                try:
                    while len(pending) < capacity[exclusive] and not stopping.is_set():
                        row = claim_job(path, exclusive)
                        if row is None:
                            break
                        future = pool.submit(execute, row["id"], row["job"])
                        pending.add(future)
                        future.add_done_callback(lambda _: changed.set())
                except DATABASE_ERRORS:
                    logger.exception("Lecture de la file impossible")
            changed.wait(timeout=1)


@contextmanager
def run_scheduler(path, execute, changed):
    with scheduler_lock(path):
        with connect(path) as connection:
            connection.execute(
                """UPDATE runs SET status = 'error', finished_at = ?, failure_reason = ?,
                       job = NULL WHERE status = 'running'""",
                (timestamp(), "Campagne interrompue avant le redémarrage de l'API"),
            )
            connection.execute("UPDATE runs SET status = 'error' WHERE status = 'failed'")
        stopping = Event()
        dispatcher = Thread(target=dispatch_jobs, args=(path, execute, stopping, changed))
        dispatcher.start()
        try:
            yield
        finally:
            stopping.set()
            changed.set()
            dispatcher.join()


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
               delta = ?, verdict = ?, job = NULL WHERE id = ? RETURNING pack""",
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
