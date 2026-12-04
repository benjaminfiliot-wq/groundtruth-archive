"""Cohérence du suivi (docs/ARCHITECTURE.md § 12) : métriques, dashboard Grafana, compose, Terraform.

Aucun réseau ni Docker : on lit les fichiers du dépôt.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

from groundtruth import telemetry

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
OBSERVABILITY = INFRA / "observability"
DASHBOARD = OBSERVABILITY / "grafana" / "dashboards" / "groundtruth-k2-local.json"
SERVICES = {"otel-collector", "prometheus", "grafana"}
TAG = re.compile(r"v?\d+\.\d+\.\d+")

pytestmark = pytest.mark.skipif(not INFRA.is_dir(), reason="dossier infra/ absent")


def contract_metrics() -> set[str]:
    """Noms de métriques cités dans la section 12 du contrat."""
    text = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    section = text.split("## 12.", 1)[1].split("## 13.", 1)[0]
    return set(re.findall(r"groundtruth_[a-z0-9_]+", section))


def family(name: str) -> str:
    """Nom de famille Prometheus : sans suffixe d'échantillon (_bucket, _sum, _count) ni _total."""
    return re.sub(r"_(bucket|sum|count|total)$", "", name)


def dashboard() -> dict:
    return json.loads(DASHBOARD.read_text(encoding="utf-8"))


def expressions(board: dict) -> list[str]:
    return [target["expr"] for panel in board["panels"] for target in panel["targets"]]


def test_metriques_exposees_identiques_au_contrat():
    families = {metric.name for metric in telemetry.REGISTRY.collect()}
    assert {family(name) for name in contract_metrics()} == families | {
        "groundtruth_queue_runs", "groundtruth_queue_oldest_wait_seconds",
        "groundtruth_last_run_error_timestamp_seconds",
    }


def test_dashboard_utilise_uniquement_des_metriques_exposees():
    names = {name for expr in expressions(dashboard()) for name in re.findall(r"groundtruth_[a-z0-9_]+", expr)}
    # chaque famille du contrat sert à au moins un panneau, et aucune autre n'est utilisée
    assert {family(name) for name in names} == {family(name) for name in contract_metrics()}


def test_dashboard_phases_et_titre():
    board = dashboard()
    assert board["title"] == "Groundtruth - K2 local"
    text = "\n".join(expressions(board))
    assert 'phase="lecture"' in text and 'phase="ecriture"' in text
    assert "by (model, phase)" in text
    for decision in ("PASS", "WARN", "BLOCK"):
        assert decision in json.dumps(board)
    uids = {panel["datasource"]["uid"] for panel in board["panels"]}
    assert uids == {panel_target["datasource"]["uid"] for panel in board["panels"] for panel_target in panel["targets"]}


def test_provisioning_grafana_relie_dashboard_et_prometheus():
    source = yaml.safe_load((OBSERVABILITY / "grafana/provisioning/datasources/prometheus.yml").read_text(encoding="utf-8"))
    (datasource,) = source["datasources"]
    assert datasource["type"] == "prometheus"
    assert datasource["url"] == "http://prometheus:9090"
    assert {panel["datasource"]["uid"] for panel in dashboard()["panels"]} == {datasource["uid"]}
    provider = yaml.safe_load((OBSERVABILITY / "grafana/provisioning/dashboards/groundtruth.yml").read_text(encoding="utf-8"))
    assert provider["providers"][0]["options"]["path"] == "/etc/grafana/dashboards"


def test_prometheus_scrute_l_api():
    config = yaml.safe_load((OBSERVABILITY / "prometheus.yml").read_text(encoding="utf-8"))
    (job,) = config["scrape_configs"]
    assert job["metrics_path"] == "/metrics"
    assert job["static_configs"][0]["targets"] == ["api:8000"]


def test_collecteur_recoit_otlp_et_exporte_les_traces():
    config = yaml.safe_load((OBSERVABILITY / "otel-collector.yaml").read_text(encoding="utf-8"))
    assert set(config["receivers"]["otlp"]["protocols"]) == {"grpc", "http"}
    pipeline = config["service"]["pipelines"]["traces"]
    assert pipeline["receivers"] == ["otlp"]
    assert set(pipeline["exporters"]) <= set(config["exporters"])


def compose() -> dict:
    return yaml.safe_load((INFRA / "docker-compose.yml").read_text(encoding="utf-8"))


def compose_tags() -> dict[str, str]:
    tags = {}
    for name in SERVICES:
        match = re.fullmatch(r"(?P<image>[\w./-]+):\$\{(?P<var>\w+):-(?P<tag>[^}]+)\}", compose()["services"][name]["image"])
        assert match, f"{name} : image non épinglée"
        tags[match["image"]] = match["tag"]
    return tags


def test_compose_profil_observability():
    services = compose()["services"]
    for name in SERVICES:
        assert services[name]["profiles"] == ["observability"]
        for port in services[name]["ports"]:
            assert port.startswith("127.0.0.1:"), "ports publiés sur la boucle locale uniquement"
    assert set(compose()["volumes"]) >= {"prometheus-data", "grafana-data"}
    # l'API n'exporte des traces que si un point de terminaison est fourni
    assert services["api"]["environment"]["OTEL_EXPORTER_OTLP_ENDPOINT"] == "${OTEL_EXPORTER_OTLP_ENDPOINT:-}"


def test_images_epinglees_exactement():
    tags = compose_tags()
    assert set(tags) == {"otel/opentelemetry-collector", "prom/prometheus", "grafana/grafana"}
    for tag in tags.values():
        assert TAG.fullmatch(tag), f"tag non exact : {tag}"


def test_terraform_reprend_les_memes_versions_et_la_variable():
    variables = (INFRA / "terraform/local/variables.tf").read_text(encoding="utf-8")
    main = (INFRA / "terraform/local/main.tf").read_text(encoding="utf-8")
    defaults = dict(re.findall(r'variable "(\w+_image_tag)" \{.*?default\s*=\s*"([^"]+)"', variables, re.S))
    compose = compose_tags()
    assert defaults["otel_collector_image_tag"] == compose["otel/opentelemetry-collector"]
    assert defaults["prometheus_image_tag"] == compose["prom/prometheus"]
    assert defaults["grafana_image_tag"] == compose["grafana/grafana"]
    assert re.search(r'variable "observability_enabled" \{.*?default\s*=\s*false', variables, re.S)
    for resource in ("otel_collector", "prometheus", "grafana"):
        assert re.search(rf'resource "docker_container" "{resource}" \{{\s*count\s*=\s*local\.observability_count', main)
    assert 'aliases = ["api"]' in main, "Prometheus scrute api:8000 comme dans docker-compose"
