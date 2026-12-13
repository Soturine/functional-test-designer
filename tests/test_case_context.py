"""v2.8.0 DF-21/DF-22: opt-in human context in the published Azure Test Case. With
`--case-context` a tester sees why a case is not ready (the procedure's own declared unknowns,
never an invented blocker) and why it has its priority, without the local report. Off by default,
so every published representation and synchronization hash stays as it was."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import azure_export as az  # noqa: E402
from integrations import azure_devops as ado  # noqa: E402
from support import PackRun  # noqa: E402


class CaseContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pack = PackRun("saas-accounts")
        cls.pack.finalize(("JSON",))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.pack.close()

    def preview(self, **options) -> dict:
        az.convert_run(self.pack.run_dir, **options)
        return json.loads((self.pack.artifacts / "output" / "azure" / "azure-preview.json").read_text(encoding="utf-8"))

    def description(self, preview: dict, local_id: str) -> str:
        item = next(i for i in preview["create"] if i["local_id"] == f"canonical:{local_id}")
        return ado.work_item_fields(item["payload"], item["local_id"])["System.Description"]

    def test_the_default_representation_is_unchanged(self) -> None:
        preview = self.preview()
        text = self.description(preview, "TC-002")
        self.assertNotIn("What is missing before execution", text)
        self.assertNotIn("<h3>Priority</h3>", text)

    def test_a_case_says_what_is_missing_and_why_it_has_its_priority(self) -> None:
        case = self.pack.output("test-cases/TC-002.json")
        self.assertEqual("NEEDS_FIXTURE", case["automation_readiness"])
        text = self.description(self.preview(case_context=True), "TC-002")
        self.assertIn("What is missing before execution", text)
        self.assertIn("MISSING_FIXTURE (automation only; a tester can run the case)", text)
        self.assertIn("<h3>Priority</h3>", text)
        self.assertIn(f"{case['priority']} (Azure priority {ado.PRIORITY_NUMBER[case['priority']]})", text)
        self.assertIn(ado.read_ftd_metadata(text)["schema"], "FTD_METADATA_V1")  # machine block untouched

    def test_a_ready_case_without_unknowns_gets_no_invented_blocker(self) -> None:
        case = self.pack.output("test-cases/TC-001.json")
        self.assertEqual([], [n for n in case.get("notes", []) if ":" in n and n.split(":")[0].isupper()])
        self.assertNotIn("What is missing before execution", self.description(self.preview(case_context=True), "TC-001"))


    def test_a_case_shows_the_findings_that_concern_it_and_its_evidence(self) -> None:
        import pipeline
        index = pipeline.read_canonical(self.pack.run_dir / "canonical-suite.json")["index"]
        finding = next(f for f in index["findings"] if "TC-005" in f["related_test_cases"])
        default = self.description(self.preview(), "TC-005")
        self.assertNotIn("<h3>Findings</h3>", default)
        self.assertNotIn("<h3>Evidence</h3>", default)
        text = self.description(self.preview(case_context=True), "TC-005")
        self.assertIn(f"{finding['id']} ({finding['type']}): ", text)
        case = self.pack.output("test-cases/TC-005.json")
        ref = case["source_refs"][0]
        self.assertIn("<h3>Evidence</h3>", text)
        self.assertIn(f"{ref['source']} ({ref['reference']})", text)
        self.assertNotIn("<h3>Findings</h3>", self.description(self.preview(case_context=True), "TC-001"))

if __name__ == "__main__":
    unittest.main()
