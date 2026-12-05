"""Contrôles hors réseau de la frontière de publication."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("exporter_demo", Path(__file__).with_name("exporter-demo.py"))
exporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exporter)


class ExporterTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(exporter.OUTPUT.read_text(encoding="utf-8"))

    def test_collection_does_not_read_unapproved_runs_or_private_collections(self):
        snapshot = self.snapshot
        routes = {
            "/packs": snapshot["pack_summaries"],
            "/targets": snapshot["targets"],
            "/k2": snapshot["k2"],
            "/orchestration/status": snapshot["orchestration"],
        }
        for run in snapshot["run_details"]:
            path = f"/runs/{run['id']}"
            routes[path] = run
            routes[f"{path}/analysis"] = run["verdict"]["analysis"]
            routes[f"{path}/report.md"] = snapshot["reports"][run["id"]]
        routes.update({f"/packs/{key}": value for key, value in snapshot["pack_details"].items()})

        class Api:
            def get(self, path, **kwargs):
                return deepcopy(routes[path])

        published = exporter.collect(Api())
        self.assertEqual(published["reports"], snapshot["reports"])
        self.assertEqual(published["review_queue"], snapshot["review_queue"])
        self.assertEqual(published["reviews"], [])
        self.assertEqual(published["benchmarks"], [])
        self.assertTrue(all(not batch for batch in published["proposals"].values()))

    def test_projection_blocks_nested_unknown_fields_and_sensitive_text(self):
        sentinel = "JETON_FICTIF_SANS_MOT_CLE"
        run = self.snapshot["run_details"][0]
        run["debug"] = sentinel
        case = run["verdict"]["cases"][0]
        case["diagnostic"] = {"trace": sentinel}
        case["candidate_output"] = "Contact : demo@example.invalid / +33 1 99 00 00 00"
        self.snapshot["k2"]["roles"]["target"] = {"status": sentinel}
        self.snapshot["k2"]["variants"].append({"id": "unapproved", "model": sentinel})
        self.snapshot["reports"]["unapproved"] = sentinel
        self.snapshot["pack_details"]["unapproved"] = {"name": sentinel}
        published = exporter.project_snapshot(self.snapshot)
        text = json.dumps(published, ensure_ascii=False)
        self.assertNotIn(sentinel, text)
        self.assertNotIn("unapproved", text)
        self.assertNotIn("demo@example.invalid", text)
        self.assertNotIn("+33 1 99 00 00 00", text)
        self.assertEqual(published["run_details"][0]["verdict"]["cases"][0]["candidate_output"],
                         "Contact : [masqué] / [masqué]")

    def test_allowed_text_field_cannot_carry_an_object(self):
        self.snapshot["run_details"][0]["verdict"]["cases"][0]["candidate_output"] = {"unexpected": "fictif"}
        with self.assertRaisesRegex(ValueError, "Type inattendu"):
            exporter.project_snapshot(self.snapshot)

    def test_public_artifacts_follow_projection_and_contain_no_matched_strings(self):
        exporter.check_public_artifacts()


if __name__ == "__main__":
    unittest.main()
