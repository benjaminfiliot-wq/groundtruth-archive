"""Mesure du classement des cas fictifs avant reclassement K2."""

import json
from collections import defaultdict
from dataclasses import asdict, replace
from functools import partial
from hashlib import sha256
from math import ceil, log2
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter

import httpx
import yaml

from . import providers
from .retrieval import DEFAULT_HYBRID, case_documents, hybrid_ranking
from .vectors import DIMENSIONS, MemoryStore, valid_embeddings

FIXTURE = Path("backend/tests/fixtures/embed_queries.yaml")


def load_dataset(root, fixture=FIXTURE, minimum=40):
    source = (root / fixture).read_bytes()
    data = yaml.safe_load(source)
    corpus = data["corpus"]
    ids = {f"{pack}:{case}" for pack, cases in corpus.items() for case in cases}
    documents = [doc for doc in case_documents(root, corpus) if doc.id in ids]
    if {doc.id for doc in documents} != ids:
        raise ValueError("Le corpus du banc contient des cas absents des packs")
    queries = []
    for group in data["groups"]:
        relevant = [f"{group['pack']}:{case}" for case in group["relevant"]]
        negative = f"{group['pack']}:{group['negative']}"
        if not relevant or not set([*relevant, negative]) <= ids or negative in relevant:
            raise ValueError(f"Annotation du banc invalide pour {relevant}")
        for kind in ("similar", "paraphrase", "trap"):
            queries.append({"text": group[kind], "kind": kind, "relevant": relevant,
                            "negative": negative, "reason": group["reason"]})
    if len(queries) < minimum or len({query["text"] for query in queries}) != len(queries):
        raise ValueError(f"Le banc exige au moins {minimum} requêtes distinctes")
    corpus_bytes = json.dumps([(doc.id, doc.text) for doc in documents], ensure_ascii=False).encode()
    return documents, queries, sha256(source).hexdigest(), sha256(corpus_bytes).hexdigest()


def ranking_metrics(ranking, relevant):
    relevant = set(relevant)
    ranks = [rank for rank, key in enumerate(ranking[:10], 1) if key in relevant]
    return {
        "recall_at_5": sum(rank <= 5 for rank in ranks) / len(relevant),
        "mrr_at_10": 1 / ranks[0] if ranks else 0.0,
        "ndcg_at_10": sum(1 / log2(rank + 1) for rank in ranks) / sum(
            1 / log2(rank + 1) for rank in range(1, min(len(relevant), 10) + 1)
        ),
    }


def latency_summary(samples):
    return {"samples_ms": samples, "p50_ms": median(samples),
            "p95_ms": sorted(samples)[ceil(len(samples) * 0.95) - 1]}


def paired_hybrid_intervals(reference, candidate, *, samples=20000, seed=7):
    """Bootstrap des écarts en conservant ensemble les reformulations d'un cas."""
    if reference["corpus_sha256"] != candidate["corpus_sha256"]:
        raise ValueError("Rapports incompatibles : corpus différent")
    baseline = {row["text"]: row for row in reference["results"]}
    if baseline.keys() != {row["text"] for row in candidate["results"]}:
        raise ValueError("Rapports incompatibles : requêtes différentes")

    metrics = ("ndcg_at_10", "mrr_at_10")
    groups = defaultdict(list)
    for row in candidate["results"]:
        previous = baseline[row["text"]]
        if any(row.get(key) != previous.get(key) for key in ("relevant", "negative", "kind", "reason")):
            raise ValueError("Rapports incompatibles : annotations différentes")
        group = (tuple(row["relevant"]), row["negative"])
        groups[group].append(tuple(row["hybrid"][key] - previous["hybrid"][key]
                                   for key in metrics))
    blocks = list(groups.values())
    rng = Random(seed)
    distributions = {key: [] for key in metrics}
    for _ in range(samples):
        draw = [pair for block in rng.choices(blocks, k=len(blocks)) for pair in block]
        for key, differences in zip(metrics, zip(*draw), strict=True):
            distributions[key].append(mean(differences))
    return {
        key: {
            "delta": mean(pair[i] for block in blocks for pair in block),
            "ci95": [sorted(distributions[key])[ceil(samples * p) - 1] for p in (0.025, 0.975)],
        }
        for i, key in enumerate(metrics)
    }


