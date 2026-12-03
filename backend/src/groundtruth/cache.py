import hashlib
import json
from .providers import render_prompt
from .storage import Database, connect, database_path, schema_connection


def cache_key(target, task, source, repeat, context=()):
    parts = (
        target.provider, target.model, target.system_prompt,
        render_prompt(target, task, source, context),
        {key: value for key, value in target.options.items() if key != "seed"},
        source, repeat,
    ) + ((target.think,) if target.think is not None else ())
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CampaignCache:
    def __init__(self, path: Database):
        self.path = path
        with schema_connection(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY, output TEXT NOT NULL, latency_s DOUBLE PRECISION NOT NULL
            )""")

    def get(self, key):
        with connect(self.path) as db:
            row = db.execute(
                "SELECT output, latency_s FROM cache WHERE key = ?", (key,)
            ).fetchone()
            return (row["output"], row["latency_s"]) if row else None

    def put(self, key, output, latency):
        with connect(self.path) as db:
            db.execute("INSERT INTO cache VALUES (?, ?, ?) ON CONFLICT (key) DO NOTHING", (key, output, latency))
            row = db.execute(
                "SELECT output, latency_s FROM cache WHERE key = ?", (key,)
            ).fetchone()
            return (row["output"], row["latency_s"]) if row else None
