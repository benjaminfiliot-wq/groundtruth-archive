"""API de démonstration isolée, avec des cibles fictives et une simulation HTTP d’Ollama."""

import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from groundtruth.api import create_app
from groundtruth.k2 import K2_BUDGETS

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "backend" / "tests" / "fixtures"
MODEL = "ifm/k2-horizon:0.9b"
URL = "http://127.0.0.1:8119"


def main():
    os.environ.update(
        OLLAMA_BASE_URL=URL,
        GROUNDTRUTH_WEBHOOKS="",
        GROUNDTRUTH_API_TOKEN="",
        OTEL_EXPORTER_OTLP_ENDPOINT="",
    )
    for role in K2_BUDGETS:
        if role != "target":
            os.environ[f"GROUNDTRUTH_K2_{role.upper()}_MODEL"] = MODEL
    with TemporaryDirectory(prefix="groundtruth-suivi-") as directory:
        root = Path(directory)
        shutil.copytree(FIXTURES / "pack", root / "packs" / "fictif")
        targets = root / "targets"
        targets.mkdir()
        for filename in ("baseline.yaml", "candidate.yaml"):
            shutil.copyfile(FIXTURES / filename, targets / filename)
        (targets / "simulation.yaml").write_text(
            f"name: K2 simulé\nprovider: ollama\nmodel: {MODEL}\n"
            f"base_url: {URL}\nsystem_prompt: Signale les voyants.\n",
            encoding="utf-8",
        )
        app = create_app(root, root / "demo.sqlite")

        @app.get("/api/tags")
        def tags():
            return {"models": [{"name": MODEL}]}

        @app.post("/api/chat")
        def chat(body: dict):
            active = "cobalt" in body["messages"][-1]["content"]
            return {
                "message": {"content": '{"active": true}' if active else '{"active": false}'},
                "prompt_eval_count": 8, "prompt_eval_duration": 200_000_000,
                "eval_count": 3, "eval_duration": 150_000_000,
            }

        @app.post("/api/embed")
        def embed(body: dict):
            return {"embeddings": [[1.0, 0.0] for _ in body["input"]]}

        uvicorn.run(app, host="127.0.0.1", port=8119)


if __name__ == "__main__":
    main()
