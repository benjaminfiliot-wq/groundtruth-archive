import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .providers import render_prompt


def database_path(root: Path | None = None) -> Path:
    root = root or Path.cwd()
    if root.name == "backend" and not (root / "packs").exists():
        root = root.parent
    return Path(os.getenv("GROUNDTRUTH_DB", root / "data" / "groundtruth.db"))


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
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY, output TEXT NOT NULL, latency_s REAL NOT NULL
            )""")

    def get(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(
                "SELECT output, latency_s FROM cache WHERE key = ?", (key,)
            ).fetchone()

    def put(self, key, output, latency):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO cache VALUES (?, ?, ?)", (key, output, latency))
            return db.execute(
                "SELECT output, latency_s FROM cache WHERE key = ?", (key,)
            ).fetchone()
