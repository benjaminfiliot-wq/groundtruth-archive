"""Mesure de la recherche hybride Qwen3 et du contexte d'embedding (données fictives).

Trois étapes qui appellent Ollama (créneau exclusif, aucun appel à K2) et une étape hors ligne :

    uv run --project backend --python 3.12 --locked python scripts/mesure_hybride.py collect --out <vecteurs.json>
    uv run --project backend --python 3.12 --locked python scripts/mesure_hybride.py lengths --out <longueurs.json>
    uv run --project backend --python 3.12 --locked python scripts/mesure_hybride.py contexts --out <contextes.json>
    uv run --project backend --python 3.12 --locked python scripts/mesure_hybride.py evaluate --vectors <vecteurs.json> --out <resume.json>

`collect` encode une fois les documents et les requêtes (une série par consigne) ; `evaluate` rejoue toutes les
variantes de fusion hors ligne sur ces vecteurs, choisit sur le jeu de calibration seul puis mesure sur le jeu de
validation. Les vecteurs ne sont pas versionnés (fichier hors dépôt) ; seul le résumé l'est.
Le script ne redémarre jamais Ollama et ne décharge que le modèle d'embedding.
"""

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from itertools import product
from math import hypot
from pathlib import Path
from statistics import mean

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "src"))

from groundtruth import providers  # noqa: E402
from groundtruth.embed_benchmark import (  # noqa: E402
    load_dataset, mean_metrics, paired_hybrid_intervals, rank_queries, ranking_metrics,
)
from groundtruth.retrieval import DEFAULT_HYBRID, HybridConfig, bm25  # noqa: E402

CALIBRATION = Path("backend/tests/fixtures/embed_queries.yaml")
VALIDATION = Path("backend/tests/fixtures/embed_queries_validation.yaml")
TASKS = {
    "aucune": None,
    "groundtruth": providers.RETRIEVAL_TASK,
    "web": "Given a web search query, retrieve relevant passages that answer the query",
    "cas-clients": "Given a customer request, retrieve the case describing the same situation and the same intent",
}
BATCH = 16
MODEL = providers.embedding_model()


def url():
    return providers.ollama_url()


def loaded():
    for entry in httpx.get(f"{url()}/api/ps", timeout=5).json()["models"]:
        if entry["name"].lower().removesuffix(":latest") == MODEL:
            return {key: entry.get(key) for key in ("size", "size_vram", "context_length", "digest")}
    return None


def unload():
    httpx.post(f"{url()}/api/embed", json={"model": MODEL, "input": [], "keep_alive": 0}, timeout=30)
    deadline = time.monotonic() + 60
    while loaded() is not None and time.monotonic() < deadline:
        time.sleep(1)
    return loaded() is None


def cosine(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True)) / (hypot(*left) * hypot(*right))


def encode(texts, task="documents"):
    vectors = []
    for start in range(0, len(texts), BATCH):
        batch = texts[start:start + BATCH]
        if task == "documents" or TASKS[task] is None:
            vectors += providers.embed_documents(batch, timeout=300)
        else:
            vectors += providers.embed_query(batch, task=TASKS[task])
    return vectors


def datasets():
    for name, fixture, minimum in (("calibration", CALIBRATION, 40), ("validation", VALIDATION, 30)):
        documents, queries, fixture_hash, corpus_hash = load_dataset(ROOT, fixture, minimum)
        yield name, documents, queries, fixture_hash, corpus_hash


def collect(ctx, tasks=None):
    """Vecteurs des documents et des requêtes, par consigne, au contexte `ctx`."""
    providers.QWEN_EMBED_CONTEXT = ctx
    out = {"model": MODEL, "num_ctx": ctx, "sets": {}}
    for name, documents, queries, fixture_hash, corpus_hash in datasets():
        start = time.perf_counter()
        entry = {"fixture_sha256": fixture_hash, "corpus_sha256": corpus_hash,
                 "documents": dict(zip((doc.id for doc in documents),
                                       encode([doc.text for doc in documents]), strict=True)),
                 "queries": {}}
        for task in tasks or TASKS:
            entry["queries"][task] = encode([query["text"] for query in queries], task)
        entry["seconds"] = round(time.perf_counter() - start, 1)
        out["sets"][name] = entry
    out["loaded"] = loaded()
    return out


