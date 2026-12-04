import hashlib
import json
from .providers import LEGACY_EMBED_MODEL, embedding_model, render_prompt
from . import k2
from .storage import Database, connect, database_path, schema_connection


def cache_key(target, task, source, repeat, context=()):
    parts = (
        target.provider, target.model, target.system_prompt,
        render_prompt(target, task, source, context),
        {key: value for key, value in target.options.items() if key != "seed"},
        source, repeat,
    ) + ((target.think,) if target.think is not None else ())
    if k2.is_k2(target.model):
        profile = k2.target_profile(target)
        original_options = {key: value for key, value in target.options.items() if key != "context_top_k"}
        migrated = (profile.options != original_options or profile.think != target.think
                    or profile.model != target.model or profile.transport != "ollama_chat"
                    or profile.base_url != "http://localhost:11434")
        if migrated:
            parts += ("k2-profile-v1", profile.transport, profile.base_url, profile.think,
                      {key: value for key, value in profile.options.items() if key != "seed"})
    model = embedding_model()
    # Les clés historiques appartiennent à bge-m3.
    if model != LEGACY_EMBED_MODEL:
        parts += ("embedding-model", model)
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
