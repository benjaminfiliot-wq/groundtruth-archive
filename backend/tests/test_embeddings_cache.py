"""Cache de campagne et espaces de vecteurs : invalidation et séparation par modèle d'embedding.

Tout est hors ligne (fournisseurs simulés). Le même contrôle sur le service réel est décrit
dans docs/BENCHMARKS.md (« Embeddings et cache en production »).
"""

import hashlib
import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from qdrant_client import QdrantClient

from groundtruth import agents, embed_guard, k2, providers, retrieval
from groundtruth.cache import CampaignCache, cache_key
from groundtruth.engine import compare_targets
from groundtruth.models import Case, Check, Target, load_pack
from groundtruth.retrieval import Document, search_documents
from groundtruth.vectors import (
    CASES, DIMENSIONS, FAILURES, MemoryStore, QdrantStore, model_collection,
)

QWEN = "qwen3-embedding:0.6b"
FIXTURE_PACK = Path(__file__).parent / "fixtures" / "pack"


def make_target(**changes):
    base = Target(
        name="cible", provider="ollama", model="fixture", system_prompt="Système fictif",
        prompts={"tri": "Entrée : {input}\nPassages :\n{context}"},
        options={"temperature": 0.6, "seed": 7, "context_top_k": 1}, think=False,
    )
    return base.model_copy(update=changes) if changes else base


# --- Clés de cache -------------------------------------------------------------------------

def key(target=None, *, task="tri", source="texte", repeat=0, context=("a", "b")):
    return cache_key(target or make_target(), task, source, repeat, list(context))


@pytest.fixture(autouse=True)
def default_embedding(monkeypatch):
    monkeypatch.delenv("GROUNDTRUTH_EMBED_MODEL", raising=False)


def test_key_is_stable_and_ignores_name_but_not_seed():
    reference = key()
    assert reference == key()
    assert len(reference) == 64
    assert key(make_target(name="autre nom")) == reference
    assert key(make_target(options={"temperature": 0.6, "seed": 99, "context_top_k": 1})) != reference


@pytest.mark.parametrize("name, target, other", [
    ("fournisseur", {"provider": "openai", "base_url": "http://x"}, {}),
    ("modèle", {"model": "fixture-v2"}, {}),
    ("prompt système", {"system_prompt": "Système modifié"}, {}),
    ("gabarit", {"prompts": {"tri": "Autre gabarit : {input}\n{context}"}}, {}),
    ("option", {"options": {"temperature": 0.7, "seed": 7, "context_top_k": 1}}, {}),
    ("option ajoutée", {"options": {"temperature": 0.6, "seed": 7, "context_top_k": 1, "top_p": 0.5}}, {}),
    ("context_top_k", {"options": {"temperature": 0.6, "seed": 7, "context_top_k": 2}}, {}),
    ("réflexion", {"think": True}, {}),
    ("entrée", {}, {"source": "autre texte"}),
    ("répétition", {}, {"repeat": 1}),
    ("tâche absente du gabarit", {"prompts": {"default": "{input} {context}"}}, {"task": "autre"}),
    ("passage visible", {}, {"context": ("a modifié", "b")}),
])
def test_key_changes_when_anything_that_shapes_the_output_changes(name, target, other):
    assert key(make_target(**target), **other) != key(), name


