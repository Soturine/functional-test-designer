"""v2.8.0 H02/H06 (DF-03, DF-08, DF-17, DF-18): maintenance never strands coverage, and an
inherited oracle index never points at another observation. Synthetic `saas-accounts` pack:
TC-004 is the only active witness of CP-004 (REQ-002, an expired invitation cannot be accepted);
its observing step is step 2."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
from common import StageError, file_digest  # noqa: E402
from test_adr_maintenance import QA_FILE, QA_TEXT, MaintenanceCase, _maintenance  # noqa: E402

REWORDED = ("The page shows \"Invitation expired\" and EMAIL_OLD is absent from the member list of the account.")


class WitnessCase(MaintenanceCase):
    def setUp(self) -> None:
        super().setUp()
        self.corpus({QA_FILE: QA_TEXT})

    def correction(self, **extra) -> dict:
        case = {"test": "TC-004", "action": "CORRECT", "impact": "DIRECT", "decisions": ["D1"],
                "reason": "The review asks for a sharper refusal observation.",
                "intent": "TEST_DEFINITION_CORRECTION", "defects": ["OVERLY_BROAD_ORACLE"], **extra}
        return _maintenance(QA_FILE, "Add a positive control: accept a valid invitation first, then check the expired one.",
                            "Status: Correction approved by the QA lead", "TC-004 is corrected.", [case])

    def reworded(self) -> dict:
        prior = self.prior_procedure("TC-004")
        steps = [prior["steps"][0], {**prior["steps"][1], "expected_result": REWORDED}]
        return {"procedures": [{"test": "TC-004", "patch": {"steps": steps, "oracle_step": 2}}]}

    def point(self, document: dict, cid: str = "CP-004") -> dict:
        return next(p for p in document["coverage_points"] if p["id"] == cid)

    def finalize(self, analysis_payload: dict, procedures_payload: dict) -> str:
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, analysis_payload)
        adr.submit_procedures(self.run.run_dir, adr_id, procedures_payload)
        adr.finalize_adr(self.run.run_dir, adr_id)
        return adr_id


class WitnessTests(WitnessCase):
    def test_adr_preflight_is_read_only_and_detects_a_lost_witness_early(self) -> None:
        run_dir = self.run.run_dir
        adr_id = adr.start_adr(run_dir, self.run.corpus)["adr_run_id"]

        def inventory():
            return {path: file_digest(path) for path in self.run.artifacts.rglob("*") if path.is_file()}

        start = inventory()
        self.assertFalse(adr.submit_analysis(run_dir, adr_id, self.correction(), check=True)["recorded"])
        self.assertEqual(start, inventory())
        adr.submit_analysis(run_dir, adr_id, self.correction())
        analyzed = inventory()
        with self.assertRaisesRegex(StageError, "loses its last active witness"):
            adr.submit_procedures(run_dir, adr_id, self.reworded(), check=True)
        self.assertEqual(analyzed, inventory())

        payload = {"procedures": [{"test": "TC-004", "patch": {"notes": ["Observe the entire refusal message."]}}]}
        self.assertTrue(adr.submit_procedures(run_dir, adr_id, payload, check=True)["valid"])
        self.assertEqual(analyzed, inventory())
        adr.submit_procedures(run_dir, adr_id, payload)
        ready = inventory()
        self.assertTrue(adr.finalize_adr(run_dir, adr_id, check=True)["valid"])
        self.assertEqual(ready, inventory())
        self.assertEqual("FINALIZED", adr.finalize_adr(run_dir, adr_id)["status"])

    def test_dropping_the_last_witness_without_authority_is_refused_and_changes_nothing(self) -> None:
        tree = {p: file_digest(p) for p in self.run.artifacts.rglob("*") if p.is_file() and "adr" not in p.parts}
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correction())
        adr.submit_procedures(self.run.run_dir, adr_id, self.reworded())
        with self.assertRaises(StageError) as raised:
            adr.finalize_adr(self.run.run_dir, adr_id)
        self.assertIn("CP-004 (REQ-002) loses its last active witness ['TC-004']", "\n".join(raised.exception.errors))
        self.assertIsNone(adr.current_adr(self.run.run_dir))
        self.assertEqual("PROCEDURES_READY", adr.status(self.run.run_dir, adr_id)["status"])
        self.assertFalse((self.run.artifacts / "output" / "adr" / adr_id).exists())
        self.assertEqual(tree, {p: file_digest(p) for p in self.run.artifacts.rglob("*")
                                if p.is_file() and "adr" not in p.parts})

    def test_a_dropped_mapping_is_announced_when_procedures_are_submitted(self) -> None:
        # dogfood v2.8.0: a changed observing step silently stopped crediting the claim when another
        # case still witnessed the point; the round now says so while it can still be redone
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correction())
        result = adr.submit_procedures(self.run.run_dir, adr_id, self.reworded())
        self.assertEqual(1, len(result["warnings"]))
        self.assertTrue(result["warnings"][0].startswith("CLAIM_MAPPING_DROPPED: TC-004 no longer credits CLAIM-004"))

    def test_an_explicit_revalidation_keeps_the_witness(self) -> None:
        payload = self.correction(claim_exercises=[{"claim": "CLAIM-004", "disposition": "STILL_EXERCISED", "step": 2}])
        document = self.effective(self.finalize(payload, self.reworded()))
        self.assertEqual(["TC-004"], self.point(document)["target_refs"])
        self.assertNotIn("uncovered", self.point(document))

    def test_changing_the_trigger_drops_the_witness_even_if_the_expected_result_is_identical(self) -> None:
        steps = self.prior_procedure("TC-004")["steps"]
        steps[1]["action"] = "Refresh the expired invitation page."
        procedures = {"procedures": [{"test": "TC-004", "patch": {"steps": steps, "oracle_step": 2}}]}
        with self.assertRaises(StageError) as raised:
            self.finalize(self.correction(), procedures)
        self.assertIn("loses its last active witness", "\n".join(raised.exception.errors))

    def test_an_honest_question_keeps_the_point_visible_and_uncredited(self) -> None:
        payload = self.correction(claim_exercises=[{"claim": "CLAIM-004", "disposition": "NO_LONGER_EXERCISED",
                                                    "reason": "the reworded oracle no longer shows the refusal message"}])
        payload["questions"] = [{"key": "Q1", "question": "Which observation proves that an expired invitation is refused?",
                                 "reason": "The review rewords the oracle and the refusal observation is unclear.",
                                 "impact": "EXPECTED_RESULT", "blocking": False, "decisions": ["D1"],
                                 "statements": ["S1"], "requirements": ["REQ-002"], "tests": ["TC-004"]}]
        document = self.effective(self.finalize(payload, self.reworded()))
        point = self.point(document)
        self.assertEqual([], point["target_refs"])
        self.assertEqual("AWAITING_QUESTION", point["uncovered"]["reason"])
        self.assertEqual(1, len(point["uncovered"]["question_refs"]))
        # DF-10: the round's counts and the whole suite's totals are labelled apart
        out = self.run.artifacts / "output" / "adr" / adr.current_adr(self.run.run_dir)
        import json
        metrics = json.loads((out / "adr-analysis.json").read_text(encoding="utf-8"))["metrics"]
        active = [c for c, s in document["case_states"].items() if s["state"] == "ACTIVE"]
        self.assertEqual((len(active), 1), (metrics["effective_active_cases"], metrics["effective_uncovered_points"]))
        summary = (out / "adr-summary.md").read_text(encoding="utf-8")
        self.assertIn(f"Effective suite: {len(active)} active", summary)
        self.assertIn("1 uncovered points", summary)

    def test_a_retired_duplicate_hands_its_coverage_to_the_survivor(self) -> None:
        # end to end in ConsolidationTests; here the witness rule itself
        base = {"case_states": {"A": {"state": "ACTIVE"}, "B": {"state": "ACTIVE"}},
                "cases": [{"id": "A", "coverage_point_refs": ["CP-1"]}, {"id": "B", "coverage_point_refs": ["CP-1"]}]}
        point = {"id": "CP-1", "target_refs": ["A"],
                 "withdrawn_targets": [{"test_case": "B", "adr_run_id": "adr-001", "reason": "STALE_REMOVED"}]}
        self.assertEqual({"A"}, adr.active_witnesses(base, point))
        base["case_states"]["A"]["state"] = "CONSOLIDATED"
        self.assertEqual(set(), adr.active_witnesses(base, point))


class AnchoredCaseTests(unittest.TestCase):
    def test_a_case_only_anchored_to_a_claim_does_not_witness_it(self) -> None:
        # dogfood v2.8.0: "the fifth loan is still allowed" (DERIVED) was the last witness of "a sixth
        # loan is refused" after the acceptance case lost its mapping
        document = {"case_states": {"A": {"state": "ACTIVE"}, "D": {"state": "ACTIVE"}, "N": {"state": "ACTIVE"}},
                    "cases": [{"id": "A", "test_basis": "ACCEPTANCE"}, {"id": "D", "test_basis": "DERIVED"},
                              {"id": "N", "test_basis": "DERIVED"}]}
        self.assertEqual({"A"}, adr.active_witnesses(document, {"id": "CP-1", "target_refs": ["A", "D"]}))
        self.assertEqual(set(), adr.active_witnesses(document, {"id": "CP-1", "target_refs": ["D"]}))
        # a point an ADR decision created exists for the cases created for it, whatever their basis
        self.assertEqual({"N"}, adr.active_witnesses(document, {"id": "CP-9", "target_refs": ["N"],
                                                                "adr_decision": "ADR-DEC-001"}))


class StaleWordingTests(unittest.TestCase):
    """Holdout dogfood v2.8.0: after 24 h became 12 h, the kept refusal case still said "less than 24 hours"."""
    BASE = {"case_states": {"TC-1": {"state": "ACTIVE"}, "TC-2": {"state": "ACTIVE"}},
            "cases": [{"id": "TC-1", "requirement_refs": ["REQ-1"], "title": "Late cancellation is refused",
                       "objective": "Verify that cancelling less than 24 hours ahead is refused.",
                       "steps": [{"expected_result": "The portal shows \"Too late\"."}]},
                      {"id": "TC-2", "requirement_refs": ["REQ-9"], "title": "Report lists 24 rows", "objective": "x",
                       "steps": []}]}
    DECISION = {"key": "D1", "status": "APPROVED", "relationship": "CHANGES",
                "statement": "A patient can cancel at least 12 hours ahead.",
                "previous_authority": {"requirements": ["REQ-1"], "statement": "A patient can cancel at least 24 hours ahead."}}

    def test_a_kept_case_repeating_the_old_value_is_refused(self) -> None:
        from adr_contract import stale_literals
        errors = stale_literals(self.BASE, [self.DECISION], [{"test": "TC-1", "action": "AFFECTED_NO_CHANGE"}])
        self.assertEqual(1, len(errors))
        self.assertTrue(errors[0].startswith("TC-1 still states ['24']"))  # TC-2 is on another requirement

    def test_a_rewritten_or_justified_case_passes(self) -> None:
        from adr_contract import stale_literals
        self.assertEqual([], stale_literals(self.BASE, [self.DECISION], [{"test": "TC-1", "action": "UPDATE"}]))
        kept = [{"test": "TC-1", "action": "AFFECTED_NO_CHANGE",
                 "keeps_literals": [{"literal": "24", "reason": "24 hours ahead is still inside the new window"}]}]
        self.assertEqual([], stale_literals(self.BASE, [self.DECISION], kept))


class OracleIndexTests(WitnessCase):
    def test_a_prepended_step_moves_the_inherited_oracle_and_claim_with_it(self) -> None:
        prior = self.prior_procedure("TC-004")
        control = {"action": "Accept the valid invitation received by EMAIL_VALID.",
                   "expected_result": "EMAIL_VALID is listed as a member of the account."}
        data = [*prior["test_data"], {"name": "EMAIL_VALID", "description": "invited address with a valid invitation"}]
        patch = {"procedures": [{"test": "TC-004", "patch": {"steps": [control, *prior["steps"]], "test_data": data}}]}
        document = self.effective(self.finalize(self.correction(), patch))
        case = self.case(document, "TC-004")
        self.assertEqual([3], case["claim_exercise_map"][0]["step_refs"])
        notes = document["case_history"]["TC-004"][-1]["traceability"]["claim_exercises"]
        self.assertEqual("KEPT_STEP_MOVED", notes[0]["result"])

    def test_a_reworded_observation_needs_an_explicit_oracle_step(self) -> None:
        prior = self.prior_procedure("TC-004")
        steps = [prior["steps"][0], {**prior["steps"][1], "expected_result": REWORDED}]
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correction())
        with self.assertRaises(StageError) as raised:
            adr.submit_procedures(self.run.run_dir, adr_id, {"procedures": [{"test": "TC-004", "patch": {"steps": steps}}]})
        self.assertIn("previous oracle step 2 is no longer present unchanged", "\n".join(raised.exception.errors))

    def test_an_out_of_range_oracle_step_is_refused(self) -> None:
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correction())
        with self.assertRaises(StageError) as raised:
            adr.submit_procedures(self.run.run_dir, adr_id, {"procedures": [{"test": "TC-004", "patch": {"oracle_step": 7}}]})
        self.assertIn("oracle_step 7 is outside the procedure", "\n".join(raised.exception.errors))


class JourneyTests(WitnessCase):
    def test_a_change_must_be_reviewed_by_the_journeys_that_compose_the_reviewed_component(self) -> None:
        cases = [{"id": "TC-001"},
                 {"id": "TC-010", "e2e_stage_map": [{"atomic_test_ref": "TC-001"}]},
                 {"id": "TC-020", "e2e_stage_map": [{"atomic_test_ref": "TC-010"}]}]
        document = {"cases": cases, "case_states": {case["id"]: {"state": "ACTIVE"} for case in cases}}
        built = {"changes": {"TC-001": {"changed": ["steps"]}}}
        reviewed = {"id": "TC-010", "stage_reviews": [{"component": "TC-001"}]}
        errors = adr.stale_journeys(document, {"TC-010": "REVIEW_ONLY"}, built, [reviewed])
        self.assertEqual(1, len(errors))
        self.assertIn("E2E journey TC-020 composes ['TC-010']", errors[0])

    """DF-04: TC-012 (onboarding journey) composes TC-001, TC-003 and TC-008."""

    def correct_tc003(self, journey_entry=None) -> dict:
        case = {"test": "TC-003", "action": "CORRECT", "impact": "DIRECT", "decisions": ["D1"],
                "reason": "The review asks for the member role to be observed in the member list.",
                "intent": "TEST_DEFINITION_CORRECTION", "defects": ["OVERLY_BROAD_ORACLE"],
                "claim_exercises": [{"claim": "CLAIM-003", "disposition": "STILL_EXERCISED", "step": 2}]}
        cases = [case] + ([journey_entry] if journey_entry else [])
        return _maintenance(QA_FILE, "Add a positive control: accept a valid invitation first, then check the expired one.",
                            "Status: Correction approved by the QA lead", "TC-003 is corrected.", cases)

    def sharper(self) -> dict:
        prior = self.prior_procedure("TC-003")
        steps = [prior["steps"][0], {**prior["steps"][1], "expected_result":
                                     "EMAIL_NEW is listed in the member list of ACCOUNT_A with the Member role."}]
        return {"procedures": [{"test": "TC-003", "patch": {"steps": steps, "oracle_step": 2}}]}

    def test_a_changed_component_needs_its_journey_reviewed(self) -> None:
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correct_tc003())
        adr.submit_procedures(self.run.run_dir, adr_id, self.sharper())
        with self.assertRaises(StageError) as raised:
            adr.finalize_adr(self.run.run_dir, adr_id)
        self.assertIn("E2E journey TC-012 composes ['TC-003'], whose procedure this round changes",
                      "\n".join(raised.exception.errors))

    REVIEW = {"test": "TC-012", "action": "REVIEW_ONLY", "impact": "INDIRECT", "decisions": ["D1"],
              "reason": "Its stage on TC-003 still observes the member joining with the Member role."}

    def test_a_bare_review_only_does_not_prove_the_stages(self) -> None:
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correct_tc003(dict(self.REVIEW)))
        adr.submit_procedures(self.run.run_dir, adr_id, self.sharper())
        with self.assertRaises(StageError) as raised:
            adr.finalize_adr(self.run.run_dir, adr_id)
        self.assertIn("TC-012 is kept unchanged without reviewing the stages of ['TC-003']",
                      "\n".join(raised.exception.errors))

    def test_a_stage_review_outside_the_journey_is_refused(self) -> None:
        review = {**self.REVIEW, "stage_reviews": [{"component": "TC-004", "journey_step": 9, "reason": "x"}]}
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        with self.assertRaises(StageError) as raised:
            adr.submit_analysis(self.run.run_dir, adr_id, self.correct_tc003(review))
        errors = "\n".join(raised.exception.errors)
        self.assertIn("stage_reviews TC-004 is not a stage of the journey", errors)
        self.assertIn("names journey_step 9", errors)
        self.assertIn("requires the reason the stage still holds", errors)

    def test_an_explicit_review_of_the_journey_is_accepted_and_recorded(self) -> None:
        stage = {"component": "TC-003", "journey_step": 2,
                 "reason": "accepting the invitation still makes the user a Member, as step 2 observes"}
        review = {**self.REVIEW, "stage_reviews": [stage]}
        document = self.effective(self.finalize(self.correct_tc003(review), self.sharper()))
        entry = document["case_history"]["TC-012"][-1]
        self.assertEqual("REVIEW_ONLY", entry["action"])
        self.assertEqual([stage], entry["stage_reviews"])


ANSWER_FILE = "qa-answer-tc-004.md"
ANSWER_TEXT = """# QA answer about TC-004

