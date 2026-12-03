from pathlib import Path
from statistics import mean

import pytest

from groundtruth.benchmark import benchmark
from groundtruth.engine import run_campaign
from groundtruth.models import load_pack, load_target


ROOT = Path(__file__).resolve().parents[2]


def test_business_packs_have_enough_cases_with_unique_ids():
    case_ids = set()
    for pack_id in ("artisans-btp", "clinique-esthetique", "industrie-logistique"):
        pack = load_pack(ROOT / "packs" / pack_id)
        assert len(pack.cases) >= 40, pack_id
        for case in pack.cases:
            assert case.id not in case_ids, f"{pack_id}: {case.id}"
            case_ids.add(case.id)


@pytest.mark.parametrize(("pack_id", "regressions", "neutrals", "skips"), [
    ("artisans-btp", 3, 2, 2),
    ("clinique-esthetique", 2, 1, 1),
    ("industrie-logistique", 2, 1, 1),
])
def test_real_pack_with_stub(pack_id, regressions, neutrals, skips):
    pack = load_pack(ROOT / "packs" / pack_id)
    target = load_target(str(ROOT / "targets" / "stub-v1.yaml"))
    assert target.model == ""
    if pack_id == "artisans-btp":
        assert pack.mutations[0].description

    campaign = run_campaign(pack, target, repeats=3)
    assert all(case.rate == 1 for case in campaign.cases)
    result = benchmark(pack, target)
    assert set(result) == {
        "pack", "target", "created_at", "block", "block_or_warn",
        "mean_detection_time_s", "mutations",
    }
    assert result["pack"] == pack_id and result["target"] == "stub-v1"
    assert result["block_or_warn"] == {
        "precision": 1, "recall": 1, "false_positives": 0, "true_positives": regressions,
        "false_negatives": 0, "true_negatives": neutrals,
    }
    assert result["block"]["false_positives"] == 0
    assert sum(mutation["skipped"] for mutation in result["mutations"]) == skips
    timings = []
    for spec, mutation in zip(pack.mutations, result["mutations"], strict=True):
        assert mutation["id"] == spec.id
        if spec.providers is not None and target.provider not in spec.providers:
            assert mutation["skipped"] and mutation["skip_reason"]
            assert mutation["decision"] is None
            assert mutation["detection_time_s"] is None
            continue
        assert not mutation["skipped"] and mutation["skip_reason"] is None
        timings.append(mutation["detection_time_s"])
        if spec.label == "regression":
            assert mutation["decision"] in {"BLOCK", "WARN"}
            assert mutation["regressed_cases"]
        else:
            assert mutation["decision"] == "PASS"
            assert not mutation["regressed_cases"]
    assert result["mean_detection_time_s"] == mean(timings)
