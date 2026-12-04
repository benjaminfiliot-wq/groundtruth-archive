import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from queue import Queue
from threading import Event
from uuid import uuid4

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from groundtruth import api, providers, runs
from groundtruth.models import load_target
from groundtruth.storage import connect

from conftest import FIXTURES, finished_run


REQUEST = {"pack": "fictif", "baseline": "baseline", "candidate": "candidate", "repeats": 1}


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)])
def database(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        yield tmp_path / "orchestration.db"
        return
    url = os.getenv("GROUNDTRUTH_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("GROUNDTRUTH_TEST_POSTGRES_URL absent")
    schema = sql.Identifier(f"gt_orchestration_{uuid4().hex}")
    with psycopg.connect(url, autocommit=True, connect_timeout=3) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        with monkeypatch.context() as settings:
            settings.setenv("PGOPTIONS", f"-c search_path={schema.as_string()}")
            try:
                yield url
            finally:
                admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


@pytest.fixture
def app(tmp_path, database):
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    targets = tmp_path / "targets"
    targets.mkdir()
    for name in ("baseline", "candidate"):
        shutil.copyfile(FIXTURES / f"{name}.yaml", targets / f"{name}.yaml")
    for name in ("premiere", "deuxieme", "troisieme"):
        (targets / f"{name}.yaml").write_text(
            f"name: {name}\nprovider: ollama\nmodel: fictif\n", encoding="utf-8",
        )
    return api.create_app(tmp_path, database)


def submit(client, **overrides):
    response = client.post("/runs", json={**REQUEST, **overrides})
    assert response.status_code == 200, response.text
    return response.json()


def test_file_fifo_et_stubs_en_parallele(app, monkeypatch):
    started = Queue()
    releases = {name: Event() for name in ("premiere", "deuxieme", "troisieme", "stub")}
    compare = api.compare_targets

    def controlled(pack, baseline, candidate, **kwargs):
        names = {baseline.name, candidate.name}
        name = next((name for name in releases if name in names), "stub")
        started.put(name)
        assert releases[name].wait(15)
        return compare(pack, *stub_targets, **kwargs)

    from groundtruth.models import load_target
    stub_targets = [load_target(str(FIXTURES / f"{name}.yaml")) for name in ("baseline", "candidate")]
    monkeypatch.setattr(api, "compare_targets", controlled)
    with TestClient(app) as client:
        try:
            first = submit(client, baseline="premiere")
            assert started.get(timeout=5) == "premiere"
            second = submit(client, candidate="deuxieme")
            third = submit(client, candidate="troisieme")
            stubs = [submit(client), submit(client)]
            assert [started.get(timeout=5) for _ in stubs] == ["stub", "stub"]
            status = client.get("/orchestration/status").json()
            assert status["queue"] == {"queued": 2, "running": 3}
            active = client.get("/runs", params={"status": "queued,running"}).json()
            assert {row["id"]: row["status"] for row in active} == {
                first["id"]: "running", second["id"]: "queued", third["id"]: "queued",
                **{stub["id"]: "running" for stub in stubs},
            }
            releases["premiere"].set()
            assert started.get(timeout=5) == "deuxieme"
            assert client.get(f"/runs/{third['id']}").json()["status"] == "queued"
            releases["deuxieme"].set()
            assert started.get(timeout=5) == "troisieme"
        finally:
            for event in releases.values():
                event.set()
        for run in (first, second, third, *stubs):
            assert finished_run(client, run["id"])["status"] == "done"


def test_migration_et_reprise(database, app, monkeypatch):
    with connect(database) as connection:
        connection.execute("""
            CREATE TABLE runs (
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, pack TEXT NOT NULL,
                baseline TEXT NOT NULL, candidate TEXT NOT NULL, status TEXT NOT NULL,
                decision TEXT, delta DOUBLE PRECISION, verdict TEXT
            )
        """)
        connection.execute("""
            INSERT INTO runs (id, created_at, pack, baseline, candidate, status)
            VALUES ('ancien', '2026-01-01T00:00:00+00:00', 'fictif', 'baseline', 'candidate', 'done')
        """)
    with monkeypatch.context() as paused:
        paused.setattr(runs, "claim_job", lambda *args: None)
        with TestClient(app) as client:
            interrupted = submit(client, request_id="interruption")["id"]
            queued = submit(client, request_id="reprise", no_cache=True)["id"]
            with connect(database) as connection:
                connection.execute("UPDATE runs SET status = 'running' WHERE id = ?", (interrupted,))
                connection.execute("UPDATE runs SET status = 'failed' WHERE id = 'ancien'")
            with pytest.raises(RuntimeError, match="ordonnanceur"):
                with TestClient(app):
                    pytest.fail("Deux ordonnanceurs ont démarré sur la même base")
            assert client.get(f"/runs/{interrupted}").json()["status"] == "running"
    with TestClient(app) as client:
        orphan = client.get(f"/runs/{interrupted}").json()
        assert orphan["status"] == "error"
        assert "redémarrage" in orphan["failure_reason"]
        assert orphan["finished_at"]
        assert submit(client, request_id="interruption") == {
            "id": interrupted, "status": "error", "duplicate": True,
        }
        assert finished_run(client, queued)["status"] == "done"
        legacy = client.get("/runs/ancien").json()
        assert legacy["status"] == "error"
        assert legacy["trigger"] == "manuel" and legacy["finished_at"] is None
        assert {row["id"] for row in client.get("/runs?status=error").json()} == {interrupted, "ancien"}
        assert client.get("/runs?status=failed").status_code == 422


def test_idempotence_filtres_et_revue(app, monkeypatch):
    with TestClient(app) as client:
        assert client.get("/orchestration/status").json() == {
            "api": "ok", "ollama": False, "queue": {"queued": 0, "running": 0},
            "last_run": None, "reviews_pending": 0,
        }
        older = submit(client)
        assert finished_run(client, older["id"])["status"] == "done"
        since = datetime.now(timezone(timedelta(hours=2))).isoformat()
        with ThreadPoolExecutor(max_workers=4) as pool:
            retries = list(pool.map(
                lambda _: submit(client, request_id="campagne-fictive", trigger="n8n-nuit"), range(4),
            ))
        assert len({run["id"] for run in retries}) == 1
        assert sum(not run["duplicate"] for run in retries) == 1
        run_id = retries[0]["id"]
        done = finished_run(client, run_id)
        assert done["status"] == "done"
        assert submit(client, request_id="campagne-fictive", candidate="absente") == {
            "id": run_id, "status": "done", "duplicate": True,
        }
        rows = client.get("/runs", params={"status": "done", "since": since}).json()
        assert [(row["id"], row["trigger"], row["finished_at"]) for row in rows] == [
            (run_id, "n8n-nuit", done["finished_at"]),
        ]
        assert client.get("/runs", params={"limit": 1}).json() == rows
        assert len(client.get("/runs").json()) == 2
        for query in ({"limit": 0}, {"status": "inconnu"}, {"since": "hier"}):
            assert client.get("/runs", params=query).status_code == 422
        assert client.post("/runs", json={**REQUEST, "trigger": "inconnu"}).status_code == 422

        pending = client.get("/reviews/queue").json()
        assert len(pending) == 2
        assert client.get("/reviews/queue?limit=1").json() == pending[:1]
        assert client.get("/reviews/queue?limit=0").status_code == 422
        review = {"run_id": pending[0]["run_id"], "case_id": pending[0]["case_id"], "label": "ko"}
        assert client.post("/reviews", json=review).status_code == 200
        assert client.get("/reviews/queue?limit=1").json() == pending[1:]

        def unexpected(*args, **kwargs):
            pytest.fail("Génération pendant la surveillance")

        monkeypatch.setattr(providers, "ollama_available", lambda: True)
        monkeypatch.setattr(providers, "ollama_chat", unexpected)
        monkeypatch.setattr(providers, "generate", unexpected)
        assert client.get("/orchestration/status").json() == {
            "api": "ok", "ollama": True, "queue": {"queued": 0, "running": 0},
            "last_run": {"id": run_id, "decision": "BLOCK", "finished_at": done["finished_at"]},
            "reviews_pending": 1,
        }


def test_jeton_sur_toutes_les_routes_post(app, monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "jeton-fictif")
    with TestClient(app) as client:
        for path, body in (
            ("/runs", REQUEST), ("/reviews", {"run_id": "absent", "case_id": "fictif", "label": "ko"}),
            ("/benchmarks", {"pack": "fictif", "target": "baseline"}),
            ("/packs/fictif/proposals", {"n": 1}),
        ):
            for credential in ("", "Bearer invalide", "Basic jeton-fictif"):
                response = client.post(path, json=body, headers={"Authorization": credential})
                assert response.status_code == 401
                assert response.headers["WWW-Authenticate"] == "Bearer"
        assert client.get("/orchestration/status").status_code == 200
        response = client.post("/runs", json=REQUEST, headers={"Authorization": "Bearer jeton-fictif"})
        assert response.status_code == 200
        run = finished_run(client, response.json()["id"])
        assert run["status"] == "done"
        monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "")
        assert client.post("/reviews", json={
            "run_id": run["id"], "case_id": "voyant", "label": "ko",
        }).status_code == 200


def test_erreurs_et_cors(app, monkeypatch):
    with TestClient(app, raise_server_exceptions=False) as client:
        for origin, expected in (("http://localhost:3000", 200), ("https://fictif.invalid", 400)):
            response = client.options("/runs", headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            })
            assert response.status_code == expected
            assert ("access-control-allow-origin" in response.headers) == (expected == 200)

        assert client.post("/runs", json={**REQUEST, "candidate": "inconnue"}).status_code == 404
        response = client.post("/runs", json={**REQUEST, "repeats": "valeur-fictive"})
        assert response.status_code == 422
        assert "valeur-fictive" not in response.text
        assert client.post("/runs", json={**REQUEST, "repeats": 101}).status_code == 422
        assert client.post("/reviews", json={
            "run_id": "fictif", "case_id": "voyant", "label": "ko", "note": "\0",
        }).status_code == 422

        def broken_pack(_path):
            raise RuntimeError("détail interne fictif")

        monkeypatch.setattr(api, "load_pack", broken_pack)
        response = client.get("/packs/fictif")
        assert response.status_code == 500
        assert response.json() == {"detail": "Erreur interne du serveur"}

    monkeypatch.setenv("GROUNDTRUTH_CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match="origines explicites"):
        api.cors_origins()


def test_delai_k2_libere_la_file(app, tmp_path, monkeypatch, caplog):
    (tmp_path / "targets" / "premiere.yaml").write_text(
        "name: premier\nprovider: ollama\nmodel: ifm/k2-horizon:0.9b\n", encoding="utf-8",
    )
    monkeypatch.setenv("GROUNDTRUTH_MODEL_TIMEOUT", "0.5")
    monkeypatch.setenv("GROUNDTRUTH_AGENTS", "off")

    def simulated_model(url, *, json, timeout):
        if json["model"] == "ifm/k2-horizon:0.9b":
            assert timeout == 0.5
            raise httpx.ReadTimeout("adresse interne fictive")
        return httpx.Response(200, json={"message": {"content": "{}"}},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", simulated_model)
    with TestClient(app) as client:
        first = submit(client, baseline="premiere")
        second = submit(client, baseline="deuxieme")
        # Moteur résilient (PR #25) : un délai dépassé ne tue plus la campagne ;
        # les cas sont marqués en erreur et le verdict signale une campagne incomplète.
        incomplete = finished_run(client, first["id"])
        assert incomplete["status"] == "done"
        assert incomplete["verdict"]["decision"] in {"WARN", "BLOCK"}
        assert incomplete["verdict"]["error_cases"] > 0
        assert any("incomplète" in reason for reason in incomplete["verdict"]["reasons"])
        assert finished_run(client, second["id"])["status"] == "done"
        assert "adresse interne fictive" not in caplog.text
