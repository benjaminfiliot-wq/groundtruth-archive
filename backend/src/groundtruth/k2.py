"""Résolution et transport des profils K2 locaux."""
import math
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from time import monotonic
from urllib.parse import urlsplit

import httpx

from . import telemetry


@dataclass(frozen=True)
class Variant:
    model: str
    reference_write_tps: float


K2_VARIANTS = {
    "0.9b": Variant("ifm/k2-horizon:0.9b", 25.5),
}
DETERMINISTIC_ROLES = ("guardrail", "judge")
K2_BUDGETS = {
    "target": (8192, 512, 120),
    "guardrail": (8192, 512, 60),
    "judge": (8192, 128, 45),
    "analyst": (16384, 768, 120),
    "designer": (16384, 1024, 120),
    "reranker": (8192, 256, 60),
    "ragas": (16384, 512, 90),
}
LEGACY_MODELS = {
    "guardrail": ("GROUNDTRUTH_AGENT_MODEL",),
    "analyst": ("GROUNDTRUTH_AGENT_MODEL",),
    "designer": ("GROUNDTRUTH_AGENT_MODEL",),
    "reranker": ("GROUNDTRUTH_RERANKER_MODEL", "GROUNDTRUTH_AGENT_MODEL"),
    "judge": ("GROUNDTRUTH_JUDGE_MODEL",),
    "ragas": ("GROUNDTRUTH_JUDGE_MODEL",),
}
DEFAULT_VARIANT = "0.9b"
K2_ROLE_VARIANTS = dict.fromkeys(LEGACY_MODELS, DEFAULT_VARIANT)


@dataclass(frozen=True)
class Validation:
    digest: str
    fixture_sha256: str
    settings: dict
    threshold: float | None = None


K2_VALIDATED_PROFILES: dict[tuple[str, str], Validation] = {}


@dataclass(frozen=True)
class K2Profile:
    variant: str
    model: str
    transport: str
    base_url: str
    think: bool | str
    options: dict
    timeout_s: float
    role: str = "target"

    def settings(self, status="provisional") -> dict:
        return {
            "variant": self.variant, "transport": self.transport, "think": self.think,
            "reasoning_effort": reasoning_effort(self.think) if self.transport == "openai_chat" else None,
            "num_ctx": self.options["num_ctx"], "max_output_tokens": self.options["num_predict"],
            "timeout_s": self.timeout_s, "status": status, "threshold": None,
        }


def is_k2(model: str | None) -> bool:
    return bool(model and model.casefold().split(":")[0] == "ifm/k2-horizon")


def ollama_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")


def helper_think() -> bool | str:
    value = os.getenv("GROUNDTRUTH_AGENT_THINK", "false").strip().lower()
    return {"true": True, "false": False}.get(value, value)


def reasoning_effort(think):
    return {True: None, False: "none"}.get(think, think)


def role_model(role, explicit=None):
    if explicit:
        return explicit
    if role != "target":
        configured = os.getenv(f"GROUNDTRUTH_K2_{role.upper()}_MODEL")
        if configured:
            return configured
        if role == "ragas":
            return role_model("judge")
        for key in LEGACY_MODELS[role]:
            if value := os.getenv(key):
                return value
    return K2_VARIANTS[K2_ROLE_VARIANTS.get(role, DEFAULT_VARIANT)].model


