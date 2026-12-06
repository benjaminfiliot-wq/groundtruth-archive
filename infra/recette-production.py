"""Recette Compose isolée avec collecteur OTLP, Postgres et Restic."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import uuid


ROOT = Path(__file__).resolve().parents[1]
RECEIVER = """
import base64
import gzip
from http.server import BaseHTTPRequestHandler, HTTPServer

class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        if self.headers.get('Content-Encoding') == 'gzip':
            body = gzip.decompress(body)
        expected = 'Basic ' + base64.b64encode(b'fixture-public:fixture-secret').decode()
        valid = (
            self.path == '/api/public/otel/v1/traces'
            and self.headers.get('Authorization') == expected
            and self.headers.get('Content-Type') == 'application/x-protobuf'
            and b'groundtruth-recette-compose' in body
        )
        self.send_response(200 if valid else 400)
        self.send_header('Content-Type', 'application/x-protobuf')
        self.send_header('Content-Length', '0')
        self.end_headers()
        if valid:
            print('OTLP reçu : trace de recette, chemin et authentification vérifiés', flush=True)

HTTPServer(('0.0.0.0', 3000), Receiver).serve_forever()
"""
EMIT = """
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter()))
with provider.get_tracer('recette-compose').start_as_current_span('groundtruth-recette-compose'):
    pass
