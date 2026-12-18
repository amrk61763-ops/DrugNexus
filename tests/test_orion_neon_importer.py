import json
import tempfile
import unittest
from pathlib import Path

from scripts.orion_to_neon import (
    load_cid_map,
    normalize_method_list,
    prepare_report,
    stable_key,
)


class OrionNeonImporterTests(unittest.TestCase):
    def test_stable_key_is_deterministic(self):
        self.assertEqual(stable_key("a", "b"), stable_key("a", "b"))
        self.assertNotEqual(stable_key("a", "b"), stable_key("b", "a"))

    def test_method_groups_are_normalized(self):
        self.assertEqual(
            normalize_method_list(["Computational", " experimental ", "computational"]),
            ["computational", "experimental"],
        )

    def test_exact_cid_map_and_report_preparation(self):
        report = {
            "run_id": "test-run",
            "status": "no_supporting_statements",
            "request": {"ingredient": "AMOXICILLIN", "field_key": "pharmacology"},
            "all_sources": [{
                "source_id": "doi:10.1000/test",
                "title": "Test paper",
                "doi": "10.1000/test",
                "license": {"decision": "unknown", "license_id": "CC-BY-NC-4.0"},
            }],
            "points": [],
            "context_limited_statements": [{
                "evidence_id": "ev-1",
                "source_id": "doi:10.1000/test",
                "text": "A source quotation",
                "role": "context_limited",
                "evidence_methods": ["molecular_docking"],
                "evidence_method_groups": ["computational"],
            }],
        }
        with tempfile.TemporaryDirectory() as temp:
            report_path = Path(temp) / "report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            map_path = Path(temp) / "cid-map.json"
            map_path.write_text(json.dumps({"AMOXICILLIN": "33613"}), encoding="utf-8")
            mapping = load_cid_map(map_path)
            prepared = prepare_report(report_path, mapping, None)

        self.assertEqual(prepared["pubchem_cid"], "33613")
        self.assertEqual(prepared["sources"][0]["role"], "context_limited")
        self.assertTrue(prepared["sources"][0]["content_withheld"])
        self.assertIn("[WITHHELD", prepared["sources"][0]["statement_text"])
        self.assertEqual(prepared["sources"][0]["groups"], ["computational"])

    def test_missing_cid_mapping_fails_closed(self):
        report = {
            "request": {"ingredient": "UNKNOWN", "field_key": "pharmacology"},
            "all_sources": [],
            "points": [],
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "No exact PubChem CID mapping"):
                prepare_report(path, {}, None)

    def test_non_allowlisted_field_is_rejected(self):
        report = {
            "request": {"ingredient": "AMOXICILLIN", "field_key": "chembl_mechanism_of_action"},
            "all_sources": [],
            "points": [],
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not in the conservative"):
                prepare_report(path, {"amoxicillin": "33613"}, None)


if __name__ == "__main__":
    unittest.main()
