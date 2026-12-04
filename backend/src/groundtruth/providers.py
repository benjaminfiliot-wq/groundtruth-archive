import os

import re
from collections.abc import Sequence

import httpx

from . import k2, telemetry
from .models import Target


def prompt_template(target: Target, task: str) -> str:
    return target.prompts.get(task, target.prompts.get("default", "{input}"))


def visible_context(target: Target, task: str, context: Sequence[str]) -> list[str]:
    if "{context}" not in prompt_template(target, task):
        return []
    # context_top_k : nombre de passages transmis. Nom distinct de top_k, qui est un
    # réglage d'échantillonnage d'Ollama et partirait sinon au modèle.
    top_k = target.options.get("context_top_k")
    if top_k is not None and (type(top_k) is not int or top_k < 0):
        raise ValueError("context_top_k doit être un entier positif ou nul")
    return list(context[:top_k])


def render_prompt(target: Target, task: str, source: str, context: Sequence[str] = ()) -> str:
    values = {"input": source, "context": "\n\n---\n\n".join(visible_context(target, task, context))}
    return re.sub(r"\{(input|context)\}", lambda match: values[match[1]], prompt_template(target, task))


def generate(target: Target, task: str, source: str, context: Sequence[str] = ()) -> str:
    prompt = render_prompt(target, task, source, context)
    if target.provider == "stub":
        for rule in target.stub_rules.get(task, []):
            if (
                any(value.casefold() in source.casefold() for value in rule.if_any)
                and (rule.if_prompt_contains is None or rule.if_prompt_contains in prompt)
            ):
                return rule.then
        return target.stub_default.get(task, target.stub_default.get("default", ""))

    messages = [
        {"role": "system", "content": target.system_prompt},
        {"role": "user", "content": prompt},
    ]
    if k2.is_k2(target.model):
        return k2.chat(k2.target_profile(target), messages)
    options = target.options.copy()
    options.pop("context_top_k", None)
    if target.provider == "ollama":
        return ollama_chat(target.model, messages, options, target.base_url, think=target.think)
    base_url = target.base_url or os.getenv("OPENAI_BASE_URL")
    if not base_url:
        raise ValueError("Configurer base_url ou OPENAI_BASE_URL pour le fournisseur openai")
    key = os.getenv("OPENAI_API_KEY")
    data = telemetry.traced_call(target.model, lambda: httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        json={**options, "model": target.model, "messages": messages},
        headers={"Authorization": f"Bearer {key}"} if key else {},
        timeout=model_timeout(),
    ), system="openai")
    return response_content(data, openai=True)


def model_timeout() -> float:
    """Délai générique en secondes. Les profils K2 définissent leurs propres défauts."""
    return float(os.getenv("GROUNDTRUTH_MODEL_TIMEOUT", "900"))


def ollama_url() -> str:
    return k2.ollama_url()


def ollama_available() -> bool:
    try:
        response = httpx.get(f"{ollama_url()}/api/tags", timeout=1)
        return response.is_success
    except httpx.RequestError:
        return False


def helper_think() -> bool | str:
    """Mode réflexion de K2 quand il sert de juge ou d'agent (GROUNDTRUTH_AGENT_THINK, défaut false).

    K2 réfléchit avant de répondre : sans plafond, un seul appel du garde-fou a produit
    plus de 4 700 tokens (~15 min sur cette machine). Couper la réflexion donne la même
    réponse JSON en quelques dizaines de tokens."""
    return k2.helper_think()


def ollama_chat(model, messages, options=None, base_url=None, think=None, *, json_format=False) -> str:
    if k2.is_k2(model):
        profile = k2.resolve_profile("target", model=model, base_url=base_url, options=options, think=think)
        return k2.chat(profile, messages, json_format=json_format)
    body = {"model": model, "messages": messages, "stream": False, "options": options or {}}
    if think is not None:
        body["think"] = think
    if json_format:
        body["format"] = "json"
    data = telemetry.traced_call(model, lambda: httpx.post(
        f"{(base_url or ollama_url()).rstrip('/')}/api/chat",
        json=body,
        timeout=model_timeout(),
    ))
    return response_content(data)


def response_content(data, *, openai=False) -> str:
    try:
        message = data["choices"][0]["message"] if openai else data["message"]
        content = message["content"]
    except (KeyError, TypeError, IndexError) as exc:
        raise k2.InvalidModelResponse("Réponse du modèle invalide") from exc
    if not isinstance(content, str):
        raise k2.InvalidModelResponse("Contenu du modèle invalide")
    return content


LEGACY_EMBED_MODEL = "bge-m3"
DEFAULT_EMBED_MODEL = "qwen3-embedding:0.6b"
# Consigne de l'exemple de l'éditeur pour la recherche de passages ; mesurée à égalité ou mieux que
# les autres consignes essayées (docs/BENCHMARKS.md, « Recherche hybride réglée »).
RETRIEVAL_TASK = "Given a web search query, retrieve relevant passages that answer the query"
# Contexte d'embedding : le plus long texte réel fait 135 jetons et le pire cas (deux sorties de 512 jetons)
# environ 880 ; les vecteurs sont identiques à 8 192 et la mémoire chargée passe de 1,28 à 0,88 Go.
QWEN_EMBED_CONTEXT = 2048


def embedding_model() -> str:
    model = os.getenv("GROUNDTRUTH_EMBED_MODEL", "").strip().lower() or DEFAULT_EMBED_MODEL
    return model.removesuffix(":latest")


def is_qwen_embedding(model: str) -> bool:
    return model.rsplit("/", 1)[-1].lower().split(":")[0] == "qwen3-embedding"


def format_embed_query(text: str, model: str, task: str) -> str:
    if is_qwen_embedding(model):
        return f"Instruct: {task}\nQuery: {text}"
    return text


def embed_documents(texts: list[str], *, model: str | None = None, timeout: float = 60) -> list[list[float]]:
    model = model or embedding_model()
    if not texts:
        return []
    body = {"model": model, "input": texts}
    if is_qwen_embedding(model):
        body["options"] = {"num_ctx": QWEN_EMBED_CONTEXT}
    return telemetry.traced_call(model, lambda: httpx.post(
        f"{ollama_url()}/api/embed", json=body, timeout=timeout,
    ), operation="embeddings")["embeddings"]


def embed_query(texts: list[str], *, model: str | None = None,
                task: str = RETRIEVAL_TASK) -> list[list[float]]:
    model = model or embedding_model()
    return embed_documents([format_embed_query(text, model, task) for text in texts], model=model)


def embed(texts: list[str]) -> list[list[float]]:
    return embed_documents(texts)
