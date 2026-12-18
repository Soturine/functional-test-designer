"""PM-20: two maintenance rounds built on the same base are compared read-only. Mechanical
reconciliations are proposed; divergent changes, contradictory decisions and Questions resolved on
one side only are left to a person; nothing is merged or written."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adr_support as fx  # noqa: E402
import adr_compare  # noqa: E402
from common import file_digest  # noqa: E402


def noted(text: str) -> dict:
    procedures = fx.round2_procedures()
    procedures["procedures"][0]["notes"] = [text]
    return procedures


class LineageComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fx.AdrRun()
        fx.write_corpus(cls.fixture.corpus)
        cls.base = cls.fixture.round()["adr_run_id"]
        (cls.fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        cls.local = cls.fixture.round(fx.round2_analysis(), fx.round2_procedures(), base_adr=cls.base)["adr_run_id"]
        cls.same = cls.fixture.round(fx.round2_analysis(), fx.round2_procedures(), base_adr=cls.base)["adr_run_id"]
        contradicting = fx.round2_analysis()
        contradicting["decisions"][0]["statement"] = "Invitations sent before ADR-007 keep their original window."
        cls.other = cls.fixture.round(contradicting, noted("Record the status text as shown."),
                                      base_adr=cls.base)["adr_run_id"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.fixture.close()

    def test_identical_parallel_rounds_reconcile_mechanically(self) -> None:
        report = adr_compare.compare(self.fixture.run_dir, self.local, self.same)
        self.assertEqual(self.base, report["base"])
        self.assertTrue(report["cases"])
        self.assertEqual({"SAME_CHANGE"}, {c["kind"] for c in report["cases"]})
        self.assertEqual([], report["proposal"]["needs_person"])
        self.assertEqual({"DUPLICATE"}, {d["kind"] for d in report["decisions"]})

    def test_divergent_changes_and_contradictory_decisions_need_a_person(self) -> None:
        report = adr_compare.compare(self.fixture.run_dir, self.local, self.other)
        kinds = {c["case"]: c for c in report["cases"]}
        self.assertEqual("DIVERGED", kinds["TC-013"]["kind"])
        self.assertIn("notes", kinds["TC-013"]["remote_fields"])
        self.assertNotIn("TC-013", report["proposal"]["take"])
        self.assertIn("TC-013", report["proposal"]["needs_person"])
        contradiction = next(d for d in report["decisions"] if d["kind"] == "CONTRADICTORY")
        self.assertIn(f"decision {contradiction['official_id']}", report["proposal"]["needs_person"])

    def test_a_change_on_one_side_is_taken_from_that_side(self) -> None:
        report = adr_compare.compare(self.fixture.run_dir, self.local, self.base)
        self.assertEqual(self.base, report["base"])
        self.assertEqual({"LOCAL_ONLY"}, {c["kind"] for c in report["cases"]})
        self.assertEqual({"LOCAL"}, set(report["proposal"]["take"].values()))

    def test_it_is_read_only(self) -> None:
        files = {p: file_digest(p) for p in self.fixture.run_dir.rglob("*") if p.is_file()}
        report = adr_compare.compare(self.fixture.run_dir, self.local, self.other)
        self.assertEqual((False, 0), (report["merged"], report["writes"]))
        self.assertEqual(files, {p: file_digest(p) for p in self.fixture.run_dir.rglob("*") if p.is_file()})

    def test_a_question_resolved_on_one_side_stays_open(self) -> None:
        base = {"questions": [{"id": "Q-1"}], "question_dispositions": {}}
        local = {"question_dispositions": {"Q-1": [{"disposition": "RESOLVED_BY_ADR"}]}}
        remote = {"question_dispositions": {"Q-1": [{"disposition": "STILL_OPEN"}]}}
        self.assertEqual([{"question": "Q-1", "resolved_by": "local", "local": "RESOLVED_BY_ADR",
                           "remote": "STILL_OPEN", "proposal": "KEEP_OPEN"}],
                         adr_compare._questions(base, local, remote))
        both = {"question_dispositions": {"Q-1": [{"disposition": "RESOLVED_BY_ADR"}]}}
        self.assertEqual([], adr_compare._questions(base, both, both))

    def test_the_common_ancestor_is_the_shared_prefix(self) -> None:
        self.assertEqual("adr-001", adr_compare.common_ancestor(["adr-001", "adr-002"], ["adr-001", "adr-003"]))
        self.assertIsNone(adr_compare.common_ancestor(["adr-002"], ["adr-003"]))


if __name__ == "__main__":
    unittest.main()
