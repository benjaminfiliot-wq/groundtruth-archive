import json
import shutil
import sqlite3
import subprocess

import httpx
from fastapi.testclient import TestClient

from groundtruth import providers
from groundtruth.api import create_app
from groundtruth.cli import main

from conftest import FIXTURES, eventually, finished_run


def test_cli(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    target = tmp_path / "cible.yaml"
    shutil.copyfile(FIXTURES / "baseline.yaml", target)
    subprocess.run(["git", "-C", str(tmp_path), "add", "cible.yaml"], check=True)
    subprocess.run([
        "git", "-C", str(tmp_path), "-c", "user.name=Fictif", "-c", "user.email=git@example.invalid",
        "commit", "-qm", "Cible fictive",
    ], check=True)
    shutil.copyfile(FIXTURES / "candidate.yaml", target)
    monkeypatch.chdir(tmp_path)
    pack_path = str(FIXTURES / "pack")
    assert main(["validate", pack_path]) == 0
    assert "valide" in capsys.readouterr().out
    assert main(["run", "--pack", pack_path, "--target", "cible.yaml"]) == 0
    run = json.loads(capsys.readouterr().out)
    assert run["cases"][0]["repeats"][0]["checks"][1]["passed"] is None
    assert main(["compare", "--pack", pack_path, "--baseline", "git:HEAD:cible.yaml",
                 "--candidate", "cible.yaml", "--out", "rapport.md", "--json", "verdict.json"]) == 1
    assert json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))["decision"] == "BLOCK"
    assert (tmp_path / "rapport.md").read_text(encoding="utf-8") == capsys.readouterr().out
    assert main(["benchmark", "--pack", pack_path, "--target", str(FIXTURES / "baseline.yaml")]) == 0
    assert json.loads(capsys.readouterr().out)["block"]["recall"] == 1
    assert main(["validate", "absent"]) == 2


def test_cli_warn(tmp_path, capsys):
    pack = tmp_path / "pack"
    shutil.copytree(FIXTURES / "pack", pack)
    with (pack / "pack.yaml").open("a", encoding="utf-8") as file:
        file.write("\nthresholds: {block_on_critical: false}\n")
    args = [
        "compare", "--pack", str(pack),
        "--baseline", str(FIXTURES / "baseline.yaml"),
        "--candidate", str(FIXTURES / "candidate.yaml"),
    ]
    assert main(args) == 0
    assert "WARN" in capsys.readouterr().out
    assert main([*args, "--fail-on", "warn"]) == 1