def resolve_profile(role, *, model=None, base_url=None, options=None, think=None,
                    transport=None) -> K2Profile:
    model = role_model(role, model)
    variant = next((key for key, entry in K2_VARIANTS.items()
                    if entry.model.casefold() == model.casefold()), None)
    if variant is None:
        raise ValueError(f"Variante K2 hors registre : {model}")
    model = K2_VARIANTS[variant].model
    context, cap, default_timeout = K2_BUDGETS[role]
    transport = transport or ("openai_chat" if role == "ragas" else "ollama_chat")
    supplied = dict(options or {})
    if transport == "openai_chat":
        completion_cap = supplied.pop("max_completion_tokens", None)
        completion_cap = supplied.pop("max_tokens", completion_cap)
        if completion_cap is not None:
            supplied["num_predict"] = completion_cap
    effective = {"num_ctx": context, "num_predict": cap, **supplied}
    if role in DETERMINISTIC_ROLES:
        # Juge et garde-fou sans hasard : mesuré meilleur ou égal et reproductible (PR 37-38).
        effective = {"temperature": 0, "seed": 7, **effective}
    if type(effective["num_ctx"]) is not int or not 1 <= effective["num_ctx"] <= 32768:
        raise ValueError("num_ctx K2 doit être compris entre 1 et 32768")
    output = effective["num_predict"]
    if type(output) is not int or (role != "target" and not 1 <= output <= cap):
        raise ValueError("Plafond de génération K2 invalide")
    think = (False if role == "target" else helper_think()) if think is None else think
    if think not in (True, False, "low", "medium", "high"):
        raise ValueError("Mode de réflexion K2 invalide")
    if role == "target" and transport == "ollama_chat" and output > 0:
        # Débit effectif mesuré le 04/12 sur CPU, préremplissage compris : 60 à 120 s par appel
        # de 512 jetons (répétition réelle d8ad827b, 22 ReadTimeout à 71 s). On vise ~4 jetons/s.
        default_timeout = 60 + math.ceil(output / 4)
    timeout = float(os.getenv("GROUNDTRUTH_MODEL_TIMEOUT", default_timeout))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Délai K2 invalide")
    url = (base_url or ollama_url()).rstrip("/")
    if transport == "openai_chat":
        url = url.removesuffix("/v1")
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in (
        "localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"
    ) or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
        raise ValueError("K2 requiert une URL Ollama locale")
    return K2Profile(variant, model, transport, url, think, effective, timeout, role)


def target_profile(target):
    options = dict(target.options)
    options.pop("context_top_k", None)
    transport = "openai_chat" if target.provider == "openai" else "ollama_chat"
    base_url = target.base_url
    if transport == "openai_chat":
        base_url = base_url or os.getenv("OPENAI_BASE_URL")
        if options.pop("reasoning_effort", None) is not None and target.think is None:
            effort = target.options["reasoning_effort"]
            return resolve_profile("target", model=target.model, base_url=base_url,
                                   options=options, think=False if effort == "none" else effort,
                                   transport=transport)
    return resolve_profile("target", model=target.model, base_url=base_url,
                           options=options, think=target.think, transport=transport)


def prepare_openai_request(profile, body) -> dict:
    body = {key: value for key, value in body.items()
            if key not in {"reasoning_effort", "max_completion_tokens", "max_tokens", "num_ctx", "num_predict"}}
    body.update(model=profile.model, max_tokens=profile.options["num_predict"])
    effort = reasoning_effort(profile.think)
    if effort is not None:
        body["reasoning_effort"] = effort
    return body


class InvalidModelResponse(ValueError):
    """Ollama a répondu sans message exploitable."""


def validated_settings(role, profile):
    entry = K2_VALIDATED_PROFILES.get((role, profile.variant))
    effective = {**profile.settings(), "options": profile.options}
    if entry is not None and entry.settings == effective:
        return entry
    return None


def chat(profile, messages, *, json_format=False, schema=None) -> str:
    if profile.transport == "openai_chat":
        body = prepare_openai_request(profile, {**profile.options, "messages": messages, "stream": False})
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema", "json_schema": {"name": profile.role, "schema": schema},
            }
        elif json_format:
            body["response_format"] = {"type": "json_object"}
        endpoint = "/v1/chat/completions"
    else:
        body = {"model": profile.model, "messages": messages, "stream": False,
                "think": profile.think, "options": profile.options}
        if schema is not None:
            body["format"] = schema
        elif json_format:
            body["format"] = "json"
        endpoint = "/api/chat"
    try:
        data = telemetry.traced_call(profile.model, lambda: httpx.post(
            f"{profile.base_url}{endpoint}", json=body, timeout=profile.timeout_s,
        ), role=profile.role)
        message = data["choices"][0]["message"] if profile.transport == "openai_chat" else data["message"]
        content = message["content"]
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise InvalidModelResponse("Réponse Ollama invalide") from exc
    if not isinstance(content, str):
        raise InvalidModelResponse("Contenu Ollama invalide")
    return content


