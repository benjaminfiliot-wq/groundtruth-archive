"""Recherche hybride : analyse lexicale française, fusion RRF pondérée, jeux de calibration et de validation."""

from pathlib import Path

import pytest

from groundtruth import providers
from groundtruth.embed_benchmark import load_dataset, mean_metrics, rank_queries
from groundtruth.retrieval import (
    DEFAULT_HYBRID, STOPWORDS_FR, Document, HybridConfig, analyze, bm25, fuse, hybrid_ranking, stem,
)

ROOT = Path(__file__).resolve().parents[2]
CALIBRATION = Path("backend/tests/fixtures/embed_queries.yaml")
VALIDATION = Path("backend/tests/fixtures/embed_queries_validation.yaml")


def test_analyseur_plain_est_inchange():
    assert analyze("Une fuite d'eau, très ÉNORME !") == ["une", "fuite", "d", "eau", "tres", "enorme"]
    with pytest.raises(ValueError, match="Analyseur lexical inconnu"):
        analyze("texte", "inconnu")


def test_analyseur_francais_retire_les_mots_vides_et_rapproche_les_formes():
    assert analyze("Les fuites du plafond", "fr") == analyze("une fuite de plafonds", "fr") == ["fuit", "plafond"]
    assert analyze("cassé cassée cassés", "fr") == ["cass", "cass", "cass"]
    # Les négations portent le sens d'une phrase : elles ne sont jamais des mots vides.
    assert {"ne", "pas", "sans", "ni", "plus"}.isdisjoint(STOPWORDS_FR)
    assert "pas" in analyze("pas de fuite", "fr")
    assert stem("eau") == "eau" and stem("gaz") == "gaz"


def test_bm25_francais_trouve_le_pluriel_que_le_lexique_simple_manque():
    documents = [Document("fuite", "Une fuite sous l'évier.", {}), Document("devis", "Un devis pour la peinture.", {})]
    assert bm25("des fuites", documents) == []
    assert bm25("des fuites", documents, analyzer="fr") == ["fuite"]


def test_fuse_accepte_k_et_poids():
    first, second = ["a", "b", "c"], ["c", "b", "a"]
    ranking, scores = fuse(first, second)
    assert ranking == ["a", "c", "b"] and scores["a"] == scores["c"] > scores["b"]
    ranking, scores = fuse(first, second, weights=(1, 3))
    assert ranking == ["c", "b", "a"]
    _, small_k = fuse(first, second, k=1)
    _, large_k = fuse(first, second, k=100)
    assert small_k["a"] - small_k["c"] == 0 and small_k["a"] > large_k["a"]
    assert fuse(["a"], ["b"], weights=(1, 2), k=10)[1]["b"] == pytest.approx(2 / 11)


def test_hybride_ordonne_selon_les_poids_et_borne_les_listes():
    documents = [Document(key, key, {}) for key in ("lexical", "vectoriel", "autre")]
    vector = ["vectoriel", "autre", "lexical"]
    # « lexical » est seul à correspondre au mot de la requête : à poids égaux la fusion le place en tête.
    ranking, _ = hybrid_ranking("lexical", documents, vector, HybridConfig(rrf_k=1))
    assert ranking[0] == "lexical"
    ranking, _ = hybrid_ranking("lexical", documents, vector, HybridConfig(rrf_k=1, vector_weight=5))
    assert ranking[0] == "vectoriel"
    ranking, scores = hybrid_ranking("lexical", documents, vector, HybridConfig(vector_limit=1))
    assert set(scores) == {"lexical", "vectoriel"}
    ranking, scores = hybrid_ranking("lexical", documents, vector, HybridConfig(lexical_limit=0))
    assert ranking == ["vectoriel", "autre", "lexical"]


def test_reglage_par_defaut_est_celui_mesure():
    # Réglage retenu sur la calibration (docs/BENCHMARKS.md) : changer une valeur exige de remesurer.
    assert DEFAULT_HYBRID == HybridConfig(analyzer="plain", rrf_k=10, vector_weight=10, lexical_weight=1,
                                          lexical_limit=20, vector_limit=20)
    assert providers.RETRIEVAL_TASK == "Given a web search query, retrieve relevant passages that answer the query"
    documents = [Document("a", "x", {})]
    assert hybrid_ranking("x", documents, ["a"]) == hybrid_ranking("x", documents, ["a"], DEFAULT_HYBRID)


def test_le_reglage_par_defaut_ne_noie_plus_les_vecteurs():
    """Cause de la dégradation : à poids égaux, un mot commun placé haut par BM25 doublait un cas hors sujet."""
    documents = [Document(key, text, {}) for key, text in (
        ("pertinent", "Des cambrioleurs ont fracturé une fenêtre."),
        ("voisin", "Je ne peux plus fermer la maison, les clés sont avec moi."),
        ("autre", "Devis pour peindre les boiseries."))]
    # BM25 aime « maison » et « plus » (cas voisin), les vecteurs aiment le cas pertinent.
    query = "La maison ne ferme plus après un cambriolage"
    vector = ["pertinent", "autre", "voisin"]
    assert hybrid_ranking(query, documents, vector, HybridConfig())[0][0] == "voisin"
    assert hybrid_ranking(query, documents, vector)[0][0] == "pertinent"


def test_jeux_de_calibration_et_de_validation_sont_disjoints():
    calibration = load_dataset(ROOT, CALIBRATION)
    validation = load_dataset(ROOT, VALIDATION, minimum=30)
    assert len(calibration[1]) == 42 and len(validation[1]) == 30
    assert {doc.id for doc in calibration[0]}.isdisjoint(doc.id for doc in validation[0])
    assert {query["text"] for query in calibration[1]}.isdisjoint(query["text"] for query in validation[1])
    relevant = {key for query in validation[1] for key in query["relevant"]}
    assert relevant.isdisjoint(key for query in calibration[1] for key in query["relevant"])
    assert not any(doc.id.startswith("support-rag") for doc in validation[0])
    assert calibration[2] != validation[2] and calibration[3] != validation[3]
    with pytest.raises(ValueError, match="au moins 40"):
        load_dataset(ROOT, VALIDATION)


def test_classement_a_partir_de_vecteurs_calcules():
    documents, queries, *_ = load_dataset(ROOT, VALIDATION, minimum=30)
    dimension = len(documents)
    doc_vectors = [[1.0 if i == j else 0.0 for j in range(dimension)] for i in range(dimension)]
    index = {doc.id: i for i, doc in enumerate(documents)}
    # Vecteur de requête = vecteur du premier cas pertinent : les vecteurs seuls classent ce cas en tête.
    query_vectors = [doc_vectors[index[query["relevant"][0]]] for query in queries]
    results = rank_queries(documents, queries, doc_vectors, query_vectors, DEFAULT_HYBRID)
    assert all(row["vector_ranking"][0] == row["relevant"][0] for row in results)
    metrics = mean_metrics(results)
    assert metrics["vector"]["ndcg_at_10"] == 1.0
    assert 0 < metrics["hybrid"]["ndcg_at_10"] <= 1.0
    assert providers.RETRIEVAL_TASK