def test_api(tmp_path, monkeypatch):
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    targets = tmp_path / "targets"
    targets.mkdir()
    for name in ("baseline.yaml", "candidate.yaml"):
        shutil.copyfile(FIXTURES / name, targets / name)
    db = tmp_path / "database.sqlite"
    with TestClient(create_app(tmp_path, db)) as client:
        assert client.get("/health").json() == {
            "status": "ok", "ollama": False, "agent_model": "ifm/k2-horizon:0.9b",
        }
        summary = client.get("/packs").json()[0]
        assert summary == {
            "id": "fictif", "name": "Atelier fictif", "language": "fr", "tasks": 1, "cases": 2,
        }
        assert client.get("/packs/fictif").json()["cases"][0]["id"] == "voyant"
        assert client.get("/packs/fictif/proposals").json() == []
        proposal = client.post("/packs/fictif/proposals", json={"n": 2}).json()
        assert proposal["status"] == "done"
        batch, = client.get("/packs/fictif/proposals").json()
        assert batch["id"] == proposal["id"] and len(batch["cases"]) == 2
        assert len(client.get("/packs/fictif").json()["cases"]) == 2
        assert client.get("/targets").json()[0]["file"] == "targets/baseline.yaml"
        request = {
            "pack": "fictif", "baseline": "targets/baseline.yaml",
            "candidate": "candidate.yaml", "repeats": 2,
        }
        assert client.post("/runs", json={**request, "candidate": "../database.sqlite"}).status_code == 404
        assert client.post("/runs", json={**request, "repeats": 0}).status_code == 422
        assert client.post("/runs", json={**request, "candidate": "../database"}).status_code == 404
        response = client.post("/runs", json=request)
        assert response.status_code == 200
        assert response.json()["status"] == "queued"
        run_id = response.json()["id"]
        run = finished_run(client, run_id)
        assert run["status"] == "done"
        assert run["verdict"]["decision"] == "BLOCK"
        assert client.get(f"/runs/{run_id}/analysis").json() == run["verdict"]["analysis"]
        assert client.get("/runs/absent/analysis").status_code == 404
        assert client.get("/runs").json()[0]["delta"] == -0.5
        report = client.get(f"/runs/{run_id}/report.md")
        assert report.headers["content-type"].startswith("text/markdown")
        assert "BLOCK" in report.text
        review = {"run_id": run_id, "case_id": "voyant", "label": "ko", "note": "Voyant absent"}
        queue = client.get("/reviews/queue").json()
        assert queue == [{
            "run_id": run_id, "case_id": "voyant", "task": "tri", "reason": "regressed",
            "baseline_output": run["verdict"]["cases"][0]["baseline_output"],
            "candidate_output": run["verdict"]["cases"][0]["sample_output"],
        }]
        assert queue[0]["baseline_output"] != queue[0]["candidate_output"]
        assert client.post("/reviews", json=review).status_code == 200
        assert client.get("/reviews/queue").json() == []
        saved_review, = client.get("/reviews").json()
        assert saved_review == {**review, "created_at": saved_review["created_at"]}
        assert saved_review["created_at"]
        assert client.post("/reviews", json={**review, "case_id": "absent"}).status_code == 404
        preflight = client.options("/runs", headers={
            "Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
        })
        assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"

        benchmark_request = {"pack": "fictif", "target": "targets/baseline.yaml", "repeats": 2}
        assert client.get("/benchmarks/absent").status_code == 404
        assert client.post("/benchmarks", json={**benchmark_request, "repeats": 0}).status_code == 422
        queued = client.post("/benchmarks", json=benchmark_request).json()
        assert queued["status"] == "queued"
        benchmark_id = queued["id"]
        benchmark = client.get(f"/benchmarks/{benchmark_id}").json()
        assert benchmark["status"] == "done"
        assert benchmark["finished_at"]
        assert benchmark["result"]["block"]["true_positives"] == 1
        assert client.get("/benchmarks").json() == [{
            "id": benchmark_id, "created_at": benchmark["created_at"], "pack": "fictif",
            "target": "targets/baseline.yaml", "status": "done",
            "block": {"precision": 1, "recall": 1, "false_positives": 0},
        }]

        def fail(*args):
            raise RuntimeError("panne fictive")

        monkeypatch.setattr(providers, "generate", fail)
        failed_id = client.post("/runs", json=request).json()["id"]
        assert finished_run(client, failed_id)["status"] == "error"
        assert client.get(f"/runs/{failed_id}/report.md").status_code == 409
        failed_benchmark = client.post("/benchmarks", json=benchmark_request).json()["id"]
        failed = client.get(f"/benchmarks/{failed_benchmark}").json()
        assert failed["status"] == "error"
        assert failed["finished_at"] and failed["result"] is None

    with TestClient(create_app(tmp_path, db)) as client:
        assert client.get(f"/runs/{run_id}").json() == run
        assert client.get("/reviews").json() == [saved_review]
        assert client.get(f"/benchmarks/{benchmark_id}").json() == benchmark
        # une cible peut aussi être désignée par son nom, sans extension
        assert client.post("/runs", json={**request, "baseline": "baseline"}).status_code == 200
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT case_id, label, note FROM reviews").fetchall() == [
            ("voyant", "ko", "Voyant absent"),
        ]



def test_review_schema_migration(tmp_path):
    db = tmp_path / "legacy.sqlite"
    with sqlite3.connect(db) as connection:
        connection.executescript("""
            CREATE TABLE reviews (
                id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
                case_id TEXT NOT NULL, label TEXT NOT NULL, note TEXT NOT NULL
            );
            INSERT INTO reviews VALUES (1, 'fictif', 'voyant', 'ok', '');
        """)
    with TestClient(create_app(tmp_path, db)) as client:
        assert client.get("/reviews").json() == [{
            "run_id": "fictif", "case_id": "voyant", "label": "ok", "note": "",
            "created_at": None,
        }]


