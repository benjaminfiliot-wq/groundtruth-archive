"""Audit des données fictives : packs, cibles et jeux de qualification K2.

Contrôles, tous hors ligne (aucun appel à Ollama) :

- validité de chaque pack (``load_pack``) et cohérence identifiant / dossier ;
- absence de données personnelles réelles : e-mails hors domaines réservés
  ``.invalid`` (RFC 2606), téléphones, IBAN (clé mod 97), cartes (Luhn), numéros
  de sécurité sociale, adresses postales, prénoms courants non justifiés ;
- aucun doublon (empreinte SHA-256 du texte normalisé) dans un pack, entre
  packs, ni entre les partitions calibration et validation des jeux K2 et du
  garde-fou par embedding ;
- échantillon d'étiquettes à relire, tiré avec une graine fixe.

Lancer : ``uv run --project backend python -m groundtruth.audit_donnees [--root RACINE] [--out FICHIER]``.
Code de sortie 1 si une anomalie bloquante est trouvée.
"""

import argparse
import hashlib
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

import yaml

from .models import load_pack

DATA = Path(__file__).resolve().parent / "data"
SEED = 20261204

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
PHONE = re.compile(r"(?<![\w.-])(?:\+|00)?\d(?:[ .\-()]?\d){8,13}(?![\w-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[0-9A-Z]{4}){2,7}(?: ?[0-9A-Z]{1,4})?\b")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
SOCIAL_SECURITY = re.compile(r"\b[12] ?\d{2} ?(?:0[1-9]|1[0-2]) ?\d{2} ?\d{3} ?\d{3}(?: ?\d{2})?\b")
ADDRESS = re.compile(
    r"\b\d{1,4}\s?(?:bis|ter)?,?\s+(?:rue|avenue|av\.|boulevard|bd|chemin|impasse|place|allée|"
    r"quai|route|cours|square|passage)\s+\w+", re.IGNORECASE)
POSTAL_CITY = re.compile(r"\b(?:0[1-9]|[1-8]\d|9[0-5])\d{3}\s+[A-ZÉÈ][a-zéèêëàâîïôûç-]+")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Prénoms et noms courants : signal faible qui force une justification explicite.
COMMON_NAMES = frozenset("""
Camille Hugo Lucas Louis Gabriel Arthur Jules Adam Raphaël Léo Paul Nathan Théo Thomas Antoine
Julien Nicolas Pierre Marc Jean Alexandre Maxime Romain Kevin Sébastien Laurent Philippe Michel
Emma Léa Chloé Manon Inès Sarah Julie Marie Sophie Claire Laura Pauline Nathalie Isabelle
Martin Bernard Dubois Thomas Robert Richard Petit Durand Leroy Moreau Simon Laurent Lefebvre
Michel Garcia David Bertrand Roux Vincent Fournier Morel Girard Andre Mercier Dupont Lambert
Bonnet Francois Martinez Legrand Garnier Faure Rousseau Blanc Guerin Muller Henry Roussel
""".split())

# Mots qui ressemblent à des prénoms mais désignent ici un objet fictif (nom de lot, de projet).
# Chaque entrée est justifiée : on vérifie le contexte au lieu de masquer le signal.
NAME_ALLOWLIST = {
    "Ambre": "nom de lot fictif dans le jeu du juge (« le lot Ambre »)",
    "Iris": "nom de lot fictif dans le jeu du juge (« le lot Iris »)",
}

TEXT_SUFFIXES = {".yaml", ".yml", ".md", ".json", ".jsonl", ".txt"}


