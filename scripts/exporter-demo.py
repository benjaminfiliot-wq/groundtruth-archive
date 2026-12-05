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



HOST = "api.groundtruth.localhost"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend/src/lib/demo-snapshot.json"
EVIDENCE_DIR = ROOT / "frontend/public/demo"
BLOCK_ID = "9fc2e78c9399463ba7fc8d578b7e8ffb"
PASS_ID = "feccb44e641146fe879c3f7fcd4aa8a7"
RUNS = {BLOCK_ID: ("support-rag", "BLOCK"), PASS_ID: ("artisans-btp", "PASS")}
PACKS = ("artisans-btp", "clinique-esthetique", "industrie-logistique", "support-rag")
TARGETS = ("targets/k2-v1-09b.yaml", "targets/k2-v2-09b.yaml", "targets/stub-v1.yaml")
EVIDENCE_NAMES = ("AUDIT.txt", "BENCHMARKS.txt", "N8N.txt")
SENSITIVE_TEXT = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.)[^\s<>\"']+"
    r"|[\w.+%-]+@[\w.-]+\.[a-z]{2,}"
    r"|(?<!\w)(?:0[1-9]|\+33[ .-]?[1-9])(?:[ .-]?\d{2}){4}\b"
    r"|(?:[a-z]:[\\/]|\\\\|/(?:app|data|home|root|tmp|Users|var|workspace)/)[^\s<>\"']+"
    r"|\b(?:localhost|[\w.-]+\.(?:localhost|internal|local)|127\.0\.0\.1)(?::\d+)?\b"
    r"|\bBearer\s+[\w.~-]+"
    r"|\b(?:gh[pousr]_|github_pat_|sk-(?:proj-)?)[\w-]{16,}"
    r"|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    re.IGNORECASE,
)


def fields(names, kind=str):
    return dict.fromkeys(names.split(), kind)


NUMBER = (float, int)

CASE = {
    **fields("case_id task status sample_output baseline_output candidate_output"),
    **fields("critical flaky", bool), **fields("baseline_rate candidate_rate", NUMBER),
    "failed_checks": [str],
    "errors": {side: [{"repeat": int, "reason": str}] for side in ("baseline", "candidate")},
}
VERDICT = {
    **fields("decision analysis_summary"), "reasons": [str], "cases": [CASE],
    **fields("baseline_pass_rate candidate_pass_rate delta p_value baseline_latency_s candidate_latency_s", NUMBER),
    **fields("regressed fixed critical_regressed flaky error_cases compared_cases", int),
    "cache": fields("hits misses", int), "guardrail": [fields("phase entry kind")],
    "analysis": {"clusters": [{**fields("explanation suggested_fix"), "cases": [str], "diff_lines": [str]}]},
}
RUN = {**fields("id status created_at finished_at pack baseline candidate trigger"), "verdict": VERDICT}
PACK_SUMMARY = {**fields("id name language"), **fields("tasks cases", int)}
PACK = {
    **fields("id name language description"),
    "tasks": [{**fields("id system description output"), "checks": [{"type": str}]}],
    "cases": [{**fields("id task input"), "critical": bool, "checks": [{"type": str}]}],
    "thresholds": {**fields("min_case_pass_rate max_pass_rate_drop alpha judge_min_score", NUMBER),
                   "block_on_critical": bool},
}
ROLE = {
    **fields("variant transport reasoning_effort status"), "think": (str, bool),
    **fields("num_ctx max_output_tokens timeout_s threshold", NUMBER),
}
K2 = {
    "schema_version": int, "observed_at": str, "ollama": fields("tags ps"),
    "variants": [{**fields("id model digest"), **fields("installed loaded", bool),
                  "loaded_num_ctx": int, "reference_write_tps": NUMBER,
                  "throughput": {side: {"samples": int, "mean_tps": NUMBER} for side in ("read", "write")}}],
    "roles": fields("analyst designer guardrail judge ragas reranker", ROLE),
}
ORCHESTRATION = {
    "api": str, "ollama": bool, "queue": fields("queued running", int), "reviews_pending": int,
    "last_run": fields("id decision finished_at"),
}


def project(value, schema):
    if value is None:
        return None
    if isinstance(schema, dict) and isinstance(value, dict):
        return {key: project(value[key], rule) for key, rule in schema.items() if key in value}
    if isinstance(schema, list) and isinstance(value, list):
        return [project(item, schema[0]) for item in value]
    if isinstance(schema, (type, tuple)) and type(value) in (schema if isinstance(schema, tuple) else (schema,)):
        return SENSITIVE_TEXT.sub("[masqué]", value) if isinstance(value, str) else value
    raise ValueError("Type inattendu dans un champ public de l’instantané.")


def select(rows, key, identifiers, schema):
    selected = {row[key]: row for row in rows if row.get(key) in identifiers}
    if selected.keys() != set(identifiers):
        raise ValueError("Une entrée attendue pour l’instantané est absente.")
    return [project(selected[identifier], schema) for identifier in identifiers]