def rank_queries(documents, queries, doc_vectors, query_vectors, config=None):
    """Classement vectoriel et hybride de chaque requête, à partir de vecteurs déjà calculés."""
    config = config or DEFAULT_HYBRID
    index = MemoryStore()
    for doc, vector in zip(documents, doc_vectors, strict=True):
        index.upsert("benchmark", "cases", doc.id, vector)
    results = []
    for query, vector in zip(queries, query_vectors, strict=True):
        vector_rank = index.search("benchmark", "cases", vector, threshold=-1.0, limit=len(documents))
        hybrid_rank, _ = hybrid_ranking(query["text"], documents, vector_rank, config)
        results.append({**query, "vector_ranking": vector_rank[:10], "hybrid_ranking": hybrid_rank[:10],
                        "vector": ranking_metrics(vector_rank, query["relevant"]),
                        "hybrid": ranking_metrics(hybrid_rank, query["relevant"])})
    return results


def mean_metrics(results):
    return {mode: {key: mean(row[mode][key] for row in results) for key in results[0][mode]}
            for mode in ("vector", "hybrid")}


def benchmark_embeddings(model, *, root=None, batch_size=8, repeats=3, query_task=None, vector_weight=None,
                         config=None, fixture=None):
    root = root or Path.cwd()
    if root.name == "backend" and not (root / "packs").exists():
        root = root.parent
    documents, queries, fixture_hash, corpus_hash = load_dataset(
        root, fixture or FIXTURE, 40 if fixture is None else 24)
    model = model.strip().lower().removesuffix(":latest")
    if not model:
        raise ValueError("Indiquer un modèle d'embedding Ollama")

    def measured_batches(texts, embedder):
        samples = []
        for _ in range(repeats):
            vectors = []
            for start in range(0, len(texts), batch_size):
                batch = texts[start:start + batch_size]
                before = perf_counter()
                result = embedder(batch, model=model)
                samples.append((perf_counter() - before) * 1000)
                if not valid_embeddings(result, len(batch)):
                    raise ValueError(f"Le banc exige des embeddings valides de {DIMENSIONS} dimensions")
                vectors.extend(result)
        return vectors, latency_summary(samples)

    providers.embed_documents([documents[0].text], model=model, timeout=providers.model_timeout())
    doc_vectors, doc_latency = measured_batches([doc.text for doc in documents], providers.embed_documents)
    query_task = query_task or providers.RETRIEVAL_TASK
    query_vectors, query_latency = measured_batches(
        [query["text"] for query in queries], partial(providers.embed_query, task=query_task))
    response = httpx.get(f"{providers.ollama_url()}/api/ps", timeout=5)
    response.raise_for_status()
    loaded = next((entry for entry in response.json()["models"]
                   if entry["name"].lower().removesuffix(":latest") == model), {})
    size, vram = loaded.get("size"), loaded.get("size_vram")

    config = config or DEFAULT_HYBRID
    if vector_weight is not None:
        config = replace(config, vector_weight=vector_weight)
    results = rank_queries(documents, queries, doc_vectors, query_vectors, config)
    return {
        "model": model, "digest": loaded.get("digest"), "fixture_sha256": fixture_hash,
        "corpus_sha256": corpus_hash, "documents": len(documents), "queries": len(queries),
        "batch_size": batch_size, "repeats": repeats,
        "query_task": query_task, "rrf_weights": {"bm25": config.lexical_weight, "vector": config.vector_weight},
        "hybrid_config": asdict(config),
        "loaded_num_ctx": loaded.get("context_length"),
        "latency": {"documents": doc_latency, "queries": query_latency},
        "memory": {"loaded_bytes": size, "vram_bytes": vram,
                   "host_bytes_estimate": size - vram if size is not None and vram is not None else None},
        "metrics": mean_metrics(results),
        "results": results,
    }
