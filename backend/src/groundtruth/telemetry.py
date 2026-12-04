"""Suivi des appels de modèle : traces OpenTelemetry et métriques Prometheus (docs/ARCHITECTURE.md § 12).

- Chaque appel de modèle crée un span (`gen_ai.request.model`, tokens lus et écrits, durées Ollama,
  tokens/s tirés de la réponse). Les spans ne sont exportés en OTLP que si
  `OTEL_EXPORTER_OTLP_ENDPOINT` est défini ; sinon rien ne quitte le processus.
- Les métriques sont servies par `GET /metrics`. Elles vivent dans un registre privé pour que la
  sortie reste exactement celle du contrat.
"""

import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from time import perf_counter

from fastapi import Response
from httpx import DecodingError
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import SpanKind, Tracer
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    disable_created_metrics,
    generate_latest,
)

PHASE_READ = "lecture"  # évaluation du prompt (prompt_eval_*)
PHASE_WRITE = "ecriture"  # génération (eval_*)
DECISIONS = ("PASS", "WARN", "BLOCK")

disable_created_metrics()  # sinon chaque métrique ajoute une série *_created absente du contrat
REGISTRY = CollectorRegistry()
TOKENS_PER_SECOND = Histogram(
    "groundtruth_model_tokens_per_second",
    "Débit du modèle en tokens par seconde, par phase (lecture du prompt, écriture de la réponse).",
    ["model", "phase"],
    buckets=(1, 2, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 500, 1000, 2000, 5000),
    registry=REGISTRY,
)
MODEL_CALL_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600)
MODEL_CALL_SECONDS = Histogram(
    "groundtruth_model_call_seconds",
    "Durée d'un appel de modèle, mesurée côté client.",
    ["model"],
    buckets=MODEL_CALL_BUCKETS,
    registry=REGISTRY,
)
K2_CALL_SECONDS = Histogram(
    "groundtruth_k2_call_seconds", "Durée côté client des appels K2, par rôle.",
    ["role", "model"], buckets=MODEL_CALL_BUCKETS, registry=REGISTRY,
)
EMBEDDING_CALLS = Counter(
    "groundtruth_embedding_calls_total", "Tentatives d'appel d'embedding.",
    ["model"], registry=REGISTRY,
)
CAMPAIGN_SECONDS = Histogram(
    "groundtruth_campaign_seconds",
    "Durée d'une campagne baseline + candidate.",
    ["pack", "target"],
    buckets=(1, 5, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200),
    registry=REGISTRY,
)
DECISIONS_TOTAL = Counter(
    "groundtruth_decisions_total", "Verdicts rendus, par décision.", ["decision"], registry=REGISTRY,
)
CACHE_HITS = Counter(
    "groundtruth_cache_hits_total", "Résultats réutilisés depuis le cache de campagne.", registry=REGISTRY,
)
CACHE_MISSES = Counter(
    "groundtruth_cache_misses_total", "Appels de modèle non trouvés dans le cache.", registry=REGISTRY,
)
for _decision in DECISIONS:
    DECISIONS_TOTAL.labels(_decision)

_lock = threading.Lock()
_provider: TracerProvider | None = None


def _otlp_exporter() -> SpanExporter:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    return OTLPSpanExporter()  # lit OTEL_EXPORTER_OTLP_ENDPOINT, _HEADERS, _PROTOCOL


def configure(exporter: SpanExporter | None = None, *, force: bool = False) -> TracerProvider:
    """Crée le fournisseur de traces (une seule fois, sauf `force`).

    Sans `exporter`, un export OTLP est ajouté uniquement si OTEL_EXPORTER_OTLP_ENDPOINT est défini.
    Un `exporter` explicite (tests) est branché de façon synchrone.
    """
    global _provider
    with _lock:
        if _provider is not None and not force:
            return _provider
        attributes = {} if os.getenv("OTEL_SERVICE_NAME") else {"service.name": "groundtruth-api"}
        provider = TracerProvider(resource=Resource.create(attributes))
        if exporter is not None:
            provider.add_span_processor(SimpleSpanProcessor(exporter))
        elif os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
            provider.add_span_processor(BatchSpanProcessor(_otlp_exporter()))
        _provider = provider
        return provider


def tracer() -> Tracer:
    return (_provider or configure()).get_tracer("groundtruth")


def tokens_per_second(tokens, duration_ns) -> float | None:
    """Débit tiré des champs Ollama (`*_count` et `*_duration` en nanosecondes) ; None si inexploitable."""
    if not tokens or not duration_ns or tokens < 0 or duration_ns <= 0:
        return None
    return tokens / (duration_ns / 1e9)


