"""Exporte les données publiques de la démonstration depuis la production locale."""

import argparse
from datetime import datetime, timezone
from http.client import HTTPSConnection
import json
from pathlib import Path
import re
import socket
import ssl
import tempfile
from urllib.parse import quote


HOST = "api.groundtruth.localhost"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend/src/lib/demo-snapshot.json"
EVIDENCE_DIR = ROOT / "frontend/public/demo"
SENSITIVE_KEY = re.compile(
    r"(?:^|_)(?:password|secret|token|api_key|authorization|headers|email|url|uri|local_path)(?:$|_)",
    re.IGNORECASE,
)
SENSITIVE_TEXT = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.)[^\s<>\"']+"
    r"|[\w.+%-]+@[\w.-]+\.[a-z]{2,}"
    r"|(?<!\w)(?:0[1-9]|\+33[ .-]?[1-9])(?:[ .-]?\d{2}){4}\b"
    r"|(?:[a-z]:[\\/]|\\\\|/(?:app|data|home|root|tmp|Users|var|workspace)/)[^\s<>\"']+"
    r"|\b(?:localhost|[\w.-]+\.(?:localhost|internal|local)|127\.0\.0\.1)(?::\d+)?\b"
    r"|\bBearer\s+[\w.~-]+",
    re.IGNORECASE,
)


def sanitize(value, token):
    if isinstance(value, dict):
        return {
            sanitize(key, token): sanitize(item, token)
            for key, item in value.items()
            if not SENSITIVE_KEY.search(key)
        }
    if isinstance(value, list):
        return [sanitize(item, token) for item in value]
    if isinstance(value, str):
        if token:
            value = value.replace(token, "[masqué]")
        return SENSITIVE_TEXT.sub("[masqué]", value)
    return value


class Production(HTTPSConnection):
    def __init__(self, ca_file, token):
        self.tls = ssl.create_default_context(cafile=ca_file)
        super().__init__(HOST, 8443, context=self.tls, timeout=15)
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    def connect(self):
        # Windows ne résout pas toujours les sous-domaines de localhost.
        with socket.create_connection(("127.0.0.1", self.port), self.timeout) as connection:
            self.sock = self.tls.wrap_socket(connection, server_hostname=HOST)
            # wrap_socket transfère le descripteur à la socket TLS.

    def get(self, path, *, optional=False, markdown=False):
        self.request("GET", path, headers=self.headers)
        response = self.getresponse()
        body = response.read()
        if optional and response.status == 404:
            return None
        if response.status != 200:
            raise RuntimeError(f"GET {path} : HTTP {response.status}")
        return body.decode("utf-8") if markdown else json.loads(body)


def collect(api, limit):
    summaries = api.get(f"/runs?limit={limit}")
    runs = [api.get(f"/runs/{quote(run['id'], safe='')}") for run in summaries]
    featured = next((run for run in runs if run["id"].startswith("9fc2e78c")), None)
    if not featured or featured["pack"] != "support-rag" or (featured.get("verdict") or {}).get("decision") != "BLOCK":
        raise RuntimeError("La campagne BLOCK support-rag du 4 décembre est absente.")
    if not any((run.get("verdict") or {}).get("decision") == "PASS" for run in runs):
        raise RuntimeError("Aucune campagne PASS dans la sélection.")
    reports = {}
    for run in runs:
        if not run.get("verdict"):
            continue
        path = f"/runs/{quote(run['id'], safe='')}"
        analysis = api.get(f"{path}/analysis", optional=True)
        if analysis is not None:
            run["verdict"]["analysis"] = analysis
        reports[run["id"]] = api.get(f"{path}/report.md", markdown=True)
    packs = api.get("/packs")
    pack_paths = {pack["id"]: f"/packs/{quote(pack['id'], safe='')}" for pack in packs}
    benchmarks = api.get("/benchmarks")
    k2 = api.get("/k2")
    orchestration = api.get("/orchestration/status")
    return {
        "schema_version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "featured_run_id": featured["id"],
        "run_details": runs,
        "reports": reports,
        "pack_summaries": packs,
        "pack_details": {key: api.get(path) for key, path in pack_paths.items()},
        "proposals": {key: api.get(f"{path}/proposals") for key, path in pack_paths.items()},
        "targets": api.get("/targets"),
        "review_queue": api.get("/reviews/queue"),
        "reviews": api.get("/reviews"),
        "benchmarks": benchmarks,
        "benchmark_details": [api.get(f"/benchmarks/{quote(row['id'], safe='')}") for row in benchmarks],
        "k2": k2,
        "orchestration": orchestration,
    }


def write_atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as temporary:
        draft = Path(temporary.name)
    try:
        draft.write_text(content, encoding="utf-8")
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)


def export_evidence(directory, token):
    architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    audit = architecture.split("### Synthèse vérifiée", 1)[1].split("Le détail par chantier", 1)[0]
    documents = {
        "AUDIT.txt": "Synthèse vérifiée" + audit.rstrip() + "\n",
        "BENCHMARKS.txt": (ROOT / "docs/BENCHMARKS.md").read_text(encoding="utf-8"),
        "N8N.txt": (ROOT / "infra/n8n/PRODUCTION.md").read_text(encoding="utf-8"),
    }
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in documents.items():
        write_atomic(directory / name, sanitize(content, token))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ca-file", required=True, help="Certificat racine de Caddy (PEM)")
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 101), metavar="1–100")
    args = parser.parse_args()
    secrets = Path.home() / ".groundtruth-secrets/gt-prod.env"
    token = ""
    if secrets.is_file():
        try:
            config = secrets.read_text(encoding="utf-8-sig")
        except PermissionError:
            config = ""  # Les lectures de production sont publiques par défaut.
        match = re.search(r"^[ \t]*GROUNDTRUTH_API_TOKEN[ \t]*=[ \t]*(.*)$", config, re.M)
        if match:
            token = match[1].strip().strip("\"'")
    api = Production(args.ca_file, token)
    try:
        snapshot = sanitize(collect(api, args.limit), token)
    finally:
        api.close()
    content = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    export_evidence(EVIDENCE_DIR, token)
    write_atomic(OUTPUT, content)
    print(f"Instantané exporté : {len(snapshot['run_details'])} campagnes.")


if __name__ == "__main__":
    main()
