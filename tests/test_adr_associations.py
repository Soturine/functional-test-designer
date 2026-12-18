"""PM-16: a case's link to a Question or Finding changes only by an explicit, reasoned attach or
detach, whatever the Question's disposition. The Question itself stays open, both directions of the
link agree in the effective suite, and the case history keeps the old lineage."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adr_support as fx  # noqa: E402
import adr  # noqa: E402
from common import StageError  # noqa: E402

REASON = "the case never exercised this concern"


def with_links(*links: dict, entry: int = 0) -> dict:
    analysis = fx.round2_analysis()
    analysis["test_cases"][entry]["associations"] = [dict(link) for link in links]
    return analysis


class AssociationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = fx.AdrRun()
        self.addCleanup(self.fixture.close)
        fx.write_corpus(self.fixture.corpus)
        self.first = self.fixture.round()["adr_run_id"]
        (self.fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")

    def refusal(self, analysis: dict) -> str:
        adr_id = adr.start_adr(self.fixture.run_dir, self.fixture.corpus)["adr_run_id"]
        with self.assertRaises(StageError) as raised:
            adr.submit_analysis(self.fixture.run_dir, adr_id, analysis)
        return " ".join(raised.exception.errors)

    def test_detach_and_attach_agree_in_both_directions_and_keep_lineage(self) -> None:
        before = adr.load_effective(self.fixture.run_dir, self.first)
        analysis = with_links({"op": "DETACH", "ref": "FND-002", "reason": REASON},
                              {"op": "ATTACH", "ref": "Q-002", "reason": "its open answer also decides this oracle"})
        second = self.fixture.round(analysis, fx.round2_procedures())["adr_run_id"]
        after = adr.load_effective(self.fixture.run_dir, second)
        case = next(c for c in after["cases"] if c["id"] == "TC-013")
        self.assertNotIn("FND-002", case["finding_refs"])
        self.assertIn("Q-002", case["question_refs"])
        finding = next(f for f in after["findings"] if f["id"] == "FND-002")
        question = next(q for q in after["questions"] if q["id"] == "Q-002")
        self.assertNotIn("TC-013", finding["related_test_cases"])
        self.assertIn("TC-002", finding["related_test_cases"])  # the legitimate link stays
        self.assertIn("TC-013", question["related_test_cases"])
        # no fabricated resolution: the dispositions are what they were
        self.assertEqual(before["question_dispositions"].get("Q-002"), after["question_dispositions"].get("Q-002"))
        self.assertEqual(before["finding_dispositions"].get("FND-002"), after["finding_dispositions"].get("FND-002"))
        history = after["case_history"]["TC-013"]
        self.assertEqual(before["case_history"]["TC-013"], history[:-1])
        self.assertEqual(["DETACH", "ATTACH"], [a["op"] for a in history[-1]["associations"]])
        self.assertEqual(REASON, history[-1]["associations"][0]["reason"])

    def test_an_entry_without_associations_records_none(self) -> None:
        second = self.fixture.round(fx.round2_analysis(), fx.round2_procedures())["adr_run_id"]
        history = adr.load_effective(self.fixture.run_dir, second)["case_history"]["TC-013"]
        self.assertNotIn("associations", history[-1])

    def test_each_link_change_is_checked(self) -> None:
        cases = {
            "which the case is not linked to": [{"op": "DETACH", "ref": "Q-003", "reason": REASON}],
            "which the case is already linked to": [{"op": "ATTACH", "ref": "FND-002", "reason": REASON}],
            "neither a Question nor a Finding": [{"op": "ATTACH", "ref": "Q-999", "reason": REASON}],
            "needs a reason": [{"op": "DETACH", "ref": "FND-002", "reason": "wrong"}],
            "must be ATTACH or DETACH": [{"op": "MOVE", "ref": "FND-002", "reason": REASON}],
            "the same Question or Finding twice": [{"op": "DETACH", "ref": "FND-002", "reason": REASON},
                                                   {"op": "ATTACH", "ref": "FND-002", "reason": REASON}],
        }
        for message, links in cases.items():
            with self.subTest(message):
                self.assertIn(message, self.refusal(with_links(*links)))

    def test_a_new_case_gets_its_links_from_the_questions_not_from_associations(self) -> None:
        analysis = with_links({"op": "ATTACH", "ref": "Q-002", "reason": REASON}, entry=1)
        self.assertIn("CREATE cannot change Question or Finding associations", self.refusal(analysis))

    def test_the_analysis_payload_is_not_mutated(self) -> None:
        analysis = with_links({"op": "DETACH", "ref": "FND-002", "reason": REASON})
        snapshot = copy.deepcopy(analysis)
        adr_id = adr.start_adr(self.fixture.run_dir, self.fixture.corpus)["adr_run_id"]
        adr.submit_analysis(self.fixture.run_dir, adr_id, analysis)
        self.assertEqual(snapshot, analysis)


if __name__ == "__main__":
    unittest.main()
