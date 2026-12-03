import os
from pathlib import Path
from time import monotonic, sleep

import httpx
import pytest

from groundtruth import providers
from groundtruth.models import load_pack, load_target

FIXTURES = Path(__file__).parent / "fixtures"


def eventually(probe, timeout=5):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if result := probe():
            return result
        sleep(0.02)
    pytest.fail("État attendu non atteint")


def finished_run(client, run_id):
    def probe():
        run = client.get(f"/runs/{run_id}").json()
        return run if run["status"] in {"done", "error", "failed"} else None

    return eventually(probe)


def pytest_collection_modifyitems(config, items):
    """Le test qui appelle vraiment K2 ne part que sur demande (-m ollama ou GROUNDTRUTH_TEST_OLLAMA=1) :
    un `pytest` nu ne doit pas occuper Ollama pendant une campagne."""
    markexpr = config.getoption("markexpr") or ""
    if os.getenv("GROUNDTRUTH_TEST_OLLAMA") == "1" or ("ollama" in markexpr and "not ollama" not in markexpr):
        return
    skip = pytest.mark.skip(reason="appel réel de K2 : lancer avec -m ollama")
    for item in items:
        if item.get_closest_marker("ollama"):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def offline(monkeypatch, request, tmp_path):
    if request.node.get_closest_marker("ollama"):
        return

    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("Ollama fictivement indisponible")

    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.setattr(httpx, "post", unavailable)
    monkeypatch.setenv("GROUNDTRUTH_DB", str(tmp_path / "groundtruth.db"))
    monkeypatch.delenv("GROUNDTRUTH_WEBHOOKS", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_QDRANT_URL", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_DATABASE_URL", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_VECTOR_BACKEND", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_RERANKER", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_API_TOKEN", raising=False)


@pytest.fixture
def pack():
    return load_pack(FIXTURES / "pack")


@pytest.fixture
def baseline():
    return load_target(str(FIXTURES / "baseline.yaml"))


@pytest.fixture
def candidate():
    return load_target(str(FIXTURES / "candidate.yaml"))