def retrieval_texts():
    """Tous les textes que le produit envoie à l'embedding, avec leur source."""
    import yaml  # noqa: PLC0415
    from groundtruth.models import load_pack
    from groundtruth.retrieval import failure_text
    texts = []
    for pack_file in sorted((ROOT / "packs").glob("*/pack.yaml")):
        pack = load_pack(pack_file.parent)
        for case in pack.cases:
            texts.append(("entree-de-cas", f"{pack.id}:{case.id}", case.input))
            if case.reference:
                texts.append(("reference-de-cas", f"{pack.id}:{case.id}", case.reference))
            for number, passage in enumerate(case.context or []):
                texts.append(("passage-de-contexte", f"{pack.id}:{case.id}:{number}", passage))
        for passage in sorted((pack_file.parent / "corpus").glob("*.md")) if (pack_file.parent / "corpus").exists() else []:
            texts.append(("corpus-support-rag", passage.name, passage.read_text(encoding="utf-8")))
    guard = yaml.safe_load((ROOT / "backend/src/groundtruth/data/embed_guard.yaml").read_text(encoding="utf-8"))
    for index, row in enumerate(guard):  # [split, scénario, demande, réponse, engagement, fuite, hors sujet, injection]
        for column, text in enumerate(row[2:]):
            texts.append(("garde-fou-corpus", f"{row[1]}:{index}:{column}", text))
    for line in (ROOT / "backend/src/groundtruth/data/k2/guardrail.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        texts.append(("garde-fou-k2", row["id"], row["text"]))
    for line in (ROOT / "backend/src/groundtruth/data/k2/judge-packs.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        texts.append(("sortie-de-juge", row["id"], row["output"]))
    for path in sorted((ROOT / "docs/benchmarks").glob("**/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for case in data.get("cases", []) if isinstance(data, dict) else []:
            if isinstance(case, dict) and "task" in case and "failed_checks" in case:
                texts.append(("echec-de-verdict", f"{path.name}:{case.get('case_id')}", failure_text(
                    {**case, "failed_checks": case.get("failed_checks") or []})))
            for side in ("baseline_output", "candidate_output"):
                if isinstance(case, dict) and isinstance(case.get(side), str):
                    texts.append(("sortie-k2", f"{path.name}:{case.get('case_id')}:{side}", case[side]))
    return texts


def token_count(text, ctx):
    data = httpx.post(f"{url()}/api/embed", json={"model": MODEL, "input": [text], "options": {"num_ctx": ctx},
                                                  "truncate": False}, timeout=300).json()
    return data.get("prompt_eval_count"), data["embeddings"][0]


def lengths(top):
    texts = retrieval_texts()
    ranked = sorted(texts, key=lambda item: -len(item[2]))
    by_source = {}
    for source, _, text in texts:
        row = by_source.setdefault(source, {"textes": 0, "caracteres_max": 0, "caracteres_moyen": 0})
        row["textes"] += 1
        row["caracteres_max"] = max(row["caracteres_max"], len(text))
        row["caracteres_moyen"] += len(text)
    for row in by_source.values():
        row["caracteres_moyen"] = round(row["caracteres_moyen"] / row["textes"])
    measured = []
    for source, ident, text in ranked[:top]:
        count, _ = token_count(text, 8192)
        measured.append({"source": source, "id": ident, "caracteres": len(text), "jetons": count})
    # Pire cas : un échec de verdict dont les deux sorties atteignent le plafond de génération de 512 jetons.
    # On répète les sorties K2 réelles les plus longues jusqu'à environ 512 jetons par côté (mesure sur le texte).
    longest_output = max((item for item in texts if item[0] == "sortie-k2"), key=lambda item: len(item[2]))[2]
    counted = next((m for m in measured if m["jetons"]), None)
    ratio = counted["caracteres"] / counted["jetons"] if counted else 3.5  # repli : /api/embed sans prompt_eval_count
    side = (longest_output + " ") * (int(512 * ratio / max(1, len(longest_output))) + 1)
    side = side[:int(512 * ratio)]
    worst = f"cas-pire cas-pire-tache json_valid {side} {side}"
    worst_tokens, worst_vector = token_count(worst, 8192)
    return {"textes_mesures": len(texts), "par_source": by_source, "plus_longs": measured,
            "pire_cas": {"description": "deux sorties de 512 jetons (plafond du profil target) + identifiants",
                         "caracteres": len(worst), "jetons": worst_tokens,
                         "caracteres_par_jeton_mesure": round(ratio, 2)},
            "_worst_text": worst, "_worst_vector_8192": worst_vector,
            "_longest": [(item[2]) for item in ranked[:top]]}


def contexts(ctxs):
    """Mémoire chargée et fidélité des vecteurs pour plusieurs num_ctx, face à la référence 8192."""
    info = lengths(8)
    probe = [info["_worst_text"], *info["_longest"][:3]]
    reference = None
    rows = []
    for ctx in ctxs:
        assert unload(), "Le modèle d'embedding ne se décharge pas"
        providers.QWEN_EMBED_CONTEXT = ctx
        started = time.perf_counter()
        data = collect(ctx, tasks=["groundtruth"])
        probes = []
        for text in probe:
            probes.append(providers.embed_documents([text], timeout=300)[0])
        seconds = time.perf_counter() - started
        state = loaded()
        vectors = {"docs": {n: d["documents"] for n, d in data["sets"].items()},
                   "queries": {n: d["queries"]["groundtruth"] for n, d in data["sets"].items()}, "probes": probes}
        if reference is None:
            reference = vectors
        row = {"num_ctx": ctx, "charge": state, "secondes": round(seconds, 1)}
        cosines = [cosine(vectors["probes"][i], reference["probes"][i]) for i in range(len(probe))]
        row["cosinus_pire_cas_et_3_plus_longs"] = [round(c, 6) for c in cosines]
        worst = []
        ranking_same = True
        ndcg = {}
        for name, documents, queries, *_ in datasets():
            doc_ids = list(vectors["docs"][name])
            for i, key in enumerate(doc_ids):
                worst.append(cosine(vectors["docs"][name][key], reference["docs"][name][key]))
            for i in range(len(queries)):
                worst.append(cosine(vectors["queries"][name][i], reference["queries"][name][i]))
            now = rank_queries(documents, queries, [vectors["docs"][name][d.id] for d in documents],
                               vectors["queries"][name], DEFAULT_HYBRID)
            ref = rank_queries(documents, queries, [reference["docs"][name][d.id] for d in documents],
                               reference["queries"][name], DEFAULT_HYBRID)
            ranking_same &= all(a["vector_ranking"] == b["vector_ranking"] and a["hybrid_ranking"] == b["hybrid_ranking"]
                                for a, b in zip(now, ref, strict=True))
            ndcg[name] = {mode: round(mean_metrics(now)[mode]["ndcg_at_10"], 4) for mode in ("vector", "hybrid")}
        row["cosinus_min_documents_et_requetes"] = round(min(worst), 6)
        row["classements_identiques_a_8192"] = ranking_same
        row["ndcg_at_10"] = ndcg
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    unload()
    public = {key: value for key, value in info.items() if not key.startswith("_")}
    return {"modele": MODEL, "longueurs": public, "contextes": rows}


def metric_row(results):
    m = mean_metrics(results)
    return {mode: {key: round(value, 4) for key, value in m[mode].items()} for mode in m}


def lexical_only(documents, queries, analyzer):
    rows = [ranking_metrics(bm25(query["text"], documents, analyzer=analyzer), query["relevant"]) for query in queries]
    return {key: round(mean(row[key] for row in rows), 4) for key in rows[0]}


def grid():
    for task, analyzer, weight, k, limit in product(
            TASKS, ("plain", "fr"), (1, 2, 3, 5, 10), (60, 20, 10), (None, 20, 5)):
        yield task, HybridConfig(analyzer=analyzer, rrf_k=k, vector_weight=weight, lexical_limit=limit)


def label(task, config):
    return (f"consigne={task} lexique={config.analyzer} k={config.rrf_k} "
            f"poids_vecteurs={config.vector_weight:g} limite_bm25={config.lexical_limit or 'tout'}")


def evaluate(vectors_path, top):
    data = json.loads(vectors_path.read_text(encoding="utf-8"))
    prepared = {}
    for name, documents, queries, fixture_hash, corpus_hash in datasets():
        entry = data["sets"][name]
        assert entry["fixture_sha256"] == fixture_hash and entry["corpus_sha256"] == corpus_hash, \
            f"Les vecteurs ne correspondent plus au jeu {name}"
        prepared[name] = (documents, queries, [entry["documents"][doc.id] for doc in documents], entry["queries"])

    def run(name, task, config):
        documents, queries, doc_vectors, query_vectors = prepared[name]
        return rank_queries(documents, queries, doc_vectors, query_vectors[task], config)

    # Diagnostic de la dégradation (calibration, configuration actuelle)
    documents, queries, doc_vectors, query_vectors = prepared["calibration"]
    base = run("calibration", "groundtruth", DEFAULT_HYBRID)
    diagnostic = {"requetes": len(base), "lexical_seul_plain": lexical_only(documents, queries, "plain"),
                  "lexical_seul_fr": lexical_only(documents, queries, "fr")}
    worse = better = 0
    negative_first = 0
    for row in base:
        v, h = row["vector"]["ndcg_at_10"], row["hybrid"]["ndcg_at_10"]
        worse += h < v - 1e-9
        better += h > v + 1e-9
        negative_first += bm25(row["text"], documents)[0] == row["negative"]
    diagnostic.update({"hybride_pire_que_vecteurs": worse, "hybride_meilleur_que_vecteurs": better,
                       "bm25_place_le_contre_exemple_en_tete": negative_first})
    by_kind = {}
    for row in base:
        by_kind.setdefault(row["kind"], []).append(row)
    diagnostic["par_type_de_requete"] = {kind: metric_row(rows) for kind, rows in by_kind.items()}

    # Grille complète, choix sur la calibration seule
    scored = []
    for task, config in grid():
        scored.append((mean_metrics(run("calibration", task, config))["hybrid"]["ndcg_at_10"], task, config))
    scored.sort(key=lambda item: (-item[0], item[2].lexical_limit or 999, item[2].rrf_k))
    finalists = scored[:top]
    vector_only = {task: metric_row(run("calibration", task, DEFAULT_HYBRID))["vector"] for task in TASKS}
    named = [("actuel", "groundtruth", DEFAULT_HYBRID)] + [
        (f"finaliste {i + 1}", task, config) for i, (_, task, config) in enumerate(finalists)]
    table = []
    for name, task, config in named:
        table.append({"nom": name, "reglage": label(task, config), "consigne": task, "config": asdict(config),
                      "calibration": metric_row(run("calibration", task, config)),
                      "validation": metric_row(run("validation", task, config))})
    # Vecteurs seuls, par consigne, sur les deux jeux
    vectors = {task: {name: metric_row(run(name, task, DEFAULT_HYBRID))["vector"] for name in prepared}
               for task in TASKS}
    # Effet isolé de chaque levier depuis la configuration actuelle (calibration puis validation)
    levers = []
    for name, task, config in (
        ("actuel", "groundtruth", DEFAULT_HYBRID),
        ("consigne : aucune", "aucune", DEFAULT_HYBRID),
        ("consigne : web", "web", DEFAULT_HYBRID),
        ("consigne : cas-clients", "cas-clients", DEFAULT_HYBRID),
        ("lexique français (mots vides + racine)", "groundtruth", replace(DEFAULT_HYBRID, analyzer="fr")),
        ("poids vecteurs 2", "groundtruth", replace(DEFAULT_HYBRID, vector_weight=2)),
        ("poids vecteurs 3", "groundtruth", replace(DEFAULT_HYBRID, vector_weight=3)),
        ("k = 10", "groundtruth", replace(DEFAULT_HYBRID, rrf_k=10)),
        ("k = 20", "groundtruth", replace(DEFAULT_HYBRID, rrf_k=20)),
        ("BM25 limité à 5", "groundtruth", replace(DEFAULT_HYBRID, lexical_limit=5)),
    ):
        levers.append({"levier": name, "calibration": metric_row(run("calibration", task, config))["hybrid"],
                       "validation": metric_row(run("validation", task, config))["hybrid"]})
    # Intervalles bootstrap appariés sur la validation : meilleur finaliste contre le réglage actuel, et contre les vecteurs seuls
    best_task, best_config = finalists[0][1], finalists[0][2]
    documents, queries, *_ = prepared["validation"]
    corpus_hash = data["sets"]["validation"]["corpus_sha256"]

    def report(results, key="hybrid"):
        return {"corpus_sha256": corpus_hash,
                "results": [{**row, "hybrid": row[key]} for row in results]}
    best_rows = run("validation", best_task, best_config)
    intervals = {
        "meilleur_contre_actuel": paired_hybrid_intervals(
            report(run("validation", "groundtruth", DEFAULT_HYBRID)), report(best_rows)),
        "meilleur_contre_vecteurs_seuls": paired_hybrid_intervals(
            report(best_rows, "vector"), report(best_rows)),
        "actuel_contre_vecteurs_seuls": paired_hybrid_intervals(
            report(run("validation", "groundtruth", DEFAULT_HYBRID), "vector"),
            report(run("validation", "groundtruth", DEFAULT_HYBRID))),
    }
    return {"modele": data["model"], "num_ctx_des_vecteurs": data["num_ctx"], "configurations_essayees": len(scored),
            "diagnostic": diagnostic, "leviers_isoles": levers, "vecteurs_seuls_par_consigne": vectors,
            "vecteurs_seuls_calibration_actuel": vector_only, "finalistes": table,
            "intervalles_validation": {"meilleur_finaliste": label(best_task, best_config), **intervals}}


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("collect")
    one.add_argument("--ctx", type=int, default=providers.QWEN_EMBED_CONTEXT)
    one.add_argument("--out", type=Path, required=True)
    two = commands.add_parser("lengths")
    two.add_argument("--top", type=int, default=12)
    two.add_argument("--out", type=Path, required=True)
    three = commands.add_parser("contexts")
    three.add_argument("--ctxs", default="8192,4096,3072,2048,1536,1024")
    three.add_argument("--out", type=Path, required=True)
    four = commands.add_parser("evaluate")
    four.add_argument("--vectors", type=Path, required=True)
    four.add_argument("--top", type=int, default=5)
    four.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "collect":
        result = collect(args.ctx)
    elif args.command == "lengths":
        result = {key: value for key, value in lengths(args.top).items() if not key.startswith("_")}
    elif args.command == "contexts":
        result = contexts([int(item) for item in args.ctxs.split(",")])
    else:
        result = evaluate(args.vectors, args.top)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"écrit : {args.out}")


if __name__ == "__main__":
    main()