Status: Answer approved by the QA lead on 2026-12-02.

The refusal is proved by the message "Invitation expired" in step 2; TC-004 observes it again.
"""


class RestorationOfCoverageTests(WitnessCase):
    """An uncovered point never outlives the Question it waits for, and a later round can give the
    witness back (v2.8.0 audit: historical uncovered points and coverage restoration)."""

    def setUp(self) -> None:
        super().setUp()
        payload = self.correction(claim_exercises=[{"claim": "CLAIM-004", "disposition": "NO_LONGER_EXERCISED",
                                                    "reason": "the reworded oracle no longer shows the refusal message"}])
        payload["questions"] = [{"key": "Q1", "question": "Which observation proves that an expired invitation is refused?",
                                 "reason": "The review rewords the oracle and the refusal observation is unclear.",
                                 "impact": "EXPECTED_RESULT", "blocking": False, "decisions": ["D1"],
                                 "statements": ["S1"], "requirements": ["REQ-002"], "tests": ["TC-004"]}]
        first = self.effective(self.finalize(payload, self.reworded()))
        self.question = self.point(first)["uncovered"]["question_refs"][0]
        self.corpus({QA_FILE: QA_TEXT, ANSWER_FILE: ANSWER_TEXT})

    def answer(self, cases: list) -> dict:
        payload = _maintenance(ANSWER_FILE, 'The refusal is proved by the message "Invitation expired" in step 2',
                               "Status: Answer approved by the QA lead", "TC-004 observes the refusal again.", cases)
        payload["question_dispositions"] = [{"question": self.question, "disposition": "RESOLVED_BY_ADR",
                                             "decision": "D1", "reason": "the QA lead names the observing step"}]
        return payload

    def test_an_answer_without_a_witness_is_refused(self) -> None:
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        with self.assertRaises(StageError) as raised:
            adr.submit_analysis(self.run.run_dir, adr_id, self.answer([]))
            adr.submit_procedures(self.run.run_dir, adr_id, {"procedures": []})
            adr.finalize_adr(self.run.run_dir, adr_id)
        self.assertIn("CP-004 (REQ-002) was left uncovered awaiting", "\n".join(raised.exception.errors))

    def test_a_restored_claim_gives_the_witness_back(self) -> None:
        case = {"test": "TC-004", "action": "CORRECT", "impact": "DIRECT", "decisions": ["D1"],
                "reason": "The answer names the step that observes the refusal.",
                "intent": "TEST_DEFINITION_CORRECTION", "defects": ["OVERLY_BROAD_ORACLE"],
                "claim_exercises": [{"claim": "CLAIM-004", "disposition": "STILL_EXERCISED", "step": 2}]}
        prior = self.prior_procedure("TC-004")
        document = self.effective(self.finalize(self.answer([case]),
                                                {"procedures": [{"test": "TC-004", "patch": {"steps": prior["steps"]}}]}))
        point = self.point(document)
        self.assertEqual(["TC-004"], point["target_refs"])
        self.assertNotIn("uncovered", point)
        self.assertEqual("AWAITING_QUESTION", point["uncovered_history"][-1]["reason"])
        self.assertIn("restored_in", point["uncovered_history"][-1])
        self.assertEqual([2], self.case(document, "TC-004")["claim_exercise_map"][0]["step_refs"])


if __name__ == "__main__":
    unittest.main()
