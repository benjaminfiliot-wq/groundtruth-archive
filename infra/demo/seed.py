"""Alimente la démo via l'API publique, à partir de la cible stub de l'atelier."""

import json
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASELINE = "stub-v1"
PACK = "support-rag"
VARIANTS = {
    "demo-warn": "Qui peut vider la corbeille",
    "demo-block": "Combien de temps peut-on restaurer",
}


def serve():
    import uvicorn
    import yaml

    targets = Path("targets")
    for candidate, question in VARIANTS.items():
        target = yaml.safe_load((targets / f"{BASELINE}.yaml").read_text(encoding="utf-8"))
        target["name"] = candidate
        rules = target["stub_rules"]["support_documentaire"]
        matching = [rule for rule in rules if any(text.startswith(question) for text in rule["if_any"])]
        if len(matching) != 1:
            raise ValueError(f"{candidate}: attendu une règle stub à retirer")
        rules.remove(matching[0])
        (targets / f"{candidate}.yaml").write_text(
            yaml.safe_dump(target, allow_unicode=True), encoding="utf-8",
        )
    uvicorn.run("groundtruth.api:app", host="0.0.0.0", port=8000)


def seed(base_url):
    def request(path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        with urlopen(Request(base_url + path, data=body, headers={"Content-Type": "application/json"}),
                     timeout=5) as response:
            return json.load(response)

    def wait(path):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            item = request(path)
            if item["status"] == "done":
                return item
            if item["status"] == "error":
                raise RuntimeError(f"Échec de la graine : {path}")
            time.sleep(0.25)
        raise TimeoutError(path)

    runs = {}
    for candidate, decision in zip((BASELINE, *VARIANTS), ("PASS", "WARN", "BLOCK"), strict=True):
        queued = request("/runs", {
            "pack": PACK, "baseline": BASELINE, "candidate": candidate,
            "repeats": 1, "request_id": f"groundtruth-demo-v1-{decision.lower()}",
        })
        run = wait(f"/runs/{queued['id']}")
        if run["verdict"]["decision"] != decision:
            raise RuntimeError(f"Verdict de démo inattendu pour {candidate}: {run['verdict']['decision']}")
        runs[decision] = run["id"]
        print(f"{decision}: {candidate}", flush=True)

    warn = runs["WARN"]
    if not any(row["run_id"] == warn and row["case_id"] == "corbeille" for row in request("/reviews")):
        request("/reviews", {
            "run_id": warn, "case_id": "corbeille", "label": "ko",
            "note": "Exemple fictif : la documentation précise le rôle Gestionnaire.",
        })

    previous = next((row for row in request("/benchmarks") if row["pack"] == PACK
                     and row["target"] == BASELINE and row["status"] != "error"), None)
    benchmark = previous or request("/benchmarks", {"pack": PACK, "target": BASELINE, "repeats": 1})
    wait(f"/benchmarks/{benchmark['id']}")
    print("Revue et banc disponibles.", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve()
    else:
        seed(sys.argv[2])