def test_model_timeout_reglable(monkeypatch):
    from groundtruth import providers

    monkeypatch.delenv("GROUNDTRUTH_MODEL_TIMEOUT", raising=False)
    assert providers.model_timeout() == 900
    monkeypatch.setenv("GROUNDTRUTH_MODEL_TIMEOUT", "120")
    assert providers.model_timeout() == 120


def test_think_transmis_et_dans_la_cle_de_cache(monkeypatch):
    from groundtruth import cache, providers
    from groundtruth.models import Target

    corps = []

    class Reponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "{}"}, "eval_count": 1, "eval_duration": 1}

    monkeypatch.setattr(providers.httpx, "post", lambda url, json, timeout: corps.append(json) or Reponse())
    monkeypatch.setattr(providers.telemetry, "traced_call", lambda model, call, **kw: call().json())
    cible = Target(name="k", provider="ollama", model="m", think=False)
    providers.generate(cible, "t", "x")
    assert corps[-1]["think"] is False
    providers.generate(cible.model_copy(update={"think": None}), "t", "x")
    assert "think" not in corps[-1]
    assert cache.cache_key(cible, "t", "x", 0) != cache.cache_key(cible.model_copy(update={"think": True}), "t", "x", 0)
    monkeypatch.delenv("GROUNDTRUTH_AGENT_THINK", raising=False)
    assert providers.helper_think() is False
    monkeypatch.setenv("GROUNDTRUTH_AGENT_THINK", "low")
    assert providers.helper_think() == "low"


def test_origines_cors_reglables(monkeypatch):
    from groundtruth.api import cors_origins

    monkeypatch.delenv("GROUNDTRUTH_CORS_ORIGINS", raising=False)
    assert cors_origins() == ["http://localhost:3000", "http://127.0.0.1:3000"]
    monkeypatch.setenv("GROUNDTRUTH_CORS_ORIGINS", "https://groundtruth.localhost/, http://localhost:3199")
    assert cors_origins() == ["https://groundtruth.localhost", "http://localhost:3199"]


def test_markdown_garde_les_apostrophes():
    from groundtruth.reports import markdown_text

    assert markdown_text("l'application <b> & #1") == "l'application &lt;b&gt; &amp; \\#1"


def test_api_keeps_report_and_webhook_after_model_timeouts(tmp_path, monkeypatch):
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    targets = tmp_path / "targets"
    targets.mkdir()
    baseline = (FIXTURES / "baseline.yaml").read_text(encoding="utf-8")
    (targets / "baseline.yaml").write_text(baseline, encoding="utf-8")
    (targets / "candidate.yaml").write_text(
        baseline.replace("provider: stub", "provider: ollama")
        .replace("model: automate", "model: ifm/k2-horizon:0.9b"),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROUNDTRUTH_AGENTS", "off")
    webhook_url = "http://local.invalid/webhook"
    monkeypatch.setenv("GROUNDTRUTH_WEBHOOKS", webhook_url)
    steps = []
    sent = []

    def post(url, *, json, timeout):
        request = httpx.Request("POST", url)
        if url == webhook_url:
            sent.append(json)
            return httpx.Response(200, request=request)
        assert url.endswith("/api/chat")
        prompt = json["messages"][-1]["content"]
        steps.append(prompt)
        if "cobalt" in prompt:
            raise httpx.ReadTimeout("fictif")
        return httpx.Response(200, json={"message": {"content": '{"active": false}'}}, request=request)

    monkeypatch.setattr(httpx, "post", post)
    with TestClient(create_app(tmp_path, tmp_path / "database.sqlite")) as client:
        response = client.post("/runs", json={
            "pack": "fictif", "baseline": "baseline.yaml", "candidate": "candidate.yaml",
            "repeats": 1, "no_cache": True,
        })
        run_id = response.json()["id"]
        run = finished_run(client, run_id)
        assert (run["status"], run["verdict"]["decision"]) == ("done", "WARN")
        report = client.get(f"/runs/{run_id}/report.md")
        assert report.status_code == 200 and "ReadTimeout" in report.text
        assert eventually(lambda: sent)
        assert sent[0]["cases"][0]["status"] == "error"
        assert sent[0]["compared_cases"] == 1
        assert len(steps) == 3 and steps[0] == steps[1] and "veille" in steps[2]
