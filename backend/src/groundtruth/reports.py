import json
import re
from html import escape


def json_report(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def markdown_text(value: str) -> str:
    # quote=False : une apostrophe reste une apostrophe (sinon « &#x27; », puis « &\#x27; » une fois échappé).
    return re.sub(r"([\\`*_{}\[\]#|!~])", r"\\\1", escape(" ".join(value.split()), quote=False))


def markdown_report(verdict: dict) -> str:
    lines = [
        f"# Verdict Groundtruth — {verdict['decision']}", "",
        f"- Référence : {verdict['baseline_pass_rate']:.1%}",
        f"- Candidate : {verdict['candidate_pass_rate']:.1%}",
        f"- Écart : {verdict['delta'] * 100:+.1f} points",
        f"- McNemar unilatéral : p = {verdict['p_value']:.6g}",
        f"- Régressions : {verdict['regressed']} ({verdict['critical_regressed']} critiques)",
        f"- Corrections : {verdict['fixed']}",
        f"- Cas instables : {verdict['flaky']}",
        f"- Latences moyennes : {verdict['baseline_latency_s']:.3f} s / "
        f"{verdict['candidate_latency_s']:.3f} s",
    ]
    lines.extend(f"- {reason}" for reason in verdict["reasons"])
    if verdict.get("error_cases"):
        lines.append(f"- Cas comparés : {verdict['compared_cases']}")
    if reviews := sum(bool(case.get("judge_review_required")) for case in verdict["cases"]):
        lines.append(f"- Revue humaine requise par la politique du juge : {reviews} cas ; le verdict n'est pas une approbation.")
    if cache := verdict.get("cache"):
        lines.append(f"- Cache Warmstart : {cache['hits']} réutilisations, {cache['misses']} absences")
    if flags := verdict.get("guardrail"):
        lines.extend(["", "## Garde-fou", ""])
        lines.extend(f"- {markdown_text(flag['entry'])} — {flag['kind']}" for flag in flags)
    if summary := verdict.get("analysis_summary"):
        lines.extend(["", "## Analyse des régressions", "", markdown_text(summary)])
    lines.extend([
        "", "## Cas", "",
        "| Cas | Tâche | Critique | Référence | Candidate | Statut | Instable | Contrôles en échec et erreurs modèle |",
        "|---|---|---|---:|---:|---|---|---|",
    ])
    for case in verdict["cases"]:
        errors = case.get("errors", {})
        details = [
            f"{side}, répétition {error['repeat']} : {error['reason']}"
            for side, entries in errors.items() for error in entries
        ]
        cells = [
            case["case_id"], case["task"], "oui" if case["critical"] else "non",
            f"{case['baseline_rate']:.0%}", f"{case['candidate_rate']:.0%}", case["status"],
            "oui" if case["flaky"] else "non", ", ".join(case["failed_checks"] + details),
        ]
        lines.append("| " + " | ".join(
            cell.replace("|", r"\|").replace("\n", " ").replace("\r", " ") for cell in cells
        ) + " |")
    return "\n".join(lines) + "\n"
