"""Cohérence de l'infra de la phase 3 (docs/ARCHITECTURE.md § 13.4) : profils compose, images épinglées,
Terraform, Caddy, collecteur Langfuse, sauvegarde Restic.

Aucun réseau ni Docker : on lit les fichiers du dépôt (la validation réelle est faite par la CI :
`docker compose config`, `caddy validate`, collecteur, shellcheck, test de restauration).
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
TF_LOCAL = INFRA / "terraform" / "local"

pytestmark = pytest.mark.skipif(not INFRA.is_dir(), reason="dossier infra/ absent")

PROFILES = {
    "postgres": {"postgres"},
    "qdrant": {"qdrant"},
    "langfuse": {
        "langfuse-web",
        "langfuse-worker",
        "langfuse-postgres",
        "langfuse-clickhouse",
        "langfuse-redis",
        "langfuse-minio",
        "otel-langfuse",
    },
    "ops": {"uptime-kuma", "caddy"},
    "backup": {"backup"},
}
# Variable Terraform d'un profil -> services compose dont elle reprend les versions
TF_FLAGS = {
    "postgres_enabled": "postgres",
    "qdrant_enabled": "qdrant",
    "langfuse_enabled": "langfuse",
    "ops_enabled": "ops",
    "backup_enabled": "backup",
}
TAG = re.compile(r"v?\d+\.\d+(\.\d+)*(-[A-Za-z0-9.]+)?")
DIGEST = re.compile(r"[\w./-]+(:[\w.-]+)?@sha256:[0-9a-f]{64}")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compose() -> dict:
    return yaml.safe_load(text(INFRA / "docker-compose.yml"))


def pinned(image: str) -> bool:
    """Image à version exacte (`nom:${VAR:-1.2.3}` ou `nom:1.2.3`) ou épinglée par empreinte."""
    if DIGEST.fullmatch(image):
        return True
    match = re.fullmatch(r"[\w./-]+:(?:\$\{\w+:-(?P<default>[^}]+)\}|(?P<fixed>[^$]+))", image)
    if not match:
        return False
    return bool(TAG.fullmatch(match["default"] or match["fixed"]))


def test_chaque_profil_porte_ses_services():
    services = compose()["services"]
    for profile, names in PROFILES.items():
        found = {name for name, spec in services.items() if profile in spec.get("profiles", [])}
        assert found == names, profile
    # rien de la phase 3 ne démarre sans profil
    phase3 = set().union(*PROFILES.values())
    for name in phase3:
        assert services[name].get("profiles"), f"{name} sans profil : démarrerait par défaut"


def test_images_de_la_phase_3_epinglees():
    services = compose()["services"]
    for name in set().union(*PROFILES.values()):
        spec = services[name]
        if "build" in spec:  # image locale construite depuis infra/backup
            continue
        assert pinned(spec["image"]), f"{name} : image non épinglée ({spec['image']})"
    images = re.findall(r"^\s+image:\s*(\S+)", text(INFRA / "docker-compose.yml"), re.M)
    assert not [image for image in images if image.endswith((":latest", ":stable"))]


def test_dockerfile_de_sauvegarde_epingle_ses_bases():
    dockerfile = text(INFRA / "backup" / "Dockerfile")
    for base in re.findall(r"^FROM\s+(\S+)", dockerfile, re.M):
        assert pinned(base), f"image de base non épinglée : {base}"


def test_ports_publies_sur_la_boucle_locale():
    services = compose()["services"]
    for name in set().union(*PROFILES.values()):
        for port in services[name].get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} : {port}"


def test_postgres_active_pgvector_a_l_initialisation():
    spec = compose()["services"]["postgres"]
    assert spec["image"].startswith("pgvector/pgvector:")
    assert "./postgres/init:/docker-entrypoint-initdb.d:ro" in spec["volumes"]
    sql = "\n".join(text(path) for path in (INFRA / "postgres" / "init").glob("*.sql"))
    assert re.search(r"CREATE EXTENSION IF NOT EXISTS vector\s*;", sql)


def test_langfuse_v3_avec_ses_quatre_bases():
    services = compose()["services"]
    assert services["langfuse-web"]["image"].startswith("langfuse/langfuse:${LANGFUSE_IMAGE_TAG:-3.")
    assert services["langfuse-worker"]["image"].startswith("langfuse/langfuse-worker:${LANGFUSE_IMAGE_TAG:-3.")
    assert services["langfuse-postgres"]["image"].startswith("postgres:")
    assert services["langfuse-clickhouse"]["image"].startswith("clickhouse/clickhouse-server:")
    assert services["langfuse-redis"]["image"].startswith("redis:")
    assert "minio" in services["langfuse-minio"]["image"]
    web = services["langfuse-web"]["environment"]
    # les clés du projet viennent de l'environnement, comme pour l'export OTLP
    assert web["LANGFUSE_INIT_PROJECT_PUBLIC_KEY"] == "${LANGFUSE_PUBLIC_KEY:-}"
    assert web["LANGFUSE_INIT_PROJECT_SECRET_KEY"] == "${LANGFUSE_SECRET_KEY:-}"
    # aucun secret en dur : ni sel, ni clé de chiffrement, ni secret d'authentification
    for key in ("SALT", "ENCRYPTION_KEY", "NEXTAUTH_SECRET"):
        assert re.fullmatch(r"\$\{\w+:-\}", web[key]), key


def test_langfuse_initialisation_sans_utilisateur_et_rattachement_du_compte():
    web = compose()["services"]["langfuse-web"]["environment"]
    # aucun utilisateur n'est créé par défaut : les trois variables restent vides
    for key in ("LANGFUSE_INIT_USER_EMAIL", "LANGFUSE_INIT_USER_NAME", "LANGFUSE_INIT_USER_PASSWORD"):
        assert web[key] == "${%s:-}" % key, key
    # le compte créé dans l'interface rejoint l'organisation et le projet de l'initialisation
    assert web["LANGFUSE_DEFAULT_ORG_ID"] == "${LANGFUSE_INIT_ORG_ID:-groundtruth}"
    assert web["LANGFUSE_DEFAULT_PROJECT_ID"] == "${LANGFUSE_INIT_PROJECT_ID:-groundtruth}"
    assert web["LANGFUSE_DEFAULT_ORG_ROLE"] == "${LANGFUSE_DEFAULT_ORG_ROLE:-OWNER}"
    assert web["LANGFUSE_DEFAULT_PROJECT_ROLE"] == "${LANGFUSE_DEFAULT_PROJECT_ROLE:-OWNER}"
    assert web["AUTH_DISABLE_SIGNUP"] == "${LANGFUSE_DISABLE_SIGNUP:-false}"
    worker = compose()["services"]["langfuse-worker"]["environment"]
    assert worker is web or worker == web  # même environnement (ancre YAML)


def test_surcharge_d_isolation_langfuse_donne_un_reseau_au_projet():
    override = yaml.safe_load(text(INFRA / "compose.langfuse-isolation.yml"))
    assert override["networks"]["groundtruth"]["name"] == "${COMPOSE_PROJECT_NAME:-groundtruth}_groundtruth"
    assert set(override) == {"networks"}


def test_collecteur_langfuse_lit_les_cles_dans_l_environnement():
    path = INFRA / "langfuse" / "otel-collector-langfuse.yaml"
    config = yaml.safe_load(text(path))
    exporter = config["exporters"]["otlphttp/langfuse"]
    assert "/api/public/otel" in exporter["endpoint"]
    assert exporter["auth"]["authenticator"] == "basicauth/langfuse"
    auth = config["extensions"]["basicauth/langfuse"]["client_auth"]
    assert auth == {"username": "${env:LANGFUSE_PUBLIC_KEY}", "password": "${env:LANGFUSE_SECRET_KEY}"}
    pipeline = config["service"]["pipelines"]["traces"]
    assert pipeline["exporters"] == ["otlphttp/langfuse"]
    assert config["service"]["extensions"] == ["basicauth/langfuse"]
    assert not re.search(r"[ps]k-lf-", text(path)), "clé Langfuse en dur"
    env = compose()["services"]["otel-langfuse"]["environment"]
    assert env["LANGFUSE_PUBLIC_KEY"] == "${LANGFUSE_PUBLIC_KEY:-}"
    assert env["LANGFUSE_SECRET_KEY"] == "${LANGFUSE_SECRET_KEY:-}"


def test_caddy_https_interne_devant_les_quatre_services():
    caddyfile = text(INFRA / "caddy" / "Caddyfile")
    sites = re.findall(r"^(\S+) \{$", caddyfile, re.M)
    assert len(sites) == 4  # frontend, api, grafana, status (le bloc global n'a pas de nom)
    assert len(re.findall(r"^\s+tls internal$", caddyfile, re.M)) == 4  # un par site
    for upstream in ("frontend:3000", "api:8000", "grafana:3000", "uptime-kuma:3001"):
        assert f"reverse_proxy {upstream}" in caddyfile
    services = compose()["services"]
    assert "./caddy/Caddyfile:/etc/caddy/Caddyfile:ro" in services["caddy"]["volumes"]


def test_sauvegarde_fait_pg_dump_data_restic_et_retention():
    script = text(INFRA / "backup" / "sauvegarde.sh")
    assert script.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in script
    for fragment in (
        "pg_dump",
        'cp -a "$DATA_DIR/."',
        "restic backup",
        "restic forget",
        "--keep-daily 7",
        "--keep-weekly 4",
        "--prune",
    ):
        assert fragment in script, fragment
    # dépôt et mot de passe lus dans l'environnement, jamais écrits
    assert "RESTIC_REPOSITORY" in script and "RESTIC_PASSWORD" in script
    assert not re.search(r"RESTIC_PASSWORD=\S", script)
    assert (INFRA / "backup" / "restauration.md").is_file()


def test_scripts_et_configs_en_lf():
    for path in [*INFRA.rglob("*.sh"), INFRA / "caddy" / "Caddyfile", INFRA / "backup" / "Dockerfile"]:
        assert b"\r" not in path.read_bytes(), f"{path} : fins de ligne CRLF"
    assert "*.sh text eol=lf" in text(INFRA / ".gitattributes")


def test_env_example_sans_secret():
    values = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", text(INFRA / ".env.example"), re.M))
    for key in (
        "NEXTAUTH_SECRET",
        "LANGFUSE_SALT",
        "LANGFUSE_ENCRYPTION_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "RESTIC_PASSWORD",
    ):
        assert values[key] == "", f"{key} doit rester vide dans .env.example"
    # tout ce qui est publié ou épinglé est présent
    for key in ("POSTGRES_IMAGE_TAG", "QDRANT_IMAGE_TAG", "LANGFUSE_IMAGE_TAG", "UPTIME_KUMA_IMAGE_TAG", "CADDY_IMAGE_TAG"):
        assert TAG.fullmatch(values[key]), key


def test_terraform_un_interrupteur_par_profil_a_false():
    variables = text(TF_LOCAL / "variables.tf")
    main = text(TF_LOCAL / "main.tf")
    for flag in ("observability_enabled", *TF_FLAGS):
        assert re.search(rf'variable "{flag}" \{{.*?default\s*=\s*false', variables, re.S), flag
    for flag in TF_FLAGS:
        assert f"var.{flag}" in main, f"{flag} n'est pas utilisée dans main.tf"
    # chaque conteneur de la phase 3 est conditionné par son compteur
    for resource in ("postgres", "qdrant", "langfuse_web", "langfuse_worker", "uptime_kuma", "caddy", "backup"):
        assert re.search(rf'resource "docker_container" "{resource}" \{{\s*count\s*=\s*local\.\w+_count', main), resource


def test_terraform_reprend_les_versions_de_compose():
    variables = text(TF_LOCAL / "variables.tf")
    defaults = dict(re.findall(r'variable "(\w+_image_tag)" \{.*?default\s*=\s*"([^"]+)"', variables, re.S))
    services = compose()["services"]

    def tag(service: str) -> str:
        return re.search(r":\$\{\w+:-([^}]+)\}", services[service]["image"])[1]

    expected = {
        "postgres_image_tag": tag("postgres"),
        "qdrant_image_tag": tag("qdrant"),
        "langfuse_image_tag": tag("langfuse-web"),
        "langfuse_postgres_image_tag": tag("langfuse-postgres"),
        "langfuse_clickhouse_image_tag": tag("langfuse-clickhouse"),
        "langfuse_redis_image_tag": tag("langfuse-redis"),
        "otel_collector_contrib_image_tag": tag("otel-langfuse"),
        "uptime_kuma_image_tag": tag("uptime-kuma"),
        "caddy_image_tag": tag("caddy"),
    }
    for name, value in expected.items():
        assert defaults[name] == value, name
    main = text(TF_LOCAL / "main.tf")
    minio = services["langfuse-minio"]["image"]
    assert minio in main, "l'empreinte de l'image MinIO doit être la même dans Terraform"
    # les alias réseau dont Caddy a besoin (mêmes noms que compose)
    for alias in ('"frontend"', '"api"', '"grafana"', '"uptime-kuma"'):
        assert f"aliases = [{alias}]" in main, alias


def test_terraform_sans_secret_en_dur():
    for path in TF_LOCAL.glob("*.tf*"):
        if path.is_file() and path.suffix in {".tf", ".example"}:
            assert not re.search(r"[ps]k-lf-[0-9a-f]{8,}", text(path)), path.name
    variables = text(TF_LOCAL / "variables.tf")
    for name in ("restic_password", "langfuse_secret_key", "langfuse_nextauth_secret", "langfuse_salt", "langfuse_encryption_key"):
        block = re.search(rf'variable "{name}" \{{(.*?)\n\}}', variables, re.S)[1]
        assert 'default     = ""' in block and "sensitive   = true" in block, name


@pytest.mark.skipif(
    os.name != "posix" or shutil.which("restic") is None or shutil.which("bash") is None,
    reason="restic ou bash absent : test de restauration sauté (la CI le lance dans l'image de sauvegarde)",
)
def test_restauration_sur_depot_temporaire():
    script = INFRA / "backup" / "test-restauration.sh"
    env = {key: value for key, value in os.environ.items() if not key.startswith(("RESTIC_", "GROUNDTRUTH_", "BACKUP_"))}
    result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    assert "restauration vérifiée" in result.stderr
