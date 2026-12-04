"""Compte les traces reçues par Langfuse via son API publique (nombre, modèles, durées, jetons).

Les clés viennent de l'environnement, jamais d'un fichier du dépôt :
  LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, et facultativement LANGFUSE_URL (défaut http://127.0.0.1:3010).
Usage : python scripts/preuve_traces_langfuse.py [--model ifm/k2-horizon:0.9b]
Sortie : une ligne par couple (nom, modèle), puis nombre d'appels et durées en secondes du modèle demandé.
Code de sortie 1 si aucune observation du modèle demandé n'est trouvée.
"""

import argparse
import base64
import json
import os
import statistics
import sys
import urllib.request
from collections import Counter


def get(base: str, auth: str, path: str) -> dict:
    request = urllib.request.Request(base + path, headers={"Authorization": auth})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def pages(base: str, auth: str, path: str) -> tuple[list[dict], int]:
    """Toutes les pages d'une liste de l'API publique ; renvoie aussi `totalItems` annoncé."""
    items, page = [], 1
    while True:
        data = get(base, auth, f"{path}?limit=100&page={page}")
        items += data["data"]
        if page >= data["meta"]["totalPages"]:
            return items, data["meta"]["totalItems"]
        page += 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="ifm/k2-horizon:0.9b")
    args = parser.parse_args()
    try:
        credentials = f"{os.environ['LANGFUSE_PUBLIC_KEY']}:{os.environ['LANGFUSE_SECRET_KEY']}"
    except KeyError as missing:
        print(f"Variable d'environnement absente : {missing}", file=sys.stderr)
        return 2
    base = os.environ.get("LANGFUSE_URL", "http://127.0.0.1:3010").rstrip("/") + "/api/public"
    auth = "Basic " + base64.b64encode(credentials.encode()).decode()

    traces, announced = pages(base, auth, "/traces")
    observations, _ = pages(base, auth, "/observations")
    print(f"traces : {announced} annoncées, {len(traces)} lues ; observations : {len(observations)}")
    for (name, model), count in sorted(Counter((o["name"], o.get("model")) for o in observations).items()):
        print(f"  {count:3d} x {name} (modèle {model})")
    calls = [o for o in observations if o.get("model") == args.model]
    durations = sorted(o["latency"] for o in calls if o.get("latency") is not None)
    print(f"appels {args.model} : {len(calls)}")
    if durations:
        print(
            "durée par appel (s) : min %.2f, médiane %.2f, moyenne %.2f, max %.2f, total %.1f"
            % (durations[0], statistics.median(durations), statistics.mean(durations),
               durations[-1], sum(durations))
        )
        tokens = [(o.get("usage") or {}) for o in calls]
        print("jetons : %d lus, %d écrits" % (
            sum(u.get("input") or 0 for u in tokens), sum(u.get("output") or 0 for u in tokens)))
    return 0 if calls else 1


if __name__ == "__main__":
    sys.exit(main())