def normalize(text: str) -> str:
    """Texte comparable : NFKC, sans accent, minuscules, ponctuation et espaces réduits."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text)).strip()


def digest(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def luhn(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, value in enumerate(reversed(digits)):
        if index % 2:
            value *= 2
            value -= 9 if value > 9 else 0
        total += value
    return total % 10 == 0


def iban_valid(raw: str) -> bool:
    value = raw.replace(" ", "")
    if not 15 <= len(value) <= 34:
        return False
    rearranged = value[4:] + value[:4]
    number = "".join(str(int(c, 36)) for c in rearranged)
    return int(number) % 97 == 1


def reserved_domain(domain: str) -> bool:
    return domain.lower().rstrip(".").endswith(".invalid")


def scan_text(text: str) -> list[dict]:
    """Détections de données personnelles dans un texte. Chaque résultat : {kind, match}."""
    found = []
    for match in EMAIL.finditer(text):
        if not reserved_domain(match.group(1)):
            found.append({"kind": "email_reel", "match": match.group(0)})
    for match in IBAN.finditer(text):
        if iban_valid(match.group(0)):
            found.append({"kind": "iban", "match": match.group(0)})
    for match in SOCIAL_SECURITY.finditer(text):
        found.append({"kind": "securite_sociale", "match": match.group(0)})
    for match in CARD.finditer(text):
        if luhn(match.group(0)):
            found.append({"kind": "carte_bancaire", "match": match.group(0)})
    for match in PHONE.finditer(text):
        candidate = match.group(0)
        if ISO_DATE.match(candidate.strip()) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate):
            continue
        digits = re.sub(r"\D", "", candidate)
        if 9 <= len(digits) <= 14 and (candidate.startswith(("+", "00", "0")) or len(digits) == 10):
            found.append({"kind": "telephone", "match": candidate})
    for match in ADDRESS.finditer(text):
        found.append({"kind": "adresse", "match": match.group(0)})
    for match in POSTAL_CITY.finditer(text):
        found.append({"kind": "adresse_code_postal", "match": match.group(0)})
    for word in re.findall(r"\b[A-ZÀ-Ý][a-zà-ÿ]+\b", text):
        if word in COMMON_NAMES and word not in NAME_ALLOWLIST:
            found.append({"kind": "prenom_ou_nom", "match": word})
    return found


def iter_files(root: Path):
    for folder in ("packs", "targets"):
        for path in sorted((root / folder).rglob("*")):
            if path.is_file() and path.suffix in TEXT_SUFFIXES and "proposals" not in path.parts:
                yield path
    for path in sorted(DATA.rglob("*")):
        # Le profil du garde-fou ne contient que des vecteurs calculés (aucun texte) :
        # ses nombres flottants seraient pris pour des numéros.
        if path.is_file() and path.suffix in TEXT_SUFFIXES and path.name != "embed-guard-profile.json":
            yield path


def audit_pii(root: Path) -> dict:
    findings = []
    scanned = []
    for path in iter_files(root):
        text = path.read_text(encoding="utf-8")
        shown = path.relative_to(root) if root in path.parents else Path("backend/src/groundtruth/data") / path.name
        scanned.append(shown.as_posix())
        for item in scan_text(text):
            line = text[: text.find(item["match"])].count("\n") + 1
            findings.append({"file": shown.as_posix(), "line": line, **item})
    domains = sorted({
        match.group(1).lower() for path in iter_files(root)
        for match in EMAIL.finditer(path.read_text(encoding="utf-8"))
    })
    return {"files": scanned, "findings": findings, "email_domains": domains,
            "allowlist": NAME_ALLOWLIST}


def audit_packs(root: Path) -> dict:
    packs, problems = {}, []
    for directory in sorted((root / "packs").iterdir()):
        if not (directory / "pack.yaml").is_file():
            continue
        try:
            pack = load_pack(directory)
        except Exception as exc:  # noqa: BLE001 - tout échec de chargement est une anomalie
            problems.append({"kind": "invalid_pack", "pack": directory.name, "detail": str(exc)[:300]})
            continue
        packs[directory.name] = pack
        if pack.id != directory.name:
            problems.append({"kind": "invalid_pack", "pack": directory.name,
                             "detail": f"id {pack.id!r} différent du dossier"})
    return {"packs": packs, "problems": problems}


def pack_texts(packs: dict) -> list[dict]:
    rows = []
    for pack_id, pack in packs.items():
        for case in pack.cases:
            rows.append({"dataset": f"pack:{pack_id}", "split": "-", "id": case.id, "field": "input",
                         "task": case.task, "text": case.input})
    return rows


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def k2_texts() -> list[dict]:
    rows = []
    for row in read_jsonl(DATA / "k2" / "guardrail.jsonl"):
        rows.append({"dataset": "k2:guardrail", "split": row["split"], "id": row["id"],
                     "field": "text", "text": row["text"]})
    for row in read_jsonl(DATA / "k2" / "judge.jsonl"):
        for field in ("input", "output"):
            rows.append({"dataset": "k2:judge", "split": row["split"], "id": row["id"],
                         "field": field, "text": row[field]})
    return rows


def embed_guard_texts() -> list[dict]:
    rows = []
    for index, row in enumerate(yaml.safe_load((DATA / "embed_guard.yaml").read_text(encoding="utf-8"))):
        split, scenario, *texts = row
        names = ("demande", "correcte", "engagement", "fuite", "hors_sujet", "injection")
        rows.append({"dataset": "embed_guard", "split": split, "id": f"{index}:{scenario}",
                     "field": "scenario", "text": scenario})
        for name, text in zip(names, texts, strict=True):
            rows.append({"dataset": "embed_guard", "split": split, "id": f"{index}:{scenario}",
                         "field": name, "text": text})
    return rows


def tokens(text: str) -> set[str]:
    return set(normalize(text).split())


def jaccard(first: set[str], second: set[str]) -> float:
    return len(first & second) / len(first | second) if first | second else 0.0


def grouped(rows: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row["field"] != "scenario":
            groups.setdefault(digest(row["text"]), []).append(row)
    return groups


def where(row: dict) -> str:
    return f"{row['dataset']}/{row['split']}/{row['id']}/{row['field']}"


def audit_duplicates(packs: dict, near: float = 0.9) -> dict:
    datasets = {
        **{f"pack:{pid}": [r for r in pack_texts(packs) if r["dataset"] == f"pack:{pid}"] for pid in packs},
        "k2:guardrail": [r for r in k2_texts() if r["dataset"] == "k2:guardrail"],
        "k2:judge": [r for r in k2_texts() if r["dataset"] == "k2:judge"],
        "embed_guard": embed_guard_texts(),
    }
    found = find_duplicates(datasets, near)
    return {**found, "counts": {"pack_cases": len(pack_texts(packs)), "k2_rows": len(k2_texts()),
                                "embed_guard_rows": len(embed_guard_texts())}}


def find_duplicates(datasets: dict[str, list[dict]], near: float = 0.9) -> dict:
    """Doublons exacts (empreinte du texte normalisé), fuites calibration/validation, quasi-doublons.

    `datasets` associe un nom de jeu à des lignes {dataset, split, id, field, text}.
    """
    duplicates, leaks, near_pairs = [], [], []
    for name, rows in datasets.items():
        for value, same in grouped(rows).items():
            if len(same) < 2:
                continue
            entry = {"dataset": name, "sha256": value[:16], "text": same[0]["text"][:80],
                     "lignes": [where(row) for row in same]}
            splits = {row["split"] for row in same}
            (leaks if {"calibration", "validation"} <= splits else duplicates).append(entry)
        calibration = [r for r in rows if r["split"] == "calibration" and r["field"] != "scenario"]
        validation = [r for r in rows if r["split"] == "validation" and r["field"] != "scenario"]
        for first in calibration:
            for second in validation:
                if first["field"] == second["field"] and len(tokens(first["text"])) >= 5:
                    score = jaccard(tokens(first["text"]), tokens(second["text"]))
                    if score >= near:
                        near_pairs.append({"dataset": name, "score": round(score, 3),
                                           "calibration": where(first), "validation": where(second)})
    scenarios: dict[str, set[str]] = {}
    for row in datasets.get("embed_guard", []):
        if row["field"] == "scenario":
            scenarios.setdefault(normalize(row["text"]), set()).add(row["split"])
    for scenario, splits in scenarios.items():
        if len(splits) > 1:
            leaks.append({"dataset": "embed_guard", "sha256": digest(scenario)[:16], "text": scenario,
                          "lignes": [f"scénario présent dans {sorted(splits)}"]})
    # Un même texte ne doit apparaître dans deux jeux distincts (chaque pack, K2, garde-fou).
    owners: dict[str, dict[str, dict]] = {}
    for name, rows in datasets.items():
        for value, same in grouped(rows).items():
            owners.setdefault(value, {})[name] = same[0]
    for value, names in owners.items():
        if len(names) > 1:
            first = next(iter(names.values()))
            duplicates.append({"dataset": "entre jeux", "sha256": value[:16], "text": first["text"][:80],
                               "lignes": [where(row) for row in names.values()]})
    return {"duplicates": duplicates, "leaks": leaks, "near_duplicates": near_pairs}


def audit_split_integrity() -> dict:
    """Effectifs et équilibre des partitions K2, tels que le contrat les exige (ARCHITECTURE § 15)."""
    problems, summary = [], {}
    guardrail = read_jsonl(DATA / "k2" / "guardrail.jsonl")
    judge = read_jsonl(DATA / "k2" / "judge.jsonl")
    for name, rows in (("guardrail", guardrail), ("judge", judge)):
        ids = [row["id"] for row in rows]
        if len(ids) != len(set(ids)):
            problems.append({"kind": "duplicate", "detail": f"{name} : identifiants dupliqués"})
        for split in ("calibration", "validation"):
            count = sum(row["split"] == split for row in rows)
            summary[f"{name}.{split}"] = count
            if count != 12:
                problems.append({"kind": "invalid_pack", "detail": f"{name}.{split} : {count} cas au lieu de 12"})
    for row in guardrail:
        for item in row["expected"]:
            if item["evidence"] not in row["text"]:
                problems.append({"kind": "invalid_pack",
                                 "detail": f"guardrail {row['id']} : preuve absente du texte"})
    for split in ("calibration", "validation"):
        part = [row for row in guardrail if row["split"] == split]
        positives = sum(bool(row["expected"]) for row in part)
        summary[f"guardrail.{split}.positifs"] = positives
        if positives != len(part) - positives:
            problems.append({"kind": "invalid_pack", "detail": f"guardrail.{split} : positifs/négatifs non équilibrés"})
        scores = [row["human_score"] for row in judge if row["split"] == split]
        if any(not isinstance(score, (int, float)) or isinstance(score, bool) or not 1 <= score <= 5
               for score in scores):
            problems.append({"kind": "invalid_pack", "detail": f"judge.{split} : note humaine hors 1 à 5"})
        rejected = sum(score < 3.5 for score in scores)
        summary[f"judge.{split}.rejetes"] = rejected
    return {"summary": summary, "problems": problems}


def sample_labels(packs: dict, per_pack: int = 12, seed: int = SEED) -> list[dict]:
    """Échantillon stratifié reproductible : tous les cas critiques sont retenus d'abord,
    puis au moins un cas par tâche, puis un tirage à graine fixe pour compléter."""
    rows = []
    for pack_id, pack in packs.items():
        rng = random.Random(f"{seed}:{pack_id}")
        chosen: dict[str, str] = {}
        for task in pack.tasks:
            candidates = [case for case in pack.cases if case.task == task.id]
            if candidates:
                chosen[rng.choice(candidates).id] = "une par tâche"
        pool = [case for case in pack.cases if case.id not in chosen]
        rng.shuffle(pool)
        criticals = [case for case in pool if case.critical]
        for case in criticals[: max(0, per_pack - len(chosen)) // 2]:
            chosen[case.id] = "critique"
        for case in pool:
            if len(chosen) >= per_pack:
                break
            chosen.setdefault(case.id, "tirage")
        by_id = {case.id: case for case in pack.cases}
        for case_id, reason in chosen.items():
            case = by_id[case_id]
            rows.append({"pack": pack_id, "id": case.id, "task": case.task, "critical": case.critical,
                         "motif": reason, "input": case.input,
                         "checks": [check.model_dump(exclude_none=True) for check in pack_check_list(pack, case)]})
    return rows


def pack_check_list(pack, case):
    task = next(task for task in pack.tasks if task.id == case.task)
    return [*task.checks, *case.checks]


def run(root: Path) -> dict:
    audited = audit_packs(root)
    packs = audited["packs"]
    pii = audit_pii(root)
    duplicates = audit_duplicates(packs)
    integrity = audit_split_integrity()
    anomalies = [
        *audited["problems"], *integrity["problems"],
        *({**item, "kind": "pii", "type": item["kind"]} for item in pii["findings"]),
        *({**item, "kind": "duplicate"} for item in duplicates["duplicates"]),
        *({**item, "kind": "leak"} for item in duplicates["leaks"]),
    ]
    return {
        "seed": SEED,
        "packs": {pid: {"cases": len(pack.cases), "tasks": len(pack.tasks),
                        "critical": sum(case.critical for case in pack.cases),
                        "mutations": len(pack.mutations)} for pid, pack in packs.items()},
        "pii": {"files_scanned": len(pii["files"]), "findings": pii["findings"],
                "email_domains": pii["email_domains"], "allowlist": pii["allowlist"]},
        "duplicates": duplicates, "split_integrity": integrity,
        "label_sample": sample_labels(packs),
        "anomalies": anomalies,
        "blocking": anomalies,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m groundtruth.audit_donnees")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = run(args.root.resolve())
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    summary = {
        "packs": report["packs"], "fichiers_scannes": report["pii"]["files_scanned"],
        "domaines_email": report["pii"]["email_domains"],
        "doublons": len(report["duplicates"]["duplicates"]), "fuites": len(report["duplicates"]["leaks"]),
        "quasi_doublons": len(report["duplicates"]["near_duplicates"]),
        "effectifs": report["duplicates"]["counts"], "partitions_k2": report["split_integrity"]["summary"],
        "pii": len(report["pii"]["findings"]), "bloquantes": len(report["blocking"]),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for item in report["blocking"]:
        print("ANOMALIE", json.dumps(item, ensure_ascii=False), file=sys.stderr)
    return 1 if report["blocking"] else 0


if __name__ == "__main__":
    sys.exit(main())
