"""Collecte des rapports locaux et publication de la synthèse Markdown."""
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import k2
from .reports import json_report, markdown_text

BEGIN = "<!-- k2:begin -->"
END = "<!-- k2:end -->"
UNKNOWN = "inconnu"
LEGACY_LABELS = {
    "date": "created_at", "pack": "pack", "baseline": "baseline",
    "modèle de référence": "baseline", "candidate": "candidate",
    "modèle candidat": "candidate", "durée murale": "elapsed_s",
    "répétitions": "repeats", "workers": "workers",
}


def atomic_write(path, text):
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(text.encode("utf-8"))
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=_bad_constant)
    except ValueError as exc:
        raise ValueError(f"JSON invalide dans {path}") from exc


def _bad_constant(value):
    raise ValueError(value)


def describe_target(target, filename, inventories):
    data = {"target": filename, "model": target.model or None, "digest": None, "profile": None}
    if target.provider != "stub" and k2.is_k2(target.model):
        profile = k2.target_profile(target)
        if profile.base_url not in inventories:
            inventories[profile.base_url] = k2.installed_models(profile.base_url) or {}
        tags = inventories[profile.base_url]
        data["digest"] = tags.get(profile.model.casefold(), {}).get("digest")
        data["profile"] = {**profile.settings(), "options": profile.options}
    return data


def write_metadata(path, metadata):
    atomic_write(path.with_suffix(".meta.json"), json_report({"schema_version": 1, **metadata}))


def _legacy_metadata(markdown):
    metadata = {}
    for line in markdown.splitlines():
        match = re.match(r"^(?:-\s+)?(?:\*\*)?([^:*]+):(?:\*\*)?\s*(.+)", line)
        if not match:
            continue
        label, value = match.groups()
        key = LEGACY_LABELS.get(label.strip().casefold())
        if key and (key != "candidate" or not re.fullmatch(r"[\d.,]+\s*%", value.strip())):
            metadata[key] = value.strip().strip("`")
    return metadata


def collect_reports(directory: Path) -> list[dict]:
    if not directory.is_dir():
        raise ValueError(f"Répertoire de rapports absent : {directory}")
    rows = []
    for path in sorted(directory.rglob("*.json")):
        if path.name.endswith(".meta.json"):
            metadata = read_json(path)
            if not isinstance(metadata, dict) or not path.with_name(path.name.removesuffix(".meta.json") + ".json").is_file():
                raise ValueError(f"Métadonnées orphelines ou invalides : {path}")
            continue
        payload = read_json(path)
        if not isinstance(payload, dict):
            raise ValueError(f"Rapport K2 invalide : {path}")
        relative = path.relative_to(directory).as_posix()
        if payload.get("schema_version") == 1 and "results" in payload:
            for result in payload["results"]:
                rows.append({"kind": "calibration", "path": relative, "split": payload["split"], **result})
            continue
        if not {"decision", "baseline_pass_rate", "candidate_pass_rate", "regressed",
                "baseline_latency_s", "candidate_latency_s", "cases"} <= payload.keys():
            raise ValueError(f"Verdict K2 incomplet : {path}")
        markdown_path = path.with_suffix(".md")
        markdown = markdown_path.read_bytes() if markdown_path.is_file() else b""
        companion = path.with_suffix(".meta.json")
        metadata = read_json(companion) if companion.is_file() else _legacy_metadata(markdown.decode("utf-8-sig"))
        fingerprint = hashlib.sha256(path.read_bytes() + b"\x00" + markdown).hexdigest()
        rows.append({"kind": "campaign", "path": relative, "id": metadata.get("run_id") or fingerprint,
                     "metadata": metadata, "verdict": payload})
    if not rows:
        raise ValueError(f"Aucun résultat K2 dans {directory}")
    rows.sort(key=lambda row: (row.get("metadata", {}).get("created_at") or "", row["path"]))
    seen = set()
    unique = []
    for row in rows:
        if row["kind"] == "campaign":
            if row["id"] in seen:
                continue
            seen.add(row["id"])
        unique.append(row)
    return unique


def _cell(value):
    return markdown_text(str(value if value is not None else UNKNOWN))


def _model(metadata, key):
    value = metadata.get(key)
    return (value.get("model") or value.get("target")) if isinstance(value, dict) else value


def _percent(value):
    return f"{value:.1%}" if value is not None else UNKNOWN


def _seconds(value):
    return f"{value:.3f}" if isinstance(value, (int, float)) else _cell(value)


def _line(values):
    return "| " + " | ".join(values) + " |"


def _block(rows):
    lines = [
        BEGIN, "", "## Campagnes et calibration K2", "",
        "| Rapport | Date | Pack | Référence → candidate | Répétitions / workers | Verdict | Taux | Cas régressés | Latence réf. / cand. (s) | Durée murale (s) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row["kind"] != "campaign":
            continue
        metadata, verdict = row["metadata"], row["verdict"]
        ids = [case["case_id"] for case in verdict["cases"] if case["status"] == "regressed"]
        lines.append(_line((
            _cell(row["path"]), _cell(metadata.get("created_at")), _cell(metadata.get("pack")),
            f'{_cell(_model(metadata, "baseline"))} → {_cell(_model(metadata, "candidate"))}',
            f'{_cell(metadata.get("repeats"))} / {_cell(metadata.get("workers"))}',
            _cell(verdict["decision"]),
            f'{_percent(verdict["baseline_pass_rate"])} → {_percent(verdict["candidate_pass_rate"])}',
            f'{verdict["regressed"]} ({_cell(", ".join(ids) or "aucun")})',
            f'{_seconds(verdict["baseline_latency_s"])} / {_seconds(verdict["candidate_latency_s"])}',
            _seconds(metadata.get("elapsed_s")),
        )))
    lines.extend(["", "| Rapport | Rôle | Variante | Partition | Mode | VP / FP / FN / VN | Précision | Rappel | p95 (s) | État |",
                  "|---|---|---|---|---|---|---|---|---|---|"])
    for row in rows:
        if row["kind"] != "calibration":
            continue
        for mode, counts in sorted((row["modes"] or {UNKNOWN: {}}).items()):
            lines.append(_line((
                _cell(row["path"]), _cell(row["role"]), _cell(row["variant"]), _cell(row["split"]),
                _cell(mode), " / ".join(_cell(counts.get(key)) for key in ("tp", "fp", "fn", "tn")),
                _percent(counts.get("precision")), _percent(counts.get("recall")),
                _seconds(row["latency_s"]["p95"]), _cell(row["status"]),
            )))
    return "\n".join([*lines, "", END])


def update_benchmarks(path: Path, rows: list[dict]) -> bool:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    block = _block(rows).replace("\n", newline)
    markers = text.count(BEGIN), text.count(END)
    if markers == (0, 0):
        updated = text + (newline if text.endswith(newline) else newline * 2) + block + newline
    elif markers == (1, 1) and text.index(BEGIN) < text.index(END):
        start, stop = text.index(BEGIN), text.index(END) + len(END)
        updated = text[:start] + block + text[stop:]
    else:
        raise ValueError("Marqueurs de synthèse K2 invalides")
    if updated == text:
        return False
    atomic_write(path, updated)
    return True
