"""PM-38: how each execution variant is judged. A variant may share the case's oracle (SAME), state
its own expected result and the observed divergence that fails it (VARIANT_SPECIFIC), be recorded
without judgment (INFORMATIONAL), or wait for a Question the case cites (BLOCKED). The design never
records an outcome, and a variant without an oracle keeps its bytes."""
from __future__ import annotations

import unittest

from support import PackRun
from common import StageError, variant_oracle_text
from integrations import azure_devops as ado

DEVICE = "Submit the invitation from a real handheld enrolled to ACCOUNT_A."


def with_variant(oracle=None, extra=None, unknown_question=None):
    def mutate(pack: dict) -> None:
        item = next(p for p in pack["stages"]["procedures"]["procedures"] if p["test"] == "T1")
        variant = {"kind": "PHYSICAL_DEVICE", "description": DEVICE, "evidence_refs": [dict(item["evidence_refs"][0])]}
        if oracle is not None:
            variant["oracle"] = oracle
        variant.update(extra or {})
        item["execution_variants"] = [variant]
        if unknown_question:
            item.setdefault("unknowns", []).append({"kind": "AMBIGUOUS_POLICY", "question": unknown_question,
                                                    "detail": "the handheld client may show the invitation differently"})
    return mutate


class VariantOracleTests(unittest.TestCase):
    def finalized(self, mutate) -> PackRun:
        run = PackRun("saas-accounts", mutate)
        self.addCleanup(run.close)
        run.finalize(("JSON", "MARKDOWN"))
        return run

    def refused(self, mutate) -> str:
        run = PackRun("saas-accounts", mutate)
        self.addCleanup(run.close)
        run.through("expansion")
        with self.assertRaises(StageError) as raised:
            run.submit("procedures")
        return " ".join(raised.exception.errors)

    def case(self, run: PackRun) -> dict:
        return run.output("test-cases/TC-001.json")

    def test_a_variant_specific_oracle_reaches_reports_and_the_runner(self) -> None:
        oracle = {"judgment": "VARIANT_SPECIFIC", "expected": "The handheld shows the pending invitation badge.",
                  "fails_when": "The handheld accepts the invitation without the badge."}
        run = self.finalized(with_variant(oracle))
        variant = self.case(run)["execution_variants"][0]
        self.assertEqual(oracle, variant["oracle"])
        text = variant_oracle_text(variant)
        markdown = "\n".join(p.read_text(encoding="utf-8")
                             for p in (run.artifacts / "output" / "test-cases-md").glob("*.md"))
        self.assertIn(f"- **PHYSICAL_DEVICE:** {DEVICE} — {text}", markdown)
        payload = {"ftd_id": "TC-001", "title": "t", "status": "READY", "setup_step": True,
                   "execution": {"variants": [variant]}, "steps": [{"action": "a", "expected_result": "b"}]}
        description = ado.work_item_fields(payload, "tc-001")["System.Description"]
        self.assertIn("Fails when: The handheld accepts the invitation without the badge.", description)
        self.assertIn("Variants (PM-38): PHYSICAL_DEVICE", ado.setup_step_of(payload)["action"])

    def test_a_blocked_variant_names_the_case_question_by_its_final_id(self) -> None:
        run = self.finalized(with_variant({"judgment": "BLOCKED", "question": "Q-REUSE"}, unknown_question="Q-REUSE"))
        case = self.case(run)
        question = case["execution_variants"][0]["oracle"]["question"]
        self.assertRegex(question, r"^Q-\d{3}$")
        self.assertIn(question, case["question_refs"])
        text = variant_oracle_text(case["execution_variants"][0], "en", {question: "Can an address be reused?"})
        self.assertEqual(f"Not judged until {question} (Can an address be reused?) is answered.", text)

    def test_a_blocked_variant_must_cite_a_question_of_the_case(self) -> None:
        errors = self.refused(with_variant({"judgment": "BLOCKED", "question": "Q-REUSE"}))
        self.assertIn("names the Question that blocks judging this variant", errors)

    def test_the_design_never_records_an_outcome(self) -> None:
        self.assertIn("records the outcome, the design never does",
                      self.refused(with_variant(extra={"result": "PASSED"})))
        self.assertIn("records the outcome, the design never does",
                      self.refused(with_variant({"judgment": "SAME", "outcome": "FAILED"})))

    def test_each_judgment_says_enough(self) -> None:
        self.assertIn("(`fails_when`)", self.refused(with_variant({"judgment": "VARIANT_SPECIFIC", "expected": "It works."})))
        self.assertIn("(`reason`)", self.refused(with_variant({"judgment": "INFORMATIONAL", "reason": "info"})))
        self.assertIn("judgment must be one of", self.refused(with_variant({"judgment": "MAYBE"})))

    def test_a_variant_without_an_oracle_keeps_its_shape(self) -> None:
        variant = self.case(self.finalized(with_variant()))["execution_variants"][0]
        self.assertEqual({"kind", "description", "evidence_refs"}, set(variant))
        self.assertIsNone(variant_oracle_text(variant))

    def test_the_judgment_text_follows_the_run_language(self) -> None:
        variant = {"oracle": {"judgment": "INFORMATIONAL", "reason": "o leitor mostra o horário local"}}
        self.assertEqual("Registrada, sem julgamento: o leitor mostra o horário local",
                         variant_oracle_text(variant, "pt-BR"))
        self.assertEqual("Se evalúa con los resultados esperados del caso.",
                         variant_oracle_text({"oracle": {"judgment": "SAME"}}, "es"))


if __name__ == "__main__":
    unittest.main()
