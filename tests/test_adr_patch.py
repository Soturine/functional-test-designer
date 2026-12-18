"""PM-21: a typed ADR patch never loses an earlier item silently.

`patch` replaces fields, `append` adds items without replacing the array, and `remove` states the
intent to drop an item. Replacing a guarded array (preconditions, test data, cleanup, unknowns,
evidence, variants...) that drops an item `remove` does not name is refused. A dry run (`check`)
previews what each patch adds, removes and changes; a complete procedure keeps full replacement."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adr_support as fx  # noqa: E402
import adr  # noqa: E402
import adr_cases  # noqa: E402
from common import StageError  # noqa: E402


class TypedPatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = fx.AdrRun()
        self.addCleanup(self.fixture.close)
        fx.write_corpus(self.fixture.corpus)
        self.fixture.round()
        (self.fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        self.adr_id = adr.start_adr(self.fixture.run_dir, self.fixture.corpus)["adr_run_id"]
        adr.submit_analysis(self.fixture.run_dir, self.adr_id, fx.round2_analysis())
        payload = fx.round2_procedures()
        self.replacement = {k: v for k, v in payload["procedures"][0].items() if k != "test"}
        self.other = payload["procedures"][1]
        self.prior = next(p for p in fx.procedures()["procedures"] if p["test"] == "N1")  # created as TC-013

    def submit(self, item: dict, check: bool = True) -> dict:
        return adr.submit_procedures(self.fixture.run_dir, self.adr_id,
                                     {"procedures": [{"test": "TC-013", **item}, self.other]}, check=check)

    def refusal(self, item: dict) -> str:
        with self.assertRaises(StageError) as raised:
            self.submit(item)
        return " ".join(raised.exception.errors)

    def intended_removals(self) -> dict:
        removals = {}
        for field in adr_cases.GUARDED:
            kept = {adr_cases.item_identity(field, v) for v in self.replacement.get(field, [])}
            dropped = [v for v in self.prior.get(field, []) if field in self.replacement
                       and adr_cases.item_identity(field, v) not in kept]
            if dropped:
                removals[field] = dropped
        return removals

    def test_a_replacement_that_drops_items_without_intent_is_refused(self) -> None:
        errors = self.refusal({"patch": {**self.replacement, "oracle_step": 2}})
        self.assertIn("would drop", errors)
        for field in ("preconditions", "evidence_refs"):
            self.assertIn(f"remove.{field}", errors)
        self.assertEqual("ANALYZED", adr.status(self.fixture.run_dir, self.adr_id)["status"])

    def test_append_adds_without_replacing(self) -> None:
        note = "Record the invitation status text exactly as shown."
        # the decision changed the oracle, so the steps are replaced; every other array is kept as it was
        result = self.submit({"patch": {"steps": self.replacement["steps"], "oracle_step": 2},
                              "append": {"notes": [note]}})
        report = result["patch_report"]["TC-013"]
        self.assertEqual({"notes": [adr_cases.item_identity("notes", note)]}, report["added"])
        self.assertEqual({}, report["removed"])
        self.assertEqual(["oracle_step", "steps"], report["replaced"])
        self.assertIn("composed_by", report)

    def test_a_removal_must_name_an_item_the_case_has(self) -> None:
        errors = self.refusal({"remove": {"preconditions": ["A precondition this case never had."]}})
        self.assertIn("remove.preconditions names", errors)
        self.assertIn("which the case does not have", errors)

    def test_append_and_remove_reach_only_guarded_arrays(self) -> None:
        errors = self.refusal({"append": {"steps": [{"action": "x", "expected_result": "y"}]}})
        self.assertIn("append/remove only", errors)

    def test_the_preview_reports_intended_changes_and_the_record_keeps_it(self) -> None:
        item = {"patch": {**self.replacement, "oracle_step": 2}, "remove": self.intended_removals()}
        preview = self.submit(item)["patch_report"]["TC-013"]
        self.assertIn("steps", preview["replaced"])
        self.assertEqual(set(self.intended_removals()), set(preview["removed"]))
        self.assertIn("evidence_refs", preview["added"])
        self.assertEqual([len(self.prior["steps"]), len(self.replacement["steps"])], preview["steps"])
        recorded = self.submit(item, check=False)
        self.assertEqual("PROCEDURES_READY", recorded["status"])
        stored = json.loads((adr._round_dir(self.fixture.run_dir, self.adr_id) / "procedures.patch-report.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(preview, stored["TC-013"])


if __name__ == "__main__":
    unittest.main()
