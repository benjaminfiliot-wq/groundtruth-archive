"""Pré-juge Qwen3 (profil livré, rôle judge) sur le jeu de sélection : une étiquette (ou une abstention) par cas.

Demande des embeddings à Ollama (créneau exclusif). Usage :
  GROUNDTRUTH_EMBED_GUARD_PROFILE=packaged uv run --project backend --python 3.12 python scripts/juge85_prejuge.py OUT.json
"""
import json
import sys
from pathlib import Path

from groundtruth import embed_guard, k2_eval

rows = [json.loads(line) for line in (k2_eval.DATA / "judge-selection.jsonl").read_bytes().splitlines() if line.strip()]
labels = embed_guard.classify("judge", [embed_guard.judge_text(r["input"], r["output"]) for r in rows])
Path(sys.argv[1]).write_text(json.dumps({"model": embed_guard.model_name(), "labels": dict(
    zip((r["id"] for r in rows), labels, strict=True))}, ensure_ascii=False, indent=1), encoding="utf-8")
print({label: labels.count(label) for label in set(labels)})
