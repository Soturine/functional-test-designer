"""FTD-I09 / FTD-E04: the local execution handoff (`ftd-execution-handoff/1`) keeps identity,
definition digest, eligibility and maintenance lineage, and never alters FTD_METADATA_V1 output.
Synthetic runs only; nothing contacts a service."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import execution_selection  # noqa: E402
import handoff  # noqa: E402
import pipeline  # noqa: E402
import test_adr_maintenance as maintenance  # noqa: E402  (helpers only; its tests are not re-collected)
from support import PackRun  # noqa: E402

CONTRACT = json.loads((ROOT / "tests" / "fixtures" / "handoff" / "contract-v1.json").read_text(encoding="utf-8"))


def assert_contract(test: unittest.TestCase, package: dict) -> None:
    test.assertEqual(CONTRACT["schema"], package["schema"])
    test.assertTrue(set(CONTRACT["package_fields"]) <= set(package))
    test.assertTrue(set(CONTRACT["producer_fields"]) <= set(package["producer"]))
    test.assertTrue(set(CONTRACT["source_fields"]) <= set(package["source"]))
    for item in package["test_cases"]:
        test.assertTrue(set(CONTRACT["case_fields"]) <= set(item), item["case_id"])
        test.assertTrue(set(CONTRACT["execution_fields"]) <= set(item["execution"]))
        test.assertIn(item["execution"]["eligibility"], CONTRACT["eligibility"])
        test.assertTrue(set(CONTRACT["trace_fields"]) <= set(item["trace"]))
        test.assertTrue(set(CONTRACT["lineage_fields"]) <= set(item["lineage"]))
        for step in item["steps"]:
            test.assertEqual(set(CONTRACT["step_fields"]), set(step))
        for record in item["lineage"]["maintenance"]:
            test.assertEqual(set(CONTRACT["maintenance_fields"]), set(record))


class CanonicalHandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.run.finalize()

    def tearDown(self) -> None:
        self.run.close()

    def test_the_canonical_handoff_meets_the_v1_contract(self) -> None:
        package = handoff.build_handoff(self.run.run_dir)
        assert_contract(self, package)
        canonical = adr.verify_canonical(self.run.run_dir)
        self.assertEqual([c["id"] for c in canonical["cases"]], [c["case_id"] for c in package["test_cases"]])
        self.assertEqual(canonical["semantic_fingerprint"], package["source"]["canonical_digest"])
        self.assertIsNone(package["source"]["adr_run_id"])
        for item, case in zip(package["test_cases"], canonical["cases"]):
            self.assertEqual(f"canonical:{case['id']}", item["export_key"])
            self.assertEqual(adr.case_digest(case), item["definition_digest"])
            self.assertEqual(handoff.eligibility(case["status"]), item["execution"]["eligibility"])
            self.assertEqual([s["expected_result"] for s in case["steps"]], [s["expected_result"] for s in item["steps"]])
            self.assertIsNone(item["configuration_applicability"])

    def test_the_package_is_deterministic_and_identity_never_depends_on_the_title(self) -> None:
        first, second = handoff.build_handoff(self.run.run_dir), handoff.build_handoff(self.run.run_dir)
        self.assertEqual(first["package_digest"], second["package_digest"])
        keys = [c["export_key"] for c in first["test_cases"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(any(c["title"] in c["export_key"] for c in first["test_cases"]))

    def test_eligibility_never_promotes_an_unready_case(self) -> None:
        self.assertEqual("ELIGIBLE", handoff.eligibility("READY"))
        self.assertEqual("BLOCKED", handoff.eligibility("BLOCKED_EXTERNAL_DEPENDENCY"))
        self.assertEqual("BLOCKED", handoff.eligibility("BLOCKED"))
        self.assertEqual("EXPLORATORY_ONLY", handoff.eligibility("EXPLORATORY"))
        self.assertEqual("REVIEW_REQUIRED", handoff.eligibility("NEEDS_REVIEW"))
        self.assertEqual("REVIEW_REQUIRED", handoff.eligibility("SOMETHING_NEW"))

    def test_writing_the_handoff_changes_no_validated_artifact(self) -> None:
        before = (self.run.run_dir / "run-manifest.json").read_bytes()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(0, handoff.main(["--run", str(self.run.run_dir)]))
        result = json.loads(out.getvalue())
        self.assertEqual(0, result["live_calls"])
        self.assertTrue(Path(result["handoff"]).is_file())
        self.assertEqual(before, (self.run.run_dir / "run-manifest.json").read_bytes())
        pipeline.verify_manifest(self.run.run_dir / "run-manifest.json")

    def test_an_unfinalized_round_is_refused(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(1, handoff.main(["--run", str(self.run.run_dir), "--adr", "adr-001"]))
        self.assertIn("does not exist", out.getvalue())



class ExecutionSelectionTests(unittest.TestCase):
    """Front T: an execution selection is a view of the handoff; nothing is dropped silently."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.suite_run = PackRun("saas-accounts")
        cls.suite_run.finalize()
        cls.full = handoff.build_handoff(cls.suite_run.run_dir)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.suite_run.close()

    def accounted(self, view: dict) -> None:
        block = view["execution_selection"]
        ids = [c["case_id"] for c in self.full["test_cases"]]
        self.assertEqual(sorted(ids), sorted([i["case_id"] for i in block["included"]] + [e["case_id"] for e in block["excluded"]]))
        self.assertEqual([i["case_id"] for i in block["included"]], [c["case_id"] for c in view["test_cases"]])
        self.assertEqual(self.full["package_digest"], block["full_package_digest"])
        for case in view["test_cases"]:  # the selected definitions are the full handoff's, untouched
            self.assertEqual(next(c for c in self.full["test_cases"] if c["case_id"] == case["case_id"]), case)
        assert_contract(self, view)

    def test_critical_selects_the_agent_authored_priority_and_lists_the_rest(self) -> None:
        view = handoff.build_handoff(self.suite_run.run_dir, selection="critical")
        self.accounted(view)
        critical = [c["case_id"] for c in self.full["test_cases"] if c["priority"] == "CRITICAL"]
        self.assertEqual(critical, [c["case_id"] for c in view["test_cases"]])
        for item in view["execution_selection"]["excluded"]:
            self.assertTrue(item["reason"].startswith("PRIORITY_"), item)

    def test_smoke_is_the_declared_membership_with_its_rationale(self) -> None:
        first = self.full["test_cases"][0]["case_id"]
        declaration = {"execution_selection": "smoke",
                       "cases": [{"id": first, "rationale": "the main path proves the build is usable"}]}
        view = handoff.build_handoff(self.suite_run.run_dir, selection="smoke", declaration=declaration)
        self.accounted(view)
        self.assertEqual([{"case_id": first, "reason": "DECLARED", "rationale": "the main path proves the build is usable"}],
                         view["execution_selection"]["included"])

    def test_full_keeps_every_active_case(self) -> None:
        view = handoff.build_handoff(self.suite_run.run_dir, selection="full")
        self.accounted(view)
        self.assertEqual(len(self.full["test_cases"]), len(view["test_cases"]))

    def test_a_malformed_or_missing_declaration_is_refused(self) -> None:
        first = self.full["test_cases"][0]["case_id"]
        bad = {
            "DECLARATION_REQUIRED": None,
            "DECLARATION_MODE": {"execution_selection": "critical", "cases": [{"id": first, "rationale": "x " * 6}]},
            "DECLARATION_UNKNOWN_CASE": {"execution_selection": "smoke", "cases": [{"id": "TC-999", "rationale": "x " * 6}]},
            "DECLARATION_RATIONALE": {"execution_selection": "smoke", "cases": [{"id": first, "rationale": "main path"}]},
            "DECLARATION_DUPLICATE": {"execution_selection": "smoke", "cases": [{"id": first, "rationale": "x " * 6}] * 2},
        }
        for code, declaration in bad.items():
            with self.subTest(code), self.assertRaises(execution_selection.SelectionError) as caught:
                handoff.build_handoff(self.suite_run.run_dir, selection="smoke", declaration=declaration)
            self.assertEqual(code, caught.exception.code)
        with self.assertRaises(execution_selection.SelectionError) as caught:
            handoff.build_handoff(self.suite_run.run_dir, selection="impacted")
        self.assertEqual("DECLARATION_REQUIRED", caught.exception.code)

    def test_the_cli_writes_a_separate_file_and_keeps_the_full_handoff(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, handoff.main(["--run", str(self.suite_run.run_dir), "--execution-selection", "critical"]))
        folder = handoff.artifact_root_of(self.suite_run.run_dir.resolve()) / "output" / "handoff"
        written = json.loads((folder / "ftd-execution-handoff-critical.json").read_text(encoding="utf-8"))
        self.assertEqual("critical", written["execution_selection"]["mode"])
        self.assertFalse((folder / "ftd-execution-handoff.json").exists())  # nothing else is written


