import json

from groundtruth import k2, providers
from groundtruth.cli import main
from groundtruth.k2_reports import collect_reports, update_benchmarks
from groundtruth.reports import markdown_text


def test_campaign_collection_is_idempotent(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    benchmark = tmp_path / "BENCHMARKS.md"
    benchmark.write_bytes(b"# Texte manuel\r\n")
    verdict = {
        "decision": "BLOCK", "baseline_pass_rate": 1, "candidate_pass_rate": 0.5,
        "regressed": 1, "baseline_latency_s": 1, "candidate_latency_s": 2,
        "cases": [{"case_id": "fictif", "status": "regressed"}],
    }
    for name in ("ancien", "copie", "nouveau"):
        (reports / f"{name}.json").write_text(json.dumps(verdict), encoding="utf-8")
    for name in ("ancien", "copie"):
        (reports / f"{name}.md").write_text("- Pack : atelier\n- Candidate : 50 %\n", encoding="utf-8")
    (reports / "nouveau.meta.json").write_text(json.dumps({
        "schema_version": 1, "run_id": "unique", "created_at": "2026-12-03",
        "pack": "test", "baseline": {"model": "modele-reference"}, "candidate": {"model": "modele-candidat"},
    }), encoding="utf-8")
    rows = collect_reports(reports)
    assert len(rows) == 2 and rows[0]["metadata"] == {"pack": "atelier"}
    assert update_benchmarks(benchmark, rows)
    first = benchmark.read_bytes()
    assert first.startswith(b"# Texte manuel\r\n")
    assert b"modele-reference" in first and b"fictif" in first
    assert not update_benchmarks(benchmark, rows)
    assert benchmark.read_bytes() == first


def test_bad_input_never_rewrites_markdown(tmp_path):
    benchmark = tmp_path / "B.md"
    benchmark.write_text("Manuel\n<!-- k2:begin -->\n", encoding="utf-8")
    original = benchmark.read_bytes()
    reports = tmp_path / "r"
    reports.mkdir()
    (reports / "broken.json").write_text("{", encoding="utf-8")
    args = ["k2", "summarize", "--reports", str(reports), "--benchmarks", str(benchmark)]
    assert main(args) == 2
    assert benchmark.read_bytes() == original
    (reports / "broken.json").write_text(json.dumps({
        "decision": "PASS", "baseline_pass_rate": 1, "candidate_pass_rate": 1,
        "regressed": 0, "baseline_latency_s": 1, "candidate_latency_s": 1, "cases": [],
    }), encoding="utf-8")
    assert main(args) == 2
    assert benchmark.read_bytes() == original


def test_compare_emits_companion_then_cli_summarizes(monkeypatch, tmp_path):
    from conftest import FIXTURES

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GROUNDTRUTH_AGENTS", "off")
    path = tmp_path / "cible.yaml"
    model = k2.K2_VARIANTS["0.9b"].model
    path.write_text(f"name: test\nprovider: ollama\nmodel: {model}\n", encoding="utf-8")
    monkeypatch.setattr(providers, "generate", lambda *_args: '{"active":true}')
    inventories = []

    def installed(base_url):
        inventories.append(base_url)
        return {model.casefold(): {"digest": "empreinte-fictive"}}

    monkeypatch.setattr(k2, "installed_models", installed)
    reports = tmp_path / "reports" / "k2"
    reports.mkdir(parents=True)
    output = reports / "comparaison.json"
    assert main(["compare", "--pack", str(FIXTURES / "pack"), "--baseline", str(path),
                 "--candidate", str(path), "--repeats", "1", "--workers", "1",
                 "--no-cache", "--json", str(output)]) == 0
    metadata = json.loads(output.with_suffix(".meta.json").read_text(encoding="utf-8"))
    assert len(inventories) == 1
    assert metadata["baseline"]["digest"] == "empreinte-fictive"
    assert metadata["candidate"]["profile"]["max_output_tokens"] == 512
    benchmarks = tmp_path / "BENCHMARKS.md"
    benchmarks.write_text("# Mesures\n", encoding="utf-8")
    assert main(["k2", "summarize", "--reports", str(reports), "--benchmarks", str(benchmarks)]) == 0
    assert markdown_text(model) in benchmarks.read_text(encoding="utf-8")
