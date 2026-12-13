"""v2.8.0 H05 (DF-06): a typed restoration strategy. A filled cleanup is not proof that a case
owns its restoration; the declared strategy is validated against the cleanup and travels through
the case, the Markdown, the Azure metadata and the execution handoff. Procedures that declare
none keep the v2.7.0 behavior byte for byte."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import azure_export  # noqa: E402
from common import StageError  # noqa: E402
from procedures import RESTORATIONS, procedure_warnings, state_contract  # noqa: E402
from support import PackRun, procedure  # noqa: E402


class RestorationTests(unittest.TestCase):
    def run_with(self, mutate):
        run = PackRun("saas-accounts", mutate)
        self.addCleanup(run.close)
        return run

    def test_the_legacy_projection_is_unchanged_without_a_declaration(self) -> None:
        self.assertEqual("SELF_CLEANING", state_contract(["remove the invitation"]))
        self.assertEqual("REQUIRES_FIXTURE_RESET", state_contract([]))
        self.assertEqual("REQUIRES_FIXTURE_RESET", state_contract(["restore the shared seed database"],
                                                                  "REQUIRES_FIXTURE_RESET"))
        self.assertEqual({"SELF_CLEANING", "REQUIRES_FIXTURE_RESET"}, set(RESTORATIONS.values()))

    def test_a_shared_reset_is_not_self_cleaning_and_travels_to_every_projection(self) -> None:
        def declare(pack):
            item = procedure(pack, "T1")
            item["cleanup"] = ["The harness restores the shared seed accounts before the next case."]
            item["restoration"] = "REQUIRES_FIXTURE_RESET"
        run = self.run_with(declare)
        run.finalize(("JSON", "MARKDOWN"))
        case = run.output("test-cases/TC-001.json")
        self.assertEqual(("REQUIRES_FIXTURE_RESET", "REQUIRES_FIXTURE_RESET"),
                         (case["restoration"], case["state_contract"]))
        markdown = (run.artifacts / "output" / "test-cases-md").glob("TC-001*.md")
        self.assertIn("REQUIRES_FIXTURE_RESET", next(markdown).read_text(encoding="utf-8"))
        azure_export.convert_run(run.run_dir)
        package = json.loads((run.artifacts / "output" / "azure" / "azure-export-package.json").read_text(encoding="utf-8"))
        record = next(r for r in package["test_cases"] if r["local_id"] == "TC-001")
        self.assertEqual("REQUIRES_FIXTURE_RESET", record["restoration"])

    def test_a_shared_reset_read_as_self_cleaning_is_flagged_not_refused(self) -> None:
        def item(cleanup, restoration=None):
            return {"cleanup": cleanup, "restoration": restoration, "evidence_refs": [], "unknowns": [],
                    "steps": [{"step": 1, "action": "Open the member list.", "expected_result": "x"}]}
        flagged = {"T1": item(["Reset the shared fixtures before the next case."]),
                   "T2": item(["Restaurar o banco de dados de teste."], "SELF_CLEANING")}
        controls = {"T3": item(["Delete the invitation created by the case."]),
                    "T4": item(["Restore the original display name of USER_A."], "SELF_CLEANING"),
                    "T5": item(["Reset the shared fixtures."], "REQUIRES_FIXTURE_RESET")}
        warnings = [w for w in procedure_warnings({**flagged, **controls}) if w.startswith("SHARED_RESET")]
        self.assertEqual(1, len(warnings))
        self.assertIn("the cleanup of T1, T2 resets", warnings[0])

    def test_a_read_only_case_that_observes_a_written_trace_is_flagged(self) -> None:
        # A refused change can still write a log, audit or history entry (v2.8.0 §6.5).
        def item(expected, restoration="READ_ONLY"):
            return {"cleanup": [], "restoration": restoration, "evidence_refs": [], "unknowns": [],
                    "steps": [{"step": 1, "action": "Submit the refund above the captured amount.", "expected_result": expected}]}
        flagged = {"T1": item("The refund is refused and an audit entry REFUND_DENIED is recorded."),
                   "T2": item("A recusa é registrada no log de auditoria.")}
        controls = {"T3": item("The order history still shows the original order."),
                    "T4": item("The refund is refused and an audit entry is recorded.", "EXTERNAL_STATE"),
                    "T5": item("The refund is refused with code REFUND_EXCEEDS_CAPTURE.")}
        warnings = [w for w in procedure_warnings({**flagged, **controls}) if w.startswith("READ_ONLY_WITH_TRACE")]
        self.assertEqual(["READ_ONLY_WITH_TRACE: T1, T2"], [w[:len("READ_ONLY_WITH_TRACE: T1, T2")] for w in warnings])
        self.assertNotIn("T3", warnings[0])

    def test_inconsistent_declarations_are_refused_with_a_repair(self) -> None:
        for strategy, cleanup, message in (
                ("SELF_CLEANING", [], "SELF_CLEANING needs the cleanup steps"),
                ("READ_ONLY", ["Delete the invitation created by the case."], "READ_ONLY changes nothing"),
                ("SOMETIMES", [], "restoration must be one of")):
            with self.subTest(strategy=strategy):
                def declare(pack, strategy=strategy, cleanup=cleanup):
                    item = procedure(pack, "T1")
                    item["cleanup"] = cleanup
                    item["restoration"] = strategy
                run = self.run_with(declare)
                run.through("expansion")
                with self.assertRaisesRegex(StageError, message):
                    run.submit("procedures")

    def test_undeclared_cases_keep_their_v270_fields(self) -> None:
        run = self.run_with(None)
        run.finalize(("JSON",))
        case = run.output("test-cases/TC-001.json")
        self.assertNotIn("restoration", case)
        self.assertIn(case["state_contract"], {"SELF_CLEANING", "REQUIRES_FIXTURE_RESET"})


if __name__ == "__main__":
    unittest.main()