def _models(url, path):
    try:
        response = httpx.get(f"{url}/api/{path}", timeout=1)
        response.raise_for_status()
        models = response.json()["models"]
        if not isinstance(models, list):
            return None
        return {(item.get("name") or item["model"]).casefold(): item for item in models}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return None


def installed_models(base_url=None):
    return _models(base_url or ollama_url(), "tags")


def installed_validation(role: str, profile: K2Profile) -> Validation | None:
    validation = validated_settings(role, profile)
    if validation is None:
        return None
    _, models, _ = _cached_inventory()
    if (models or {}).get(profile.model.casefold(), {}).get("digest") == validation.digest:
        return validation
    return None


def judge_threshold(model: str | None) -> float | None:
    if not K2_VALIDATED_PROFILES or not is_k2(model):
        return None
    validation = installed_validation("judge", resolve_profile("judge", model=model))
    return validation.threshold if validation else None


@lru_cache(maxsize=8)
def _inventory(url, time_bucket):
    with ThreadPoolExecutor(max_workers=2) as pool:
        tags, ps = pool.map(lambda path: _models(url, path), ("tags", "ps"))
    return datetime.now(timezone.utc), tags, ps


def _cached_inventory():
    return _inventory(ollama_url(), int(monotonic() // 15))


def inventory() -> dict:
    observed_at, tags, ps = _cached_inventory()
    variants = []
    for key, entry in K2_VARIANTS.items():
        name = entry.model.casefold()
        installed = (tags or {}).get(name, {})
        loaded = (ps or {}).get(name, {})
        context = loaded.get("context_length")
        variants.append({
            "id": key, "model": entry.model, "installed": name in tags if tags is not None else None,
            "loaded": name in ps if ps is not None else None, "digest": installed.get("digest"),
            "loaded_num_ctx": context if type(context) is int else None,
            "reference_write_tps": entry.reference_write_tps,
            "throughput": telemetry.k2_throughput(entry.model),
        })
    roles = {}
    judge_configured = os.getenv("GROUNDTRUTH_K2_JUDGE_MODEL")
    for role in LEGACY_MODELS:
        disabled = ((role in {"guardrail", "analyst", "designer"} and os.getenv("GROUNDTRUTH_AGENTS") == "off")
                    or (role == "reranker" and os.getenv("GROUNDTRUTH_RERANKER") == "none"))
        disabled |= role == "judge" and not judge_configured
        disabled |= role == "ragas" and not (
            judge_configured or os.getenv("GROUNDTRUTH_JUDGE_MODEL") or os.getenv("GROUNDTRUTH_K2_RAGAS_MODEL")
        )
        model = role_model(role)
        if not is_k2(model):
            disabled = True
            model = K2_VARIANTS[DEFAULT_VARIANT].model
        profile = resolve_profile(role, model=model)
        validation = validated_settings(role, profile)
        installed_digest = (tags or {}).get(profile.model.casefold(), {}).get("digest")
        measured = validation is not None and validation.digest == installed_digest
        status = "disabled" if disabled else ("validated" if measured else "provisional")
        roles[role] = profile.settings(status)
        if role == "judge" and not disabled:
            roles[role]["threshold"] = validation.threshold if measured and validation.threshold is not None else 3.5
    return {
        "schema_version": 1, "observed_at": observed_at.isoformat(),
        "ollama": {"tags": "ok" if tags is not None else "unavailable",
                   "ps": "ok" if ps is not None else "unavailable"},
        "variants": variants, "roles": roles,
    }
