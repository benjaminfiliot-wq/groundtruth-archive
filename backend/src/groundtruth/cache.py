import hashlib
import json
from .providers import embedding_model, ollama_url, render_prompt
from . import k2
from .storage import Database, connect, schema_connection


def generation_identity(target):
    if k2.is_k2(target.model) and target.provider != "stub":
        profile = k2.target_profile(target)
        url, model = profile.base_url, profile.model
    elif target.provider == "ollama":
        url, model = (target.base_url or ollama_url()).rstrip("/"), target.model
    else:
        return None  # Les fournisseurs OpenAI génériques n'exposent pas de digest portable.
    tags = k2.installed_models(url) or {}
    name = model.casefold()
    entry = tags.get(name) or tags.get(name.removesuffix(":latest") + ":latest")
    digest = entry.get("digest") if entry else None
    return (url, digest) if isinstance(digest, str) and digest.strip() else None


def cache_key(target, task, source, repeat, context=(), *, identity=None):
    profile = k2.target_profile(target) if k2.is_k2(target.model) and target.provider != "stub" else None
    parts = (
        "generation-v2", identity, target.provider, target.model, target.system_prompt,
        render_prompt(target, task, source, context), target.options, source, repeat, target.think,
        (profile.transport, profile.base_url, profile.model, profile.think, profile.options) if profile else None,
        embedding_model(),
    )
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