provider.shutdown()
"""
VERIFY_SNAPSHOT = """
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
restic check --read-data
restic restore latest --tag groundtruth --verify --target "$tmp"
dump="$(find "$tmp" -name groundtruth.dump -type f -print -quit)"
test -s "$dump"
pg_restore --list "$dump" > "$tmp/contenu.txt"
grep -q 'TABLE public runs ' "$tmp/contenu.txt"
echo 'Instantané du job de production restauré et catalogue PostgreSQL vérifié.'
"""


def run(*args, env=None, capture=False, check=True):
    result = subprocess.run(
        args, cwd=ROOT, env=env, check=check, text=True, encoding="utf-8",
        stdout=subprocess.PIPE if capture else None,
    )
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--frontend-image", required=True)
    parser.add_argument("--backup-image", default="groundtruth-backup:local")
    args = parser.parse_args()
    if (ROOT / "infra/.env").exists():
        parser.error("La recette exige un worktree sans infra/.env pour isoler les valeurs fictives.")

    project = "gt-reprise-" + uuid.uuid4().hex[:8]
    monitor_network = project + "-kuma"
    trace_network = project + "-traces"
    receiver = project + "-otlp"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith((
            "COMPOSE_", "GROUNDTRUTH_", "GT_", "LANGFUSE_", "POSTGRES_", "OLLAMA_", "OTEL_",
            "NEXT_PUBLIC_", "CADDY_", "KUMA_", "BACKUP_", "RESTIC_", "GRAFANA_", "QDRANT_",
        ))
    }
    env.update(
        COMPOSE_PROJECT_NAME=project, COMPOSE_PROFILES="", CADDY_HTTPS_PORT=str(port),
        KUMA_DOCKER_NETWORK=monitor_network, LANGFUSE_DOCKER_NETWORK=trace_network,
        GT_API_IMAGE=args.api_image, GT_FRONTEND_IMAGE=args.frontend_image, GT_BACKUP_IMAGE=args.backup_image,
        POSTGRES_USER="fixture", POSTGRES_PASSWORD="fixture", POSTGRES_DB="fixture",
        GROUNDTRUTH_DATABASE_URL="postgresql://fixture:fixture@postgres:5432/fixture",
        BACKUP_DATABASE_URL="postgresql://fixture:fixture@groundtruth-postgres:5432/fixture",
        GROUNDTRUTH_API_TOKEN="fixture-relais", RESTIC_PASSWORD="fixture-restic",
        LANGFUSE_PUBLIC_KEY="fixture-public", LANGFUSE_SECRET_KEY="fixture-secret",
        OLLAMA_BASE_URL="http://127.0.0.1:1", OTEL_EXPORTER_OTLP_ENDPOINT="http://otel-collector:4318",
    )
    compose = (
        "docker", "compose", "-p", project, "--env-file", "infra/.env.example",
        "-f", "infra/docker-compose.yml", "-f", "infra/compose.production.yml",
        "-f", "infra/compose.production-langfuse.yml", "--profile", "backup",
    )
    docker = ("docker",)
    services = ("api", "frontend", "postgres", "qdrant", "otel-collector", "prometheus", "grafana", "caddy")
    model = json.loads(run(*compose, "config", "--format", "json", env=env, capture=True))
    for service in services:
        assert model["services"][service]["restart"] == "unless-stopped", service
    assert model["services"]["backup"].get("restart", "no") == "no"
    assert [name for name, service in model["services"].items() if service.get("ports")] == ["caddy"]
    langfuse_model = json.loads(run(
        "docker", "compose", "-p", project, "--env-file", "infra/.env.example",
        "-f", "infra/docker-compose.yml", "-f", "infra/compose.langfuse-isolation.yml",
        "--profile", "langfuse", "config", "--format", "json", env=env, capture=True,
    ))
    lf_services = [name for name in langfuse_model["services"] if name.startswith("langfuse-") or name == "otel-langfuse"]
    assert len(lf_services) == 7
    for service in lf_services:
        assert langfuse_model["services"][service]["restart"] == "unless-stopped", service
    print(f"Projet et port jetables : {project}, {port}. Politiques Compose vérifiées.", flush=True)

    try:
        for network in (monitor_network, trace_network):
            run(*docker, "network", "create", "--internal", network, env=env)
        run(
            *docker, "run", "-d", "--name", receiver, "--network", trace_network,
            "--network-alias", "langfuse-web", "--entrypoint", "python",
            args.api_image, "-u", "-c", RECEIVER, env=env,
        )
        run(*compose, "up", "-d", "--no-build", "--wait", "--wait-timeout", "130", *services, env=env)
        initial = run(*compose, "ps", "-q", *services, env=env, capture=True).splitlines()
        assert len(initial) == len(services)
        policies = run(*docker, "inspect", "--format", "{{.HostConfig.RestartPolicy.Name}}", *initial, env=env, capture=True)
        assert policies.splitlines() == ["unless-stopped"] * len(services)
        api = run(*compose, "ps", "-q", "api", env=env, capture=True).strip()
        run(*compose, "stop", *services, env=env)
        run(*docker, "start", api, env=env)
        time.sleep(3)
        api_state = run(
            *docker, "inspect", "--format", "{{.State.Running}} {{.State.Health.Status}}", api, env=env, capture=True,
        )
        assert api_state.strip() == "true starting", api_state
        print("API démarrée avant Postgres : attente sans sortie du processus.", flush=True)
        run(*compose, "up", "-d", "--no-build", "--wait", "--wait-timeout", "130", *services, env=env)
        assert set(initial) == set(run(*compose, "ps", "-q", *services, env=env, capture=True).splitlines())
        with tempfile.TemporaryDirectory(prefix=project) as tmp:
            ca = str(Path(tmp) / "root.crt")
            run(*compose, "cp", "caddy:/data/caddy/pki/authorities/local/root.crt", ca, env=env)
            curl = "curl.exe" if os.name == "nt" else "curl"
            for name, health in [("groundtruth", "/"), ("api.groundtruth", "/health"), ("grafana.groundtruth", "/api/health")]:
                host = name + ".localhost"
                output = run(
                    curl, "-fsS", "--retry", "5", "--max-time", "8", "--cacert", ca,
                    *(["--ssl-no-revoke"] if os.name == "nt" else []),
                    "--resolve", f"{host}:{port}:127.0.0.1", "-o", os.devnull, "-w", "%{http_code}",
                    f"https://{host}:{port}{health}", env=env, capture=True,
                )
                assert output == "200", output
                print(f"HTTPS après reprise : {host}{health} {output}", flush=True)
        run(*compose, "exec", "-T", "api", "/app/.venv/bin/python", "-c", EMIT, env=env)
        for _ in range(25):
            trace = run(*docker, "logs", receiver, env=env, capture=True)
            if "OTLP reçu" in trace:
                print(trace.strip(), flush=True)
                break
            time.sleep(2)
        else:
            raise RuntimeError("Le destinataire OTLP n'a pas reçu la trace attendue.")
        collector = run(*compose, "logs", "--no-color", "otel-collector", env=env, capture=True)
        assert "Traces" in collector or "ResourceSpans" in collector
        run(*compose, "run", "--rm", "backup", env=env)
        run(*compose, "run", "--rm", "--entrypoint", "bash", "backup", "-c", VERIFY_SNAPSHOT, env=env)
        run(*compose, "run", "--rm", "--entrypoint", "/backup/test-restauration.sh", "backup", env=env)
    finally:
        run(*compose, "down", "-v", env=env, check=False)
        run(*docker, "rm", "-f", receiver, env=env, check=False)
        for network in (monitor_network, trace_network):
            run(*docker, "network", "rm", network, env=env, check=False)


if __name__ == "__main__":
    main()
