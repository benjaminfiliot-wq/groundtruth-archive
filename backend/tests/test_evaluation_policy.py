import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from conftest import FIXTURES, finished_run
from groundtruth import api, providers


def catalog(root):
    shutil.copytree(FIXTURES / "pack", root / "packs" / "fictif")
    (root / "targets").mkdir()
    (root / "targets" / "local.yaml").write_text(
        'schema_version: 1\nname: Fixture\nprovider: ollama\nmodel: fixture\n', encoding="utf-8",
    )
    return root / "db.sqlite"


RUN = {"pack": "fictif", "baseline": "local", "candidate": "local", "repeats": 1, "no_cache": True}
BENCHMARK = {"pack": "fictif", "target": "local", "no_cache": True}
PROPOSALS = "/packs/fictif/proposals"


def test_model_benchmark_and_proposal_wait_while_campaign_runs(tmp_path, monkeypatch):
    db = catalog(tmp_path)
    started, release = Event(), Event()
    bench_entered, proposal_entered = Event(), Event()
    benchmark, proposals = api.benchmark, api.design_proposals

    def generate(_target, _task, source, _context):
        if source == "voyant cobalt":
            started.set()
            assert release.wait(5)
        return '{"active": true}' if "cobalt" in source else '{"active": false}'

    def tracked_benchmark(*args, **kwargs):
        bench_entered.set()
        return benchmark(*args, **kwargs)

    def tracked_proposals(*args, **kwargs):
        proposal_entered.set()
        return proposals(*args, **kwargs)

    monkeypatch.setattr(api, "benchmark", tracked_benchmark)
    monkeypatch.setattr(api, "design_proposals", tracked_proposals)
    monkeypatch.setattr(providers, "generate", generate)
    with TestClient(api.create_app(tmp_path, db)) as client, ThreadPoolExecutor(4) as pool:
        run = client.post("/runs", json=RUN).json()
        assert started.wait(5)
        future = pool.submit(client.post, "/benchmarks", json=BENCHMARK)
        batches = [pool.submit(client.post, PROPOSALS, json={"n": 2}) for _ in range(2)]
        try:
            assert not bench_entered.wait(0.35)
            assert not proposal_entered.wait(0.35)
            assert client.get("/packs/fictif").status_code == 200
        finally:
            release.set()
        bench = future.result(timeout=10).json()
        assert client.get(f"/benchmarks/{bench['id']}").json()["status"] == "done"
        assert finished_run(client, run["id"])["status"] == "done"
        assert all(batch.result(timeout=10).status_code == 200 for batch in batches)
        proposed = client.get(PROPOSALS).json()
        ids = [c["id"] for batch in proposed for c in batch["cases"]]
        assert len(proposed) == 2 and len(ids) == len(set(ids)) == 4
        assert len(client.get("/packs/fictif").json()["cases"]) == 2


def test_restart_marks_unfinished_benchmark_without_replaying(tmp_path):
    db = catalog(tmp_path)
    with TestClient(api.create_app(tmp_path, db)):
        pass
    with sqlite3.connect(db) as conn:
        conn.executemany("INSERT INTO benchmarks (id, created_at, pack, target, status) VALUES (?, 'fixture', 'fictif', 'local', ?)",
                         [("waiting", "queued"), ("interrupted", "running")])
    with TestClient(api.create_app(tmp_path, db)) as client:
        for name in ("waiting", "interrupted"):
            row = client.get(f"/benchmarks/{name}").json()
            assert row["status"] == "error" and row["finished_at"] and row["result"] is None


@pytest.mark.parametrize("judge_enabled", [False, True])
def test_provisional_or_disabled_judge_cannot_clear_review_even_on_pass(tmp_path, monkeypatch, judge_enabled):
    db = catalog(tmp_path)
    monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "fictif-test")
    monkeypatch.setattr(providers, "generate", lambda _t, _task, source, _ctx: (
        '{"active": true}' if "cobalt" in source else '{"active": false}'
    ))
    if judge_enabled:
        monkeypatch.setenv("GROUNDTRUTH_K2_JUDGE_MODEL", "ifm/k2-horizon:0.9b")
        monkeypatch.setattr(providers, "ollama_available", lambda: True)
        monkeypatch.setattr(api.k2, "chat", lambda *a, **kw: '{"score":5}')
    auth = {"Authorization": "Bearer fictif-test"}
    with TestClient(api.create_app(tmp_path, db)) as client:
        run_id = client.post("/runs", json=RUN, headers=auth).json()["id"]
        run = finished_run(client, run_id)
        assert run["verdict"]["decision"] == "PASS"
        pending = client.get("/reviews/queue").json()
        assert len(pending) == 2 and {row["reason"] for row in pending} == {"judge_review_required"}
        assert "le verdict n'est pas une approbation" in client.get(f"/runs/{run_id}/report.md").text
        assert client.get("/reviews").json() == []
        for row, label in zip(pending, ("ok", "ko"), strict=True):
            review = {"run_id": run_id, "case_id": row["case_id"], "label": label, "note": "Vérifié manuellement"}
            assert client.post("/reviews", json=review).status_code == 401
            assert client.post("/reviews", json={**review, "note": " "}, headers=auth).status_code == 422
            assert client.post("/reviews", json=review, headers=auth).status_code == 200
        assert client.get("/reviews/queue").json() == []
        assert {item["label"] for item in client.get("/reviews").json()} == {"ok", "ko"}
        assert client.get(f"/runs/{run_id}").json()["verdict"]["decision"] == "PASS"