class ModelCall:
    def __init__(self, span, model: str):
        self.span = span
        self.model = model

    def record(self, data: dict) -> None:
        """Lit la réponse d'un modèle (format Ollama, ou `usage` au format OpenAI) dans le span et les métriques."""
        usage = data.get("usage") or {}
        prompt_tokens = data.get("prompt_eval_count", usage.get("prompt_tokens"))
        completion_tokens = data.get("eval_count", usage.get("completion_tokens"))
        prompt_ns = data.get("prompt_eval_duration")
        eval_ns = data.get("eval_duration")
        attributes = {
            "gen_ai.response.model": data.get("model"),
            "gen_ai.usage.input_tokens": prompt_tokens,
            "gen_ai.usage.output_tokens": completion_tokens,
            "gen_ai.usage.prompt_tokens": prompt_tokens,
            "gen_ai.usage.completion_tokens": completion_tokens,
            "groundtruth.prompt_eval_seconds": prompt_ns / 1e9 if prompt_ns is not None else None,
            "groundtruth.eval_seconds": eval_ns / 1e9 if eval_ns is not None else None,
            "groundtruth.load_seconds": (
                data["load_duration"] / 1e9 if data.get("load_duration") is not None else None
            ),
        }
        for phase, tokens, duration_ns, attribute in (
            (PHASE_READ, prompt_tokens, prompt_ns, "groundtruth.prompt_tokens_per_second"),
            (PHASE_WRITE, completion_tokens, eval_ns, "groundtruth.tokens_per_second"),
        ):
            rate = tokens_per_second(tokens, duration_ns)
            if rate is not None:
                attributes[attribute] = rate
                TOKENS_PER_SECOND.labels(self.model, phase).observe(rate)
        self.span.set_attributes({key: value for key, value in attributes.items() if value is not None})


@contextmanager
def model_call(
    model: str, operation: str = "chat", system: str = "ollama", *, role: str | None = None,
) -> Iterator[ModelCall]:
    """Span + durée d'un appel de modèle ; une exception est enregistrée dans le span puis relancée."""
    attributes = {
        "gen_ai.system": system,
        "gen_ai.operation.name": operation,
        "gen_ai.request.model": model,
    }
    start = perf_counter()
    try:
        with tracer().start_as_current_span(
            f"{operation} {model}", kind=SpanKind.CLIENT, attributes=attributes,
        ) as span:
            yield ModelCall(span, model)
    finally:
        elapsed = perf_counter() - start
        MODEL_CALL_SECONDS.labels(model).observe(elapsed)
        if operation == "embeddings":
            EMBEDDING_CALLS.labels(model).inc()
        elif role is not None:
            K2_CALL_SECONDS.labels(role, model).observe(elapsed)


def traced_call(
    model: str, send: Callable, *, operation: str = "chat", system: str = "ollama",
    role: str | None = None,
) -> dict:
    """Exécute `send()` (renvoie une `httpx.Response`), lit le JSON de la réponse et le trace."""
    with model_call(model, operation, system, role=role) as call:
        response = send()
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise DecodingError("Le JSON du modèle doit être un objet")
        call.record(data)
    return data


def observe_campaign(pack: str, target: str, run: Callable[..., dict], *args, **kwargs) -> dict:
    """Exécute une campagne `run(*args, **kwargs)` et enregistre sa durée, sa décision et le cache."""
    start = perf_counter()
    verdict = run(*args, **kwargs)
    CAMPAIGN_SECONDS.labels(pack, target).observe(perf_counter() - start)
    record_verdict(verdict)
    return verdict


def record_verdict(verdict: dict) -> None:
    if verdict.get("decision") in DECISIONS:
        DECISIONS_TOTAL.labels(verdict["decision"]).inc()
    cache = verdict.get("cache") or {}
    CACHE_HITS.inc(cache.get("hits", 0))
    CACHE_MISSES.inc(cache.get("misses", 0))


def metrics_response(queue: dict[str, int], oldest_wait: float, last_error: float) -> Response:
    # Un registre par requête isole la base utilisée par chaque instance de l'API.
    snapshot = CollectorRegistry()
    depth = Gauge("groundtruth_queue_runs", "Campagnes dans la file.", ["status"], registry=snapshot)
    for status, value in queue.items():
        depth.labels(status).set(value)
    Gauge(
        "groundtruth_queue_oldest_wait_seconds", "Âge de la plus ancienne campagne en attente.",
        registry=snapshot,
    ).set(oldest_wait)
    Gauge(
        "groundtruth_last_run_error_timestamp_seconds", "Date Unix du dernier échec de campagne.",
        registry=snapshot,
    ).set(last_error)
    return Response(generate_latest(REGISTRY) + generate_latest(snapshot), media_type=CONTENT_TYPE_LATEST)


def k2_throughput(model: str) -> dict:
    phases = {PHASE_READ: "read", PHASE_WRITE: "write"}
    counts = dict.fromkeys(phases, 0)
    sums = dict.fromkeys(phases, 0.0)
    for metric in TOKENS_PER_SECOND.collect():
        for sample in metric.samples:
            if sample.labels["model"].casefold() != model.casefold():
                continue
            phase = sample.labels["phase"]
            if phase not in phases:
                continue
            if sample.name.endswith("_count"):
                counts[phase] += int(sample.value)
            elif sample.name.endswith("_sum"):
                sums[phase] += sample.value
    return {
        label: {"samples": counts[phase],
                "mean_tps": sums[phase] / counts[phase] if counts[phase] else None}
        for phase, label in phases.items()
    }
