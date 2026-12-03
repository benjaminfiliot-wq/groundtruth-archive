from pathlib import Path

import httpx
import pytest

from groundtruth import providers
from groundtruth.models import load_pack, load_target

FIXTURES = Path(__file__).parent / "fixtures"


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


@pytest.fixture
def pack():
    return load_pack(FIXTURES / "pack")


@pytest.fixture
def baseline():
    return load_target(str(FIXTURES / "baseline.yaml"))


@pytest.fixture
def candidate():
    return load_target(str(FIXTURES / "candidate.yaml"))
