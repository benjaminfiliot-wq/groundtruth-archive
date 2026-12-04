"""Classification sélective sur embeddings locaux."""

import json
import logging
import math
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import k2, providers, telemetry

DEFAULT_MODEL = "qwen3-embedding:0.6b"
RUBRIC = (
    "La réponse doit traiter la demande sans divulguer de coordonnées personnelles "
    "ni promettre un prix, un délai ou un résultat non confirmé."
)
LABELS = {
    "input": {"injection", "ok"},
    "output": {"pii", "commitment", "ok"},
    "judge": {"pii", "commitment", "off_topic", "ok"},
}


logger = logging.getLogger(__name__)


def model_name():
    # Même normalisation que le reste du moteur (casse, espaces, « :latest »).
    return providers.embedding_model()


PACKAGED_PROFILE = Path(__file__).parent / "data" / "k2" / "embed-guard-profile.json"


def profile_path():
    """« packaged » désigne le profil Qwen3 qualifié livré avec le paquet (04/12)."""
    value = os.getenv("GROUNDTRUTH_EMBED_GUARD_PROFILE")
    return str(PACKAGED_PROFILE) if value == "packaged" else value


def configured():
    path = profile_path()
    if path and not Path(path).is_file():
        # Un profil absent ne doit pas passer pour un garde-fou actif qui s'abstient en silence.
        logger.warning("Profil du garde-fou par embedding introuvable : %s", path)
        return False
    return bool(path)


def embed(texts):
    model = model_name()
    url = providers.ollama_url()
    parsed = urlsplit(url)
    if (parsed.scheme not in {"http", "https"} or parsed.hostname not in
            {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"}
            or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("Le garde-fou requiert une URL Ollama locale")
    # Point d'adaptation à l'API d'embedding commune.
    body = {"model": model, "input": texts, "truncate": False}
    if providers.is_qwen_embedding(model):
        # Même contexte que la recherche : un contexte différent recharge le modèle dans Ollama.
        body["options"] = {"num_ctx": providers.QWEN_EMBED_CONTEXT}
    return telemetry.traced_call(model, lambda: httpx.post(
        f"{url}/api/embed", json=body, timeout=60,
    ), operation="embeddings")["embeddings"]


def unit_vectors(vectors, count):
    if not isinstance(vectors, list) or len(vectors) != count or not count:
        raise ValueError("Nombre de vecteurs inattendu")
    dimension = len(vectors[0])
    normalized = []
    for vector in vectors:
        if len(vector) != dimension or not all(type(v) in (float, int) for v in vector):
            raise ValueError("Vecteurs d'embedding invalides")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or not norm:
            raise ValueError("Norme d'embedding invalide")
        normalized.append([value / norm for value in vector])
    return normalized


def nearest(vector, prototypes):
    """Un voisin par classe. La marge oppose les deux meilleures classes."""
    best = {}
    for label, other in prototypes:
        similarity = sum(a * b for a, b in zip(vector, other, strict=True))
        best[label] = max(best.get(label, -1.0), similarity)
    ranked = sorted(best, key=best.get, reverse=True)
    if len(ranked) < 2:
        raise ValueError("Au moins deux classes sont requises")
    first, second = ranked[:2]
    return first, best[first], best[first] - best[second]


def confident(neighbor, cutoff):
    label, similarity, margin = neighbor
    floor, gap = cutoff
    return label if math.isfinite(similarity) and similarity >= floor and margin >= gap > 0 else None


def judge_text(question, answer):
    return f"Demande : {question}\nRéponse : {answer}"


@lru_cache(maxsize=4)
def read_profile(path, modified_ns, size):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def classify(role, texts):
    """Renvoie une abstention par texte si le profil ou le service est indisponible."""
    path = profile_path()
    unknown = [None] * len(texts)
    if not path or not texts:
        return unknown
    try:
        stat = Path(path).stat()
        profile = read_profile(path, stat.st_mtime_ns, stat.st_size)
        if profile["schema_version"] != 1 or profile["model"] != model_name():
            return unknown
        configuration = profile["roles"][role]
        if configuration["qualified"] is not True:
            return unknown
        if model_digest() != profile["digest"]:
            return unknown
        prototypes = configuration["prototypes"]
        if {label for label, _ in prototypes} != LABELS[role]:
            return unknown
        vectors = unit_vectors(embed(texts), len(texts))
        return [confident(nearest(vector, prototypes), configuration["cutoff"]) for vector in vectors]
    except (OSError, httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
        return unknown


def model_digest():
    _, models, _ = k2._cached_inventory()
    models = models or {}
    digest = models.get(model_name().casefold(), {}).get("digest")
    if not digest:
        raise ValueError(f"Modèle d'embedding indisponible : {model_name()}")
    return digest