def project_snapshot(source):
    runs = select(source["run_details"], "id", RUNS, RUN)
    for run in runs:
        if (run["pack"], (run.get("verdict") or {}).get("decision")) != RUNS[run["id"]] or run["status"] != "done":
            raise ValueError("Une campagne sélectionnée ne correspond pas au verdict public attendu.")
    review_queue = []
    cases = {case["case_id"]: case for case in runs[0]["verdict"]["cases"]}
    for identifier in ("archive", "hors-ligne"):
        case = cases[identifier]
        if not case.get("critical") or case["status"] != "regressed":
            raise ValueError("Un cas critique attendu est absent du BLOCK public.")
        review_queue.append({"run_id": BLOCK_ID, "reason": "regressed", **{
            key: case[key] for key in ("case_id", "task", "baseline_output", "candidate_output")
        }})
    orchestration = project(source["orchestration"], ORCHESTRATION)
    if orchestration.get("last_run") and orchestration["last_run"].get("id") not in RUNS:
        orchestration["last_run"] = None
    orchestration["reviews_pending"] = len(review_queue)
    packs = {key: project(source["pack_details"][key], PACK) for key in PACKS}
    if any(pack.get("id") != key for key, pack in packs.items()):
        raise ValueError("Un détail de pack ne correspond pas au pack public demandé.")
    reports = {key: project(source["reports"][key], str) for key in RUNS}
    if not all(report and report.strip() for report in reports.values()):
        raise ValueError("Un rapport public est vide.")
    k2 = project(source["k2"], K2)
    k2["variants"] = select(k2["variants"], "id", ("0.9b",), K2["variants"][0])
    return {
        "schema_version": 1,
        "exported_at": project(source["exported_at"], str),
        "featured_run_id": BLOCK_ID,
        "run_details": runs,
        "reports": reports,
        "pack_summaries": select(source["pack_summaries"], "id", PACKS, PACK_SUMMARY),
        "pack_details": packs,
        "proposals": {key: [] for key in PACKS},
        "targets": select(source["targets"], "file", TARGETS, fields("file name provider model")),
        "review_queue": review_queue,
        "reviews": [], "benchmarks": [], "benchmark_details": [],
        "k2": k2,
        "orchestration": orchestration,
    }


class Production(HTTPSConnection):
    def __init__(self, ca_file):
        self.tls = ssl.create_default_context(cafile=ca_file)
        super().__init__(HOST, 8443, context=self.tls, timeout=15)

    def connect(self):
        # Windows ne résout pas toujours les sous-domaines de localhost.
        with socket.create_connection(("127.0.0.1", self.port), self.timeout) as connection:
            self.sock = self.tls.wrap_socket(connection, server_hostname=HOST)
            # wrap_socket transfère le descripteur à la socket TLS.

    def get(self, path, *, optional=False, markdown=False):
        self.request("GET", path)
        response = self.getresponse()
        body = response.read()
        if optional and response.status == 404:
            return None
        if response.status != 200:
            raise RuntimeError(f"GET {path} : HTTP {response.status}")
        return body.decode("utf-8") if markdown else json.loads(body)


def collect(api):
    runs = []
    reports = {}
    for identifier in RUNS:
        path = f"/runs/{identifier}"
        run = api.get(path)
        if run["id"] != identifier or not run.get("verdict"):
            raise ValueError("La campagne demandée n’a pas été renvoyée avec un verdict.")
        analysis = api.get(f"{path}/analysis", optional=True)
        if analysis is not None:
            run["verdict"]["analysis"] = analysis
        runs.append(run)
        reports[identifier] = api.get(f"{path}/report.md", markdown=True)
    return project_snapshot({
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "run_details": runs,
        "reports": reports,
        "pack_summaries": api.get("/packs"),
        "pack_details": {key: api.get(f"/packs/{key}") for key in PACKS},
        "targets": api.get("/targets"),
        "k2": api.get("/k2"),
        "orchestration": api.get("/orchestration/status"),
    })


def write_atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as temporary:
        draft = Path(temporary.name)
    try:
        draft.write_text(content, encoding="utf-8")
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)


def check_public_artifacts():
    snapshot = json.loads(OUTPUT.read_text(encoding="utf-8"))
    if snapshot != project_snapshot(snapshot):
        raise ValueError("L’instantané versionné ne correspond pas à la projection publique ou contient une chaîne à masquer.")
    public = EVIDENCE_DIR.parent
    entries = {path.relative_to(public).as_posix() for path in public.rglob("*") if not path.is_dir() or path.is_symlink()}
    if entries != {"robots.txt", *(f"demo/{name}" for name in EVIDENCE_NAMES)}:
        raise ValueError("Inventaire inattendu dans le dossier public.")
    if any((public / path).is_symlink() for path in entries):
        raise ValueError("Lien symbolique inattendu dans le dossier public.")
    if (public / "robots.txt").read_text(encoding="utf-8").splitlines() != ["User-agent: *", "Disallow: /"]:
        raise ValueError("Le fichier robots.txt doit conserver le refus d’indexation.")
    for name in EVIDENCE_NAMES:
        if SENSITIVE_TEXT.search((EVIDENCE_DIR / name).read_text(encoding="utf-8")):
            raise ValueError(f"Une chaîne à masquer subsiste dans {name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ca-file", help="Certificat racine de Caddy (PEM)")
    parser.add_argument("--output-dir", type=Path, help="Nouveau dossier de revue hors du dépôt")
    parser.add_argument("--check", action="store_true", help="Contrôle hors ligne des artefacts versionnés")
    args = parser.parse_args()
    if args.check:
        if args.ca_file or args.output_dir:
            parser.error("--check s’utilise seul.")
        check_public_artifacts()
        print("Projection publique et chaînes sensibles : contrôle réussi.")
        return
    if not args.ca_file or args.output_dir is None:
        parser.error("L’export de revue requiert --ca-file et --output-dir.")
    output = args.output_dir.resolve()
    if output.is_relative_to(ROOT) or output.exists():
        parser.error("--output-dir doit être un nouveau dossier hors du dépôt.")
    api = Production(args.ca_file)
    try:
        snapshot = collect(api)
    finally:
        api.close()
    content = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    output.mkdir()
    write_atomic(output / OUTPUT.name, content)
    print(f"Document de revue généré : {len(snapshot['run_details'])} campagnes. Rien n’a été publié.")


if __name__ == "__main__":
    main()