def test_think_unset_differs_from_false_and_abandons_historic_key(monkeypatch):
    unset = make_target(think=None)
    assert key(unset) != key(make_target(think=False))
    # L'ancienne clé sans provenance ne peut jamais être réutilisée.
    parts = ["ollama", "fixture", "Système fictif", "Entrée : texte\nPassages :\na",
             {"context_top_k": 1, "temperature": 0.6}, "texte", 0]
    legacy = hashlib.sha256(json.dumps(
        parts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    assert key(unset) != legacy


def test_hidden_context_does_not_change_the_key():
    # Passage au-delà de context_top_k : jamais transmis au modèle.
    assert key(context=("a", "b")) == key(context=("a", "autre passage masqué"))
    # Gabarit sans {context} : le contexte n'entre jamais dans le prompt.
    plain = make_target(prompts={"tri": "Entrée : {input}"})
    assert key(plain, context=("a",)) == key(plain, context=("z",))


def test_embedding_model_is_part_of_the_key(monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    legacy = key()
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
    qwen = key()
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "nomic-embed-text")
    other = key()
    assert len({legacy, qwen, other}) == 3
    # Même modèle écrit autrement : même clé (casse, espaces, :latest).
    for spelling in ("Qwen3-Embedding:0.6B", f"  {QWEN}  ", ""):
        monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", spelling)
        assert key() == qwen, spelling
    for spelling in ("bge-m3:latest", "BGE-M3"):
        monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", spelling)
        assert key() == legacy, spelling


def test_k2_target_key_changes_with_server_and_profile(monkeypatch):
    k2_target = make_target(model="ifm/k2-horizon:0.9b", options={"num_ctx": 8192, "seed": 7})
    local = key(k2_target)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11435")
    assert key(k2_target) != local
    monkeypatch.delenv("OLLAMA_BASE_URL")
    assert key(k2_target.model_copy(update={"options": {"num_ctx": 4096, "seed": 7}})) != local


# --- Campagnes : froid, chaud, invalidation --------------------------------------------------

@pytest.fixture
def campaign_env(monkeypatch, tmp_path):
    calls = []

    def generate(target, task, source, context=()):
        calls.append((target.name, target.model, source))
        return json.dumps({"active": "cobalt" in source, "sortie": f"{target.model}:{source}"})

    monkeypatch.setattr(providers, "generate", generate)
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.setattr(k2, "installed_models", lambda url: {
        model: {"digest": model + "-digest"} for model in ("fixture", "fixture-v2")
    })
    pack = load_pack(FIXTURE_PACK)
    baseline = Target(name="base", provider="ollama", model="fixture", system_prompt="S",
                      options={"temperature": 0.6, "seed": 7})
    return calls, pack, baseline, tmp_path / "campaign.db"


def run(env, baseline, candidate, *, pack=None, **kwargs):
    calls, default_pack, _, db = env
    return compare_targets(pack or default_pack, baseline, candidate, repeats=2, db=db, **kwargs)


def test_cold_then_warm_gives_identical_results(campaign_env):
    calls, pack, baseline, _ = campaign_env
    count = len(pack.cases) * 2
    cold = run(campaign_env, baseline, baseline)
    # Même cible des deux côtés : la baseline remplit le cache, la candidate le relit.
    assert cold["cache"] == {"hits": count, "misses": count}
    generated = len(calls)
    warm = run(campaign_env, baseline, baseline)
    assert warm["cache"] == {"hits": count * 2, "misses": 0}
    assert len(calls) == generated, "aucun appel modèle quand tout est en cache"
    for field in ("decision", "baseline_pass_rate", "candidate_pass_rate", "cases", "baseline_latency_s"):
        assert warm[field] == cold[field], field


def test_each_target_change_invalidates_only_what_changed(campaign_env):
    calls, pack, baseline, _ = campaign_env
    count = len(pack.cases) * 2
    run(campaign_env, baseline, baseline)
    for change in (
        {"model": "fixture-v2"}, {"system_prompt": "S modifié"}, {"think": True},
        {"options": {"temperature": 0.9, "seed": 7}}, {"prompts": {"default": "Autre : {input}"}},
    ):
        before = len(calls)
        result = run(campaign_env, baseline, baseline.model_copy(update=change))
        assert result["cache"] == {"hits": count, "misses": count}, change
        assert len(calls) - before == count, change
    # Une autre graine exige une nouvelle génération.
    before = len(calls)
    result = run(campaign_env, baseline, baseline.model_copy(update={"options": {"temperature": 0.6, "seed": 1}}))
    assert result["cache"] == {"hits": count, "misses": count} and len(calls) - before == count


def test_changed_pack_case_misses_only_that_case(campaign_env):
    calls, pack, baseline, _ = campaign_env
    count = len(pack.cases) * 2
    run(campaign_env, baseline, baseline)
    edited = pack.model_copy(deep=True)
    edited.cases[0] = edited.cases[0].model_copy(update={"input": edited.cases[0].input + " (modifié)"})
    before = len(calls)
    result = run(campaign_env, baseline, baseline, pack=edited)
    assert result["cache"] == {"hits": 2 * count - 2, "misses": 2}
    assert len(calls) - before == 2, "deux répétitions du seul cas modifié"
    # Un autre pack avec les mêmes entrées réutilise la génération (l'identifiant du pack ne compte pas).
    renamed = pack.model_copy(update={"id": "autre-pack"})
    before = len(calls)
    result = run(campaign_env, baseline, baseline, pack=renamed)
    assert result["cache"]["misses"] == 0 and len(calls) == before


def test_changed_checks_reuse_generation_but_are_reevaluated(campaign_env):
    calls, pack, baseline, _ = campaign_env
    first = run(campaign_env, baseline, baseline)
    assert first["baseline_pass_rate"] == 1.0
    strict = pack.model_copy(deep=True)
    strict.tasks[0].checks = [Check(type="max_length", chars=1)]
    before = len(calls)
    second = run(campaign_env, baseline, baseline, pack=strict)
    assert len(calls) == before and second["cache"]["misses"] == 0
    assert first["baseline_pass_rate"] != second["baseline_pass_rate"]


def test_embedding_model_change_misses_then_returns_to_warm(campaign_env, monkeypatch):
    calls, pack, baseline, _ = campaign_env
    count = len(pack.cases) * 2
    run(campaign_env, baseline, baseline)
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    legacy = run(campaign_env, baseline, baseline)
    assert legacy["cache"] == {"hits": count, "misses": count}, "aucune entrée de Qwen3 n'est relue avec bge-m3"
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "nomic-embed-text")
    other = run(campaign_env, baseline, baseline)
    assert other["cache"] == {"hits": count, "misses": count}
    # Retour au premier modèle : ses entrées existent toujours.
    monkeypatch.delenv("GROUNDTRUTH_EMBED_MODEL")
    before = len(calls)
    back = run(campaign_env, baseline, baseline)
    assert back["cache"]["misses"] == 0 and len(calls) == before


def test_stub_and_forced_runs_never_touch_the_cache(campaign_env):
    calls, pack, baseline, db = campaign_env
    stub = Target(name="stub", provider="stub", stub_default={"default": "ok"})
    assert run(campaign_env, stub, stub)["cache"] == {"hits": 0, "misses": 0}
    assert not db.exists() or not _cache_rows(db)
    forced = run(campaign_env, baseline, baseline, no_cache=True)
    assert forced["cache"] == {"hits": 0, "misses": 0}
    assert not _cache_rows(db)


def _cache_rows(db):
    import sqlite3
    with closing(sqlite3.connect(db)) as connection:
        try:
            return connection.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
        except sqlite3.OperationalError:
            return 0


def test_cache_put_never_overwrites_first_result(tmp_path):
    cache = CampaignCache(tmp_path / "c.db")
    assert cache.get("k") is None
    assert cache.put("k", "premier", 1.5) == ("premier", 1.5)
    assert cache.put("k", "second", 9.0) == ("premier", 1.5)
    assert cache.get("k") == ("premier", 1.5)


# --- Espaces de vecteurs ---------------------------------------------------------------------

def test_collection_names_separate_models_and_contexts(monkeypatch):
    assert model_collection(CASES, "bge-m3") == CASES
    assert model_collection(FAILURES, "bge-m3") == FAILURES
    qwen = model_collection(CASES, QWEN)
    other = model_collection(CASES, "nomic-embed-text")
    assert len({CASES, qwen, other}) == 3
    assert model_collection(CASES, QWEN) == qwen
    assert model_collection(CASES, QWEN) != model_collection(FAILURES, QWEN)
    monkeypatch.setattr(providers, "QWEN_EMBED_CONTEXT", 4096)
    assert model_collection(CASES, QWEN) not in {qwen, CASES}, "le contexte Qwen3 fait partie de l'identité"
    assert model_collection(CASES, "nomic-embed-text") == other, "le contexte ne concerne que Qwen3"


class SpaceEmbedder:
    """Un espace de vecteurs distinct par modèle : le même texte n'a pas le même vecteur."""

    def __init__(self):
        self.requests = []

    @staticmethod
    def vector(model, text):
        seed = hashlib.sha256(f"{model}|{text}".encode()).digest()
        values = [seed[i % len(seed)] - 127.5 for i in range(DIMENSIONS)]
        return values

    def __call__(self, texts, *, model=None, timeout=60):
        model = model or providers.embedding_model()
        self.requests.append((model, list(texts)))
        prefix = "Query: "
        return [self.vector(model, text.split(prefix, 1)[1] if text.startswith("Instruct:") else text)
                for text in texts]


@pytest.fixture
def shared_store(monkeypatch):
    store = MemoryStore()
    embedder = SpaceEmbedder()
    monkeypatch.setattr(retrieval, "vector_store", lambda *, model: store)
    monkeypatch.setattr(providers, "embed_documents", embedder)
    monkeypatch.setenv("GROUNDTRUTH_RERANKER", "none")
    return store, embedder


DOCUMENTS = [Document(f"cas-{i}", f"Texte fictif numéro {i} sur un sujet {i % 3}", {}) for i in range(6)]


def search(query):
    return search_documents(query, CASES, DOCUMENTS, k=3, use_reranker=False)


def test_changing_model_reindexes_into_a_new_space(shared_store, monkeypatch):
    store, embedder = shared_store
    query = DOCUMENTS[2].text
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    assert search(query)[0]["id"] == "cas-2"
    legacy_vectors = dict(store.vectors[(CASES, "retrieval")])
    assert len(legacy_vectors) == len(DOCUMENTS)

    # Deuxième recherche, même modèle : seule la requête est encodée, rien n'est réindexé.
    embedder.requests.clear()
    search(query)
    assert [len(texts) for _, texts in embedder.requests] == [1]

    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
    embedder.requests.clear()
    assert search(query)[0]["id"] == "cas-2"
    encoded = [text for model, texts in embedder.requests if model == QWEN for text in texts]
    assert {doc.text for doc in DOCUMENTS} <= set(encoded), "tous les documents sont réencodés avec Qwen3"
    assert {model for model, _ in embedder.requests} == {QWEN}

    qwen_collection = model_collection(CASES, QWEN)
    assert set(store.vectors) == {(CASES, "retrieval"), (qwen_collection, "retrieval")}
    # L'ancien espace est intact, le nouveau contient uniquement des vecteurs Qwen3.
    assert store.vectors[(CASES, "retrieval")] == legacy_vectors
    for doc in DOCUMENTS:
        stored = store.vectors[(qwen_collection, "retrieval")][doc.vector_key]
        expected = SpaceEmbedder.vector(QWEN, doc.text)
        norm = sum(value * value for value in expected) ** 0.5
        assert stored == pytest.approx([value / norm for value in expected])
        assert stored != legacy_vectors[doc.vector_key]


def test_changing_qwen_context_creates_a_new_space(shared_store, monkeypatch):
    store, embedder = shared_store
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
    search(DOCUMENTS[0].text)
    monkeypatch.setattr(providers, "QWEN_EMBED_CONTEXT", 4096)
    embedder.requests.clear()
    search(DOCUMENTS[0].text)
    assert sum(len(texts) for _, texts in embedder.requests) == len(DOCUMENTS) + 1
    assert len(store.vectors) == 2


def test_qdrant_collections_are_isolated_per_model():
    with closing(QdrantClient(":memory:")) as client:
        legacy, qwen = QdrantStore(client, model="bge-m3"), QdrantStore(client, model=QWEN)
        vector = [1.0] + [0.0] * (DIMENSIONS - 1)
        legacy.upsert(CASES, "retrieval", "cle", vector)
        assert legacy.indexed_keys(CASES, "retrieval") == {"cle"}
        assert qwen.indexed_keys(model_collection(CASES, QWEN), "retrieval") == set()
        assert qwen.search(model_collection(CASES, QWEN), "retrieval", vector, threshold=-1, limit=5) == []
        assert {c.name for c in client.get_collections().collections} == {
            CASES, FAILURES, model_collection(CASES, QWEN), model_collection(FAILURES, QWEN),
        }


def test_proposal_dedup_uses_the_space_of_the_configured_model(shared_store, monkeypatch, pack):
    store, embedder = shared_store
    monkeypatch.setattr(agents, "vector_store", lambda *, model: store)
    candidate = Case(id="nouveau", task=pack.cases[0].task, input="Une formulation sans rapport textuel")
    for model in ("bge-m3", QWEN):
        monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", model)
        embedder.requests.clear()
        assert [case["id"] for case in agents.select_proposals(pack, [candidate], [], 1)] == ["nouveau"]
        assert {requested for requested, _ in embedder.requests} == {model}
    assert {name for name, _ in store.vectors} == {CASES, model_collection(CASES, QWEN)}
    # Un candidat dont le vecteur est identique à celui d'un cas existant est rejeté, quel que soit le modèle.
    duplicate = Case(id="doublon", task=pack.cases[0].task, input=pack.cases[0].input + " ")
    assert agents.select_proposals(pack, [duplicate], [], 1) == []


# --- Garde-fou par embedding -----------------------------------------------------------------

def guard_profile(tmp_path, model):
    path = tmp_path / "profil.json"
    path.write_text(json.dumps({"schema_version": 1, "model": model, "digest": "d", "roles": {
        "input": {"qualified": True, "cutoff": [0.5, 0.1],
                  "prototypes": [["injection", [1.0, 0.0]], ["ok", [0.0, 1.0]]]},
    }}), encoding="utf-8")
    return path


def test_guard_profile_is_tied_to_the_embedding_model(tmp_path, monkeypatch):
    embed_guard.read_profile.cache_clear()
    monkeypatch.setenv("GROUNDTRUTH_EMBED_GUARD_PROFILE", str(guard_profile(tmp_path, QWEN)))
    monkeypatch.setattr(embed_guard, "model_digest", lambda: "d")
    monkeypatch.setattr(embed_guard, "embed", lambda texts: [[1.0, 0.0]] * len(texts))
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
    assert embed_guard.classify("input", ["texte"]) == ["injection"]
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "Qwen3-Embedding:0.6B")  # même modèle, autre graphie
    assert embed_guard.classify("input", ["texte"]) == ["injection"]
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    monkeypatch.setattr(embed_guard, "embed", lambda texts: pytest.fail("profil d'un autre modèle"))
    assert embed_guard.classify("input", ["texte"]) == [None]


def test_guard_embeds_with_the_same_qwen_context_as_retrieval(monkeypatch):
    sent = []

    def post(url, *, json, timeout):
        sent.append(json)
        return httpx.Response(200, json={"embeddings": [[1.0]] * len(json["input"])},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", QWEN)
    embed_guard.embed(["a"])
    providers.embed_documents(["a"])
    assert sent[0]["options"] == sent[1]["options"] == {"num_ctx": providers.QWEN_EMBED_CONTEXT}
    monkeypatch.setenv("GROUNDTRUTH_EMBED_MODEL", "bge-m3")
    embed_guard.embed(["a"])
    assert "options" not in sent[2]
