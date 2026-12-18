"""PM-36: an opt-in register to triage every Question and Finding in one file. Off by default, so a
run without it publishes exactly what it did before."""
from __future__ import annotations

import json
import unittest

from support import PackRun
import pipeline


class RegisterTests(unittest.TestCase):
    def finalized(self, formats: list[str]) -> PackRun:
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        run.start()
        for stage in ("design", "expansion", "procedures"):
            run.submit(stage)
        pipeline.finalize_run(run.run_dir, formats)
        return run

    def test_the_register_lists_every_question_and_finding_with_what_it_affects(self) -> None:
        run = self.finalized(["JSON", "REGISTER"])
        output = run.artifacts / "output"
        text = (output / "register.md").read_text(encoding="utf-8")
        questions = json.loads((output / "questions.json").read_text(encoding="utf-8"))
        questions = questions["questions"] if isinstance(questions, dict) else questions
        findings = json.loads((output / "test-cases.json").read_text(encoding="utf-8"))["findings"]
        self.assertTrue(questions and findings)
        for question in questions:
            self.assertIn(f"### {question['id']}: {question['question']}", text)
        for finding in findings:
            self.assertIn(f"### {finding['id']} · {finding['type']}", text)
            self.assertIn(finding["statement"], text)
        blocking = sum(1 for q in questions if q.get("blocking"))
        self.assertIn(f"({blocking})", text.split("\n## ")[1].splitlines()[0])

    def test_without_the_format_nothing_new_is_published(self) -> None:
        run = self.finalized(["JSON", "MARKDOWN"])
        self.assertFalse((run.artifacts / "output" / "register.md").exists())


if __name__ == "__main__":
    unittest.main()
