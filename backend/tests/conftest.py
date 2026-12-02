from pathlib import Path

import pytest

from groundtruth import providers
from groundtruth.models import load_pack, load_target

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(providers, "ollama_available", lambda: False)
    monkeypatch.delenv("GROUNDTRUTH_WEBHOOKS", raising=False)


@pytest.fixture
def pack():
    return load_pack(FIXTURES / "pack")


@pytest.fixture
def baseline():
    return load_target(str(FIXTURES / "baseline.yaml"))


@pytest.fixture
def candidate():
    return load_target(str(FIXTURES / "candidate.yaml"))
