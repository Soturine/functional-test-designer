"""EFF-C04 (section Q.3, "reduce avoidable rework"): after a refusal the agent resends only the repaired
items. The draft lives outside the run and is never stage state; the merged payload passes every gate
of the stage again, and unaffected valid items are kept as they were."""
from __future__ import annotations

import copy
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from support import PackRun
from common import StageError, file_digest
import pipeline


class TargetedRepairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("logistics-storage")
        self.addCleanup(self.run.close)
        self.run.start()
        self.run.submit("design")
        self.run.submit("expansion")
        self.good = copy.deepcopy(self.run.pack["stages"]["procedures"])
        self.broken = copy.deepcopy(self.good)
        self.broken["procedures"][2]["preconditions"] = []  # T3 loses its starting context

    def write(self, name: str, payload: dict) -> Path:
        path = self.run.root / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def cli(self, *argv: str) -> tuple[int, str]:
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = pipeline.main(list(argv))
        return code, err.getvalue()

    def test_a_refusal_keeps_a_draft_outside_the_run_and_names_the_items_to_repair(self) -> None:
        code, err = self.cli("submit", "--run", str(self.run.run_dir), "--stage", "procedures",
                             "--file", str(self.write("all.json", self.broken)))
        self.assertEqual(1, code)
        draft = pipeline.draft_path(self.run.run_dir, "procedures")
        self.assertFalse(draft.is_relative_to(self.run.run_dir))
        self.assertEqual(self.broken, json.loads(draft.read_text(encoding="utf-8")))
        hint = json.loads(err[err.index("{"):])
        self.assertEqual(["T3"], list(hint["items_named_in_errors"]))

    def test_a_patch_with_only_the_repaired_item_records_the_whole_valid_stage(self) -> None:
        self.cli("submit", "--run", str(self.run.run_dir), "--stage", "procedures",
                 "--file", str(self.write("all.json", self.broken)))
        repaired = {"procedures": [self.good["procedures"][2]]}
        code, err = self.cli("submit", "--run", str(self.run.run_dir), "--stage", "procedures", "--patch",
                             "--file", str(self.write("patch.json", repaired)))
        self.assertEqual(0, code, err)
        recorded = json.loads((self.run.run_dir / "stages" / "procedures.payload.json").read_text(encoding="utf-8"))
        self.assertEqual(self.good, recorded)
        self.assertFalse(pipeline.draft_path(self.run.run_dir, "procedures").exists())
        self.assertLess(len(json.dumps(repaired)), len(json.dumps(self.good)) / 3)  # what the agent resent

    def test_a_patch_that_does_not_repair_is_refused_whole(self) -> None:
        self.cli("submit", "--run", str(self.run.run_dir), "--stage", "procedures",
                 "--file", str(self.write("all.json", self.broken)))
        still = {"procedures": [self.good["procedures"][0]]}  # repairs nothing that was wrong
        with self.assertRaises(StageError):
            pipeline.submit_stage(self.run.run_dir, "procedures",
                                  pipeline.patch_payload(json.loads(pipeline.draft_path(
                                      self.run.run_dir, "procedures").read_text(encoding="utf-8")), still))

    def test_a_check_writes_only_the_draft_and_patch_needs_one(self) -> None:
        before = {p: file_digest(p) for p in self.run.run_dir.rglob("*") if p.is_file() and p.name != "run-state.json"}
        result = pipeline.submit_stage(self.run.run_dir, "procedures", self.good, check=True)
        self.assertFalse(result["recorded"])
        self.assertTrue(pipeline.draft_path(self.run.run_dir, "procedures").is_file())
        after = {p: file_digest(p) for p in self.run.run_dir.rglob("*") if p.is_file() and p.name != "run-state.json"}
        self.assertEqual(before, after)
        pipeline.draft_path(self.run.run_dir, "procedures").unlink()
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            pipeline.main(["submit", "--run", str(self.run.run_dir), "--stage", "procedures", "--patch",
                           "--file", str(self.write("patch.json", {"procedures": []}))])

    def test_patch_semantics(self) -> None:
        draft = {"tests": [{"key": "T1", "v": 1}, {"key": "T2", "v": 2}], "questions": [], "note": "a"}
        merged = pipeline.patch_payload(draft, {"tests": [{"key": "T2", "v": 9}, {"key": "T3", "v": 3}],
                                                "remove": {"tests": ["T1"]}, "note": "b"})
        self.assertEqual({"tests": [{"key": "T2", "v": 9}, {"key": "T3", "v": 3}], "questions": [], "note": "b"},
                         merged)
        self.assertEqual([{"key": "T1", "v": 1}, {"key": "T2", "v": 2}], draft["tests"])  # draft untouched
        with self.assertRaises(ValueError):
            pipeline.patch_payload(draft, {"remove": {"tests": ["T9"]}})


if __name__ == "__main__":
    unittest.main()
