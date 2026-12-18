"""PM-18: a round that fails a late gate is fixed in place. `reopen` takes an unfinalized round back
to analysis or procedures and archives the refused attempt; `abandon` stops it for good. A finalized
round stays immutable, the current-round pointer only moves on finalize, and an archived attempt is
never read as evidence."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adr_support as fx  # noqa: E402
import adr  # noqa: E402
from common import file_digest  # noqa: E402

REASON = "finalize refused the uncovered point; the procedure changes"


class ReopenTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = fx.AdrRun()
        self.addCleanup(self.fixture.close)
        fx.write_corpus(self.fixture.corpus)
        self.run_dir = self.fixture.run_dir
        self.adr_id = adr.start_adr(self.run_dir, self.fixture.corpus)["adr_run_id"]
        adr.submit_analysis(self.run_dir, self.adr_id, fx.analysis())
        adr.submit_procedures(self.run_dir, self.adr_id, fx.procedures())
        self.round_dir = adr._round_dir(self.run_dir, self.adr_id)

    def test_reopening_procedures_archives_the_attempt_and_the_round_finalizes(self) -> None:
        digest = file_digest(self.round_dir / "procedures.result.json")
        result = adr.reopen_round(self.run_dir, self.adr_id, "procedures", REASON)
        self.assertEqual(("ANALYZED", 1), (result["status"], result["attempt"]["attempt"]))
        archived = self.round_dir / "attempts" / "001"
        self.assertEqual(digest, file_digest(archived / "procedures.result.json"))
        self.assertEqual(digest, result["attempt"]["archived"]["procedures.result.json"])
        self.assertFalse((self.round_dir / "procedures.result.json").exists())
        self.assertTrue((self.round_dir / "analysis.result.json").exists())  # analysis is kept
        adr.submit_procedures(self.run_dir, self.adr_id, fx.procedures())
        final = adr.finalize_adr(self.run_dir, self.adr_id)
        self.assertEqual("FINALIZED", final["status"])
        lineage = json.loads((self.round_dir / adr.ROUND_FILE).read_text(encoding="utf-8"))
        self.assertEqual([REASON], [a["reason"] for a in lineage["attempts"]])
        manifest = json.loads((self.round_dir / "adr-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("attempts/001/procedures.result.json", manifest["files"])  # the retry stays evidence

    def test_reopening_analysis_archives_both_stages(self) -> None:
        result = adr.reopen_round(self.run_dir, self.adr_id, "analysis", REASON)
        self.assertEqual("STARTED", result["status"])
        self.assertEqual({"analysis.payload.json", "analysis.result.json", "procedures.payload.json",
                          "procedures.result.json"}, set(result["attempt"]["archived"]))
        adr.submit_analysis(self.run_dir, self.adr_id, fx.analysis())
        self.assertEqual("ANALYZED", adr.status(self.run_dir, self.adr_id)["status"])

    def test_a_finalized_round_is_immutable_and_reasons_are_required(self) -> None:
        with self.assertRaisesRegex(adr.AdrError, "needs a reason"):
            adr.reopen_round(self.run_dir, self.adr_id, "procedures", "redo")
        adr.finalize_adr(self.run_dir, self.adr_id)
        with self.assertRaisesRegex(adr.AdrError, "finalized round is immutable"):
            adr.reopen_round(self.run_dir, self.adr_id, "procedures", REASON)
        with self.assertRaisesRegex(adr.AdrError, "only an open round can be abandoned"):
            adr.abandon_round(self.run_dir, self.adr_id, REASON)

    def test_an_abandoned_round_never_finalizes_and_leaves_the_pointer(self) -> None:
        before = adr.current_adr(self.run_dir)
        result = adr.abandon_round(self.run_dir, self.adr_id, "the decision was withdrawn by its owner")
        self.assertEqual(("ABANDONED", before), (result["status"], result["current_adr"]))
        with self.assertRaisesRegex(adr.AdrError, "ABANDONED"):
            adr.finalize_adr(self.run_dir, self.adr_id)
        with self.assertRaisesRegex(adr.AdrError, "ABANDONED"):
            adr.reopen_round(self.run_dir, self.adr_id, "procedures", REASON)
        self.assertTrue((self.round_dir / "procedures.result.json").exists())  # kept as history
        following = adr.start_adr(self.run_dir, self.fixture.corpus)["adr_run_id"]
        self.assertNotEqual(self.adr_id, following)  # ids are never reused


if __name__ == "__main__":
    unittest.main()
