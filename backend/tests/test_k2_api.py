import httpx
from fastapi.testclient import TestClient

from groundtruth import k2, telemetry
from groundtruth.api import create_app


def test_k2_partial_inventory_cached_and_metrics_live(monkeypatch, tmp_path):
    model = k2.K2_VARIANTS["0.9b"].model
    calls = []

    def get(url, *, timeout):
        calls.append(url)
        assert timeout == 1
        if url.endswith("/ps"):
            raise httpx.ConnectError("indisponible")
        return httpx.Response(200, json={"models": [{"name": model.upper(), "digest": "fictif"}]},
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(k2, "monotonic", lambda: 1)
    k2._inventory.cache_clear()
    telemetry.TOKENS_PER_SECOND.labels(model, telemetry.PHASE_WRITE).observe(10)
    with TestClient(create_app(db=tmp_path / "db.sqlite")) as client:
        data = client.get("/k2").json()
        assert set(data) == {"schema_version", "observed_at", "ollama", "variants", "roles"}
        assert data["ollama"] == {"tags": "ok", "ps": "unavailable"}
        assert [item["id"] for item in data["variants"]] == ["0.9b"]
        tiny = next(item for item in data["variants"] if item["id"] == "0.9b")
        assert tiny["installed"] is True and tiny["loaded"] is None and tiny["digest"] == "fictif"
        assert tiny["throughput"]["write"]["samples"] >= 1
        assert set(data["roles"]) == set(k2.K2_BUDGETS) - {"target"}
        assert client.get("/k2").status_code == 200 and len(calls) == 2
        assert "groundtruth_model_tokens_per_second" in client.get("/metrics").text
        k2._inventory.cache_clear()


def test_k2_unavailable_without_samples(monkeypatch):
    def get(*args, **kwargs):
        raise httpx.ConnectError("indisponible")

    monkeypatch.setattr(httpx, "get", get)
    k2._inventory.cache_clear()
    response = TestClient(create_app()).get("/k2")
    assert response.status_code == 200
    data = response.json()
    assert data["ollama"] == {"tags": "unavailable", "ps": "unavailable"}
    assert all(item["installed"] is None and item["loaded"] is None for item in data["variants"])
    assert telemetry.k2_throughput("fictif-absent")["write"] == {"samples": 0, "mean_tps": None}
    k2._inventory.cache_clear()