class MaintainedHandoffTests(maintenance.MaintenanceCase):
    create_duplicate = maintenance.ConsolidationTests.create_duplicate
    merge = maintenance.ConsolidationTests.merge
    entry = maintenance.ConsolidationTests.entry

    def test_a_consolidated_case_is_retired_and_its_alias_travels_with_the_survivor(self) -> None:
        self.create_duplicate()
        self.corpus({maintenance.DUP_FILE: maintenance.DUP_TEXT, maintenance.MERGE_FILE: maintenance.MERGE_TEXT})
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.merge([self.entry()]))
        adr.submit_procedures(self.run.run_dir, adr_id, {"procedures": []})
        adr.finalize_adr(self.run.run_dir, adr_id)

        package = handoff.build_handoff(self.run.run_dir, adr_id)
        assert_contract(self, package)
        self.assertEqual(adr_id, package["source"]["adr_run_id"])
        cases = {c["case_id"]: c for c in package["test_cases"]}
        retired = cases["TC-013"]
        self.assertEqual(("CONSOLIDATED", "TC-004"), (retired["lineage"]["state"], retired["lineage"]["consolidated_into"]))
        self.assertEqual("BLOCKED", retired["execution"]["eligibility"])
        self.assertTrue(retired["execution"]["retired"])
        survivor = cases["TC-004"]
        self.assertEqual(["adr:TC-013"], [a["export_key"] for a in survivor["lineage"]["aliases"]])
        self.assertEqual("ABSORB", survivor["lineage"]["maintenance"][-1]["action"])
        self.assertEqual(survivor["definition_digest"], survivor["lineage"]["maintenance"][-1]["effective_definition_digest"])
        # the same lineage the Azure FTD_METADATA_V1 `maintenance` block declares, in FTE's vocabulary
        self.assertEqual({"change_kind": "ABSORB", "retired_aliases": ["adr:TC-013"]}, survivor["lineage"]["declared"])
        impacted = handoff.build_handoff(self.run.run_dir, adr_id, selection="impacted")
        block = impacted["execution_selection"]
        self.assertIn({"case_id": "TC-004", "reason": "CHANGED_BY_ADR"}, block["included"])
        self.assertIn({"case_id": "TC-013", "reason": "RETIRED"}, block["excluded"])
        self.assertTrue(all(e["reason"] in {"RETIRED", "NOT_CHANGED_BY_ADR"} for e in block["excluded"]))
        self.assertEqual({"change_kind": "CONSOLIDATE", "consolidated_into": "canonical:TC-004"}, retired["lineage"]["declared"])


if __name__ == "__main__":
    unittest.main()
