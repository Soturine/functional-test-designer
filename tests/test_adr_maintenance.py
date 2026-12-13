"""v2.7.0 ADR maintenance integrity: traceability defects A–G reproduced on fictional fixtures,
and typed maintenance intents (CORRECT, RETRACE, CONSOLIDATE). Every scenario is synthetic and
runs over the public `saas-accounts` pack."""

from __future__ import annotations

import copy
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import adr_azure  # noqa: E402
import adr_cases  # noqa: E402
from adr_support import ADR_FILE, AdrRun, analysis, procedures, reviews, write_corpus  # noqa: E402
from common import StageError  # noqa: E402
from integrations import azure_devops as ado  # noqa: E402

QA_FILE = "qa-review-tc-004.md"
QA_TEXT = """# QA review of TC-004

Status: Correction approved by the QA lead on 2026-11-30.

TC-004 could pass even if acceptance were broken for every invitation: it never shows that a valid invitation is accepted in the same setup.

Add a positive control: accept a valid invitation first, then check the expired one.
"""
TRACE_FILE = "qa-review-traces.md"
TRACE_TEXT = """# QA traceability review

Status: Approved by the QA lead.

The onboarding journey TC-012 does not verify the member list rule of UC-01; that rule is verified by TC-008.

Remove the UC-01 trace from TC-012.
"""
DUP_FILE = "adr-010-expired-refusal.md"
DUP_TEXT = """# ADR-010 Expired invitation refusal

Status: Accepted by the account product owner.

Accepting an expired invitation is refused and the user is told the invitation expired.
"""
MERGE_FILE = "qa-review-duplicates.md"
MERGE_TEXT = """# QA duplicate review

Status: Consolidation approved by the QA lead.

TC-013 and TC-004 test the same behavior: an expired invitation cannot be accepted.
"""
NOT_APPROVED_TEXT = """# QA review of TC-004

Status: Draft, waiting for the QA lead.

Add a positive control: accept a valid invitation first, then check the expired one.
"""


def _source(path, summary="QA review of the suite."):
    return {"path": path, "document_status": "APPROVED_DECISION", "summary": summary}


def _maintenance(path, excerpt, authority, decision_statement, cases, **extra_case):
    """An analysis whose single approved decision maintains the suite (no behavior change)."""
    return {
        "sources": [_source(path)],
        "statements": [{"key": "S1", "source": path, "reference": "body", "excerpt": excerpt,
                        "kind": "TEST_MAINTENANCE", "status": "APPROVED", "authority_evidence": authority,
                        "meaning": decision_statement, "confidence": "HIGH", "disposition": "DECISION"}],
        "decisions": [{"key": "D1", "statements": ["S1"], "relationship": "MAINTAINS_TEST_SUITE",
                       "statement": decision_statement, "affected_behavior": "suite maintenance",
                       "reason": "the approved review corrects the suite, not the product"}],
        "test_cases": cases,
    }


class MaintenanceCase(unittest.TestCase):
    def setUp(self) -> None:
        self.run = AdrRun()
        self.base = adr.resolve_base(self.run.run_dir)

    def tearDown(self) -> None:
        self.run.close()

    def corpus(self, files: dict[str, str]) -> None:
        if self.run.corpus.exists():
            shutil.rmtree(self.run.corpus)
        self.run.corpus.mkdir(parents=True)
        for name, text in files.items():
            (self.run.corpus / name).write_text(text, encoding="utf-8")

    def effective(self, adr_id: str) -> dict:
        return adr.load_effective(self.run.run_dir, adr_id)

    def case(self, document: dict, cid: str) -> dict:
        return next(c for c in document["cases"] if c["id"] == cid)

    def prior_procedure(self, cid: str) -> dict:
        return copy.deepcopy(adr.previous_definitions(self.run.run_dir, adr.resolve_base(self.run.run_dir))[cid]["procedure"])

    def rejected(self, analysis_payload, procedures_payload=None, stage="analysis") -> str:
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr_id = started["adr_run_id"]
        try:
            adr.submit_analysis(self.run.run_dir, adr_id, analysis_payload)
            if stage == "procedures":
                adr.submit_procedures(self.run.run_dir, adr_id, procedures_payload)
        except StageError as exc:
            return "\n".join(exc.errors)
        self.fail("the submission was accepted")


class TraceabilityDefectTests(MaintenanceCase):
    """A–F: reproduced on v2.6.0 with these exact inputs before the correction."""

    def setUp(self) -> None:
        super().setUp()
        write_corpus(self.run.corpus)

    def test_c_a_related_requirement_is_context_not_coverage(self) -> None:
        # D1 relates to REQ-002 (acceptance), but TC-002 only verifies the expiry window (REQ-001)
        result = self.run.round()
        document = self.effective(result["adr_run_id"])
        tc002 = self.case(document, "TC-002")
        self.assertEqual(["REQ-001"], tc002["requirement_refs"])
        self.assertEqual(["FR-01"], tc002["source_identifiers"])
        self.assertEqual(["FR-01"], tc002["tags"])
        trace = document["case_history"]["TC-002"][-1]["traceability"]
        self.assertIn("REQ-002", trace["contextual_requirements"])

    def test_c_an_explicit_case_level_mapping_wins(self) -> None:
        payload = analysis()
        payload["test_cases"][0]["requirements"] = ["REQ-001", "REQ-002"]
        result = self.run.round(payload)
        tc002 = self.case(self.effective(result["adr_run_id"]), "TC-002")
        self.assertEqual(["REQ-001", "REQ-002"], tc002["requirement_refs"])
        self.assertEqual(["FR-01", "FR-02"], tc002["source_identifiers"])

    def test_d_a_question_never_becomes_a_normative_requirement(self) -> None:
        result = self.run.round()
        document = self.effective(result["adr_run_id"])
        self.assertEqual([], document["adr_requirements"])  # v2.6.0 minted REQ-006 from an UNCLEAR decision
        question = next(q for q in document["questions"] if q["question"].startswith("Does resending"))
        self.assertEqual(["REQ-001"], question["requirement_refs"])

    def test_d_new_approved_behavior_still_gets_its_requirement(self) -> None:
        payload = analysis()
        payload["decisions"][0].pop("related_requirements")
        payload["decisions"][0]["previous_authority"]["requirements"] = []
        payload["decisions"][0]["previous_authority"]["decisions"] = []
        payload["decisions"][0]["relationship"] = "ADDS_BEHAVIOR"
        payload["decisions"][0].pop("previous_authority")
        # v2.8.0 (DF-03): with nothing removing the 7-day rule, TC-002's changed oracle would leave
        # CP-002 without a witness; the round must say so through a Question naming that case.
        payload["questions"].append({
            "key": "Q2", "question": "Does the 7-day expiry rule still apply next to the added behavior?",
            "reason": "The decision adds behavior and TC-002 no longer observes the earlier 7-day rule.",
            "impact": "EXPECTED_RESULT", "blocking": False, "decisions": ["D1"], "statements": ["S1"],
            "requirements": ["REQ-001"], "tests": ["TC-002"]})
        result = self.run.round(payload)
        document = self.effective(result["adr_run_id"])
        self.assertEqual(["ADR-007"], [r["source_identifier"] for r in document["adr_requirements"]])
        created = self.case(document, "TC-013")
        self.assertIn(document["adr_requirements"][0]["id"], created["requirement_refs"])

    def test_f_a_changed_oracle_drops_the_stale_claim_exercise(self) -> None:
        result = self.run.round()
        document = self.effective(result["adr_run_id"])
        tc002 = self.case(document, "TC-002")
        self.assertNotIn("CLAIM-002", [m["claim_id"] for m in tc002.get("claim_exercise_map", [])])
        notes = document["case_history"]["TC-002"][-1]["traceability"]["claim_exercises"]
        self.assertEqual([{"claim": "CLAIM-002", "result": "STALE_REMOVED",
                           "reason": "the observed step changed and the mapping was not revalidated"}], notes)
        point = next(p for p in document["coverage_points"] if p["id"] == "CP-002")
        self.assertNotIn("TC-002", point["target_refs"])
        self.assertEqual("TC-002", point["withdrawn_targets"][0]["test_case"])

    def test_f_an_explicit_revalidation_keeps_the_mapping(self) -> None:
        payload = analysis()
        payload["test_cases"][0]["claim_exercises"] = [{"claim": "CLAIM-002", "disposition": "STILL_EXERCISED", "step": 2}]
        result = self.run.round(payload)
        tc002 = self.case(self.effective(result["adr_run_id"]), "TC-002")
        self.assertEqual([2], tc002["claim_exercise_map"][0]["step_refs"])

    def test_f_a_revalidation_must_name_a_real_step_and_claim(self) -> None:
        payload = analysis()
        payload["test_cases"][0]["claim_exercises"] = [{"claim": "CLAIM-002", "disposition": "STILL_EXERCISED", "step": 9}]
        errors = self.rejected(payload, procedures(), stage="procedures")
        self.assertIn("names step 9", errors)
        payload["test_cases"][0]["claim_exercises"] = [{"claim": "CLAIM-099", "disposition": "NO_LONGER_EXERCISED",
                                                        "reason": "the rule was replaced"}]
        self.assertIn("does not exercise", self.rejected(payload))

    def test_a_granular_identifiers_and_tags_survive_an_update(self) -> None:
        previous = {"requirement_refs": ["REQ-001"], "source_identifiers": ["FR-01", "FIG-3 note B"],
                    "tags": ["FR-01", "FIG-3 note B", "contract"]}
        base = {"requirements": [{"id": "REQ-001", "source_identifier": "FR-01"},
                                 {"id": "REQ-002", "source_identifier": "FR-02"}], "adr_requirements": []}
        ledger = {"new_requirements": [], "requirements_of": {"D": ["REQ-001", "REQ-002"]},
                  "changes_of": {"D": ["REQ-001"]}}
        trace, notes = adr_cases.traceability(previous, {"decisions": ["D"]}, ledger, base)
        self.assertEqual(["FR-01", "FIG-3 note B"], trace["source_identifiers"])  # v2.6.0 kept only FR-01
        self.assertEqual(["FR-01", "FIG-3 note B", "contract"], trace["tags"])
        self.assertEqual(["REQ-002"], notes["contextual_requirements"])
        removed, _ = adr_cases.traceability(
            previous, {"decisions": [], "requirements": ["REQ-002"],
                       "remove_requirements": [{"requirement": "REQ-001", "reason": "wrong rule"}]}, ledger, base)
        self.assertEqual(["REQ-002"], removed["requirement_refs"])
        self.assertEqual(["FIG-3 note B", "FR-02"], removed["source_identifiers"])

    def test_e_an_e2e_journey_keeps_its_classification(self) -> None:
        self.corpus({DUP_FILE: DUP_TEXT})
        payload = {
            "sources": [_source(DUP_FILE, "Formal decision on refusing expired invitations.")],
            "statements": [{"key": "S1", "source": DUP_FILE, "reference": "body",
                            "excerpt": "the user is told the invitation expired", "kind": "BUSINESS_RULE",
                            "status": "APPROVED", "authority_evidence": "Status: Accepted by the account product owner.",
                            "meaning": "An expired invitation is refused with an explanation.", "confidence": "HIGH",
                            "disposition": "DECISION"}],
            "decisions": [{"key": "D1", "official_id": "ADR-010", "statements": ["S1"], "relationship": "CHANGES",
                           "statement": "Refusing an expired invitation tells the user it expired.",
                           "affected_behavior": "expired invitation refusal",
                           "previous_authority": {"requirements": ["REQ-002"], "statement": "An expired invitation cannot be accepted."},
                           "claims": [{"claim": "The onboarding journey still ends with the member listed.",
                                       "disposition": "COVERED_BY_UPDATE", "cases": ["TC-012"]}]}],
            "test_cases": [{"test": "TC-012", "action": "UPDATE", "impact": "INDIRECT", "decisions": ["D1"],
                            "reason": "The journey now documents the refusal message for a late acceptance.",
                            "design_patch": {"priority_reason": "Onboarding is the core flow and its refusal path changed."},
                            "requirements": []}],
            "dimension_reviews": reviews("D1", {"E2E": {"disposition": "MATERIALIZED", "cases": ["TC-012"]}}),
        }
        prior = self.prior_procedure("TC-012")
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr.submit_analysis(self.run.run_dir, started["adr_run_id"], payload)
        adr.submit_procedures(self.run.run_dir, started["adr_run_id"],
                              {"procedures": [{"test": "TC-012", "patch": {"notes": ["Late acceptance shows the refusal."]}}]})
        adr.finalize_adr(self.run.run_dir, started["adr_run_id"])
        before = self.case(self.base, "TC-012")
        after = self.case(self.effective(started["adr_run_id"]), "TC-012")
        self.assertEqual("E2E", after["test_basis"])  # v2.6.0 rejected basis E2E outright
        self.assertEqual(before["composes"], after["composes"])
        self.assertEqual(before["e2e_stage_map"], after["e2e_stage_map"])
        self.assertEqual(before["steps"], after["steps"])
        self.assertEqual([s["action"] for s in prior["steps"]], [s["action"] for s in after["steps"]])

    def test_e_an_e2e_journey_cannot_silently_become_atomic(self) -> None:
        payload = analysis()
        payload["test_cases"][-1] = {"test": "TC-012", "action": "UPDATE", "impact": "INDIRECT", "decisions": ["D1"],
                                     "reason": "Rewritten as one atomic check.",
                                     "design_patch": {"basis": "ACCEPTANCE"}}
        self.assertIn("an E2E journey stays E2E", self.rejected(payload))


class CorrectionTests(MaintenanceCase):
    """A defective Test Case is corrected without inventing a business decision."""

    def correction(self, **extra) -> dict:
        case = {"test": "TC-004", "action": "CORRECT", "impact": "DIRECT", "decisions": ["D1"],
                "reason": "The negative test could pass even if acceptance never worked.",
                "intent": "TEST_DEFINITION_CORRECTION", "defects": ["MISSING_POSITIVE_CONTROL", "FALSE_PASS_RISK"], **extra}
        return _maintenance(QA_FILE, "Add a positive control: accept a valid invitation first, then check the expired one.",
                            "Status: Correction approved by the QA lead", "TC-004 gains a positive control.", [case])

    def positive_control(self) -> dict:
        prior = self.prior_procedure("TC-004")
        steps = [{"action": "Accept the valid invitation received by EMAIL_VALID.",
                  "expected_result": "EMAIL_VALID is listed as a member of the account."}, *prior["steps"]]
        data = [*prior["test_data"], {"name": "EMAIL_VALID", "description": "invited address with a valid invitation"}]
        return {"procedures": [{"test": "TC-004", "patch": {"steps": steps, "test_data": data}}]}

    def test_a_correction_keeps_identity_requirements_and_needs_no_behavior_decision(self) -> None:
        self.corpus({QA_FILE: QA_TEXT})
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr_id = started["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.correction())  # no dimension reviews, no claims
        adr.submit_procedures(self.run.run_dir, adr_id, self.positive_control())
        result = adr.finalize_adr(self.run.run_dir, adr_id)
        document = self.effective(adr_id)
        before, after = self.case(self.base, "TC-004"), self.case(document, "TC-004")
        self.assertEqual(before["requirement_refs"], after["requirement_refs"])
        self.assertEqual(before["source_identifiers"], after["source_identifiers"])
        self.assertEqual(len(before["steps"]) + 1, len(after["steps"]))
        self.assertEqual("canonical:TC-004", document["case_states"]["TC-004"]["export_key"])
        last = document["case_history"]["TC-004"][-1]
        self.assertEqual(("CORRECT", "TEST_DEFINITION_CORRECTION"), (last["action"], last["intent"]))
        self.assertIn("FALSE_PASS_RISK", last["defects"])
        self.assertEqual([], document["adr_requirements"])
        for case in self.base["cases"]:
            if case["id"] != "TC-004":
                self.assertEqual(adr.case_digest(case), adr.case_digest(self.case(document, case["id"])))
        package = json.loads((self.run.artifacts / "output" / "adr" / adr_id / "azure" /
                              "azure-adr-export-package.json").read_text(encoding="utf-8"))
        self.assertEqual(["canonical:TC-004"], [r["export_key"] for r in package["test_cases"]])
        self.assertEqual("CORRECT", package["test_cases"][0]["adr"]["action"])
        self.assertEqual(0, result["metrics"]["unaffected_cases_changed"])

    def test_an_unapproved_correction_request_changes_nothing(self) -> None:
        self.corpus({QA_FILE: NOT_APPROVED_TEXT})
        payload = self.correction()
        payload["statements"][0].update(status="PROPOSED", authority_evidence=None)
        payload["decisions"][0]["key"] = "D1"
        self.assertIn("needs an APPROVED MAINTAINS_TEST_SUITE decision", self.rejected(payload))

    def test_correction_approval_is_never_authority_to_change_behavior(self) -> None:
        self.corpus({QA_FILE: QA_TEXT})
        payload = self.correction()
        payload["test_cases"][0].update(action="UPDATE", design_patch={"title": "Expired invitation is refused"})
        for key in ("intent", "defects"):
            payload["test_cases"][0].pop(key)
        self.assertIn("needs an APPROVED decision that changes behavior", self.rejected(payload))

    def test_correcting_the_oracle_must_cite_the_cases_own_authority(self) -> None:
        self.corpus({QA_FILE: QA_TEXT})
        patch = {"expected": "The acceptance is refused and the invitation stays expired."}
        errors = self.rejected(self.correction(design_patch=patch))
        self.assertIn("authority_refs must name the case's own requirement", errors)
        errors = self.rejected(self.correction(design_patch=patch, authority_refs=["REQ-004"]))
        self.assertIn("authority_refs must name the case's own requirement", errors)
        readiness = self.correction(design_patch=patch)
        readiness["test_cases"][0].update(intent="READINESS_UPDATE", defects=[])
        self.assertIn("READINESS_UPDATE cannot change", self.rejected(readiness))


class RetraceTests(MaintenanceCase):
    """B: an incorrect requirement relationship can be removed, explicitly and with its reason."""

    def retrace(self, cases) -> dict:
        return _maintenance(TRACE_FILE, "Remove the UC-01 trace from TC-012.", "Status: Approved by the QA lead.",
                            "The UC-01 trace of TC-012 is removed.", cases)

    def test_a_wrong_trace_is_removed_and_nothing_else_changes(self) -> None:
        self.corpus({TRACE_FILE: TRACE_TEXT})
        payload = self.retrace([{"test": "TC-012", "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"],
                                 "reason": "The journey does not verify the member list rule.",
                                 "remove_requirements": [{"requirement": "REQ-005",
                                                          "reason": "TC-008 verifies the member list rule, not the journey"}]}])
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr.submit_analysis(self.run.run_dir, started["adr_run_id"], payload)
        adr.submit_procedures(self.run.run_dir, started["adr_run_id"], {"procedures": []})
        adr.finalize_adr(self.run.run_dir, started["adr_run_id"])
        before, after = self.case(self.base, "TC-012"), self.case(self.effective(started["adr_run_id"]), "TC-012")
        self.assertEqual(["REQ-001", "REQ-002"], after["requirement_refs"])
        self.assertEqual(["FR-01", "FR-02"], after["source_identifiers"])
        for field in ("steps", "preconditions", "test_data", "composes", "e2e_stage_map", "test_basis"):
            self.assertEqual(before[field], after[field])

    def test_a_removal_cannot_leave_a_requirement_uncovered_or_be_unexplained(self) -> None:
        self.corpus({TRACE_FILE: TRACE_TEXT})
        orphan = self.retrace([
            {"test": test, "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"], "reason": "Wrong trace.",
             "remove_requirements": [{"requirement": "REQ-005", "reason": "the rule is verified elsewhere"}]}
            for test in ("TC-008", "TC-012")])
        self.assertIn("leaves it with no Test Case", self.rejected(orphan))
        terse = self.retrace([{"test": "TC-012", "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"],
                               "reason": "Wrong trace.", "remove_requirements": [{"requirement": "REQ-005"}]}])
        self.assertIn("requires a reason", self.rejected(terse))
        absent = self.retrace([{"test": "TC-012", "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"],
                                "reason": "Wrong trace.", "remove_requirements": [
                                    {"requirement": "REQ-004", "reason": "the case never covered it"}]}])
        self.assertIn("which the case does not reference", self.rejected(absent))


class ConsolidationTests(MaintenanceCase):
    """G: an approved consolidation retires a duplicate into a survivor, keeping every reference."""

    def create_duplicate(self) -> str:
        self.corpus({DUP_FILE: DUP_TEXT})
        payload = {
            "sources": [_source(DUP_FILE, "Formal decision on refusing expired invitations.")],
            "statements": [{"key": "S1", "source": DUP_FILE, "reference": "body",
                            "excerpt": "Accepting an expired invitation is refused", "kind": "BUSINESS_RULE",
                            "status": "APPROVED", "authority_evidence": "Status: Accepted by the account product owner.",
                            "meaning": "An expired invitation cannot be accepted.", "confidence": "HIGH",
                            "disposition": "DECISION"}],
            "decisions": [{"key": "D1", "official_id": "ADR-010", "statements": ["S1"], "relationship": "ADDS_BEHAVIOR",
                           "statement": "Accepting an expired invitation is refused.",
                           "affected_behavior": "expired invitation refusal",
                           "claims": [{"claim": "An expired invitation cannot be accepted.", "disposition": "NEW_TEST",
                                       "cases": ["N1"]}]}],
            "test_cases": [{"key": "N1", "action": "CREATE", "impact": "DIRECT", "decisions": ["D1"],
                            "reason": "The decision restates refusal of expired invitations.",
                            "requirements": ["REQ-002", "REQ-001"],
                            "design": {"title": "Expired invitation is refused at acceptance", "family": "Invitations",
                                       "objective": "Verify that accepting an expired invitation is refused.",
                                       "actor": "invited user", "state": "an invitation whose expiry window has passed",
                                       "trigger": "accept the invitation",
                                       "expected": "The acceptance is refused and the user is not added as a member.",
                                       "failure_domain": "expired invitation acceptance", "priority": "HIGH",
                                       "priority_reason": "Expired invitations must not grant access.",
                                       "primary_type": "NEGATIVE", "basis": "ACCEPTANCE"}}],
            "dimension_reviews": reviews("D1", {"NEGATIVE": {"disposition": "MATERIALIZED", "cases": ["N1"]}}),
        }
        steps = [{"action": "Open the invitation link received by EMAIL_OLD.", "expected_result": "The invitation page loads."},
                 {"action": "Accept the invitation.",
                  "expected_result": "The acceptance is refused and the user is not added as a member."}]
        proc = {"procedures": [{"test": "N1", "preconditions": ["The invitation of EMAIL_OLD to ACCOUNT_A has expired."],
                                "test_data": [{"name": "EMAIL_OLD", "description": "invited address with an expired invitation"},
                                              {"name": "ACCOUNT_A", "description": "account with free seats"}],
                                "steps": steps, "evidence_refs": [{"source": DUP_FILE, "reference": "body"}],
                                "automation": {"suitability": "MEDIUM", "layer": "UI", "tool_hint": "NONE"},
                                "unknowns": [{"kind": "MISSING_FIXTURE", "detail": "a seeded expired invitation is needed"}]}]}
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr.submit_analysis(self.run.run_dir, started["adr_run_id"], payload)
        adr.submit_procedures(self.run.run_dir, started["adr_run_id"], proc)
        adr.finalize_adr(self.run.run_dir, started["adr_run_id"])
        return started["adr_run_id"]

    def merge(self, cases) -> dict:
        return _maintenance(MERGE_FILE, "TC-013 and TC-004 test the same behavior",
                            "Status: Consolidation approved by the QA lead.", "TC-013 is consolidated into TC-004.", cases)

    def entry(self, test="TC-013", survivor="TC-004", **extra) -> dict:
        return {"test": test, "action": "CONSOLIDATE", "impact": "DIRECT", "decisions": ["D1"], "survivor": survivor,
                "reason": "Both cases verify the refusal of an expired invitation.",
                "equivalence": "same invited user, same expired invitation, same acceptance, same refusal", **extra}

    def test_a_duplicate_is_retired_into_its_survivor_with_every_reference(self) -> None:
        self.create_duplicate()
        before_base = adr.resolve_base(self.run.run_dir)
        self.corpus({DUP_FILE: DUP_TEXT, MERGE_FILE: MERGE_TEXT})
        started = adr.start_adr(self.run.run_dir, self.run.corpus)
        adr_id = started["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, self.merge([self.entry()]))
        adr.submit_procedures(self.run.run_dir, adr_id, {"procedures": []})
        result = adr.finalize_adr(self.run.run_dir, adr_id)
        document = self.effective(adr_id)
        state = document["case_states"]["TC-013"]
        self.assertEqual(("CONSOLIDATED", "TC-004"), (state["state"], state["consolidated_into"]))
        self.assertEqual([{"id": "TC-013", "export_key": "adr:TC-013", "adr_run_id": adr_id}],
                         document["case_states"]["TC-004"]["aliases"])
        survivor, before = self.case(document, "TC-004"), self.case(before_base, "TC-004")
        self.assertIn("REQ-001", survivor["requirement_refs"])
        self.assertEqual(before["steps"], survivor["steps"])
        self.assertEqual(adr.case_digest(self.case(before_base, "TC-013")), adr.case_digest(self.case(document, "TC-013")))
        self.assertEqual("ABSORB", document["case_history"]["TC-004"][-1]["action"])
        package = json.loads((self.run.artifacts / "output" / "adr" / adr_id / "azure" /
                              "azure-adr-export-package.json").read_text(encoding="utf-8"))
        self.assertEqual(["canonical:TC-004"], [r["export_key"] for r in package["test_cases"]])
        self.assertEqual("NONE_KEEP_HISTORY", package["consolidation_proposals"][0]["remote_action"])
        self.assertEqual(0, package["diagnostics"]["delete_operations"])
        # the survivor declares the retired key in FTD_METADATA_V1, as FTE's re-execution planner reads it
        survivor_record = package["test_cases"][0]
        self.assertEqual({"change_kind": "ABSORB", "retired_aliases": ["adr:TC-013"]}, survivor_record["adr"]["maintenance"])
        payload = ado.map_test_case({**survivor_record, "id": survivor_record["export_key"],
                                     "tags": survivor_record["execution_tags"]})
        metadata = ado.read_ftd_metadata(adr_azure.adr_fields(survivor_record, payload)["System.Description"])
        self.assertEqual("FTD_METADATA_V1", metadata["schema"])
        self.assertEqual(["adr:TC-013"], metadata["maintenance"]["retired_aliases"])
        self.assertEqual(0, result["metrics"]["unaffected_cases_changed"])
        # a retired case can no longer be acted on
        self.corpus({DUP_FILE: DUP_TEXT, MERGE_FILE: MERGE_TEXT, QA_FILE: QA_TEXT})
        again = _maintenance(QA_FILE, "Add a positive control: accept a valid invitation first, then check the expired one.",
                             "Status: Correction approved by the QA lead", "TC-013 gains a positive control.",
                             [{"test": "TC-013", "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"],
                               "reason": "Late retrace.", "requirements": ["REQ-003"]}])
        self.assertIn("already superseded", self.rejected(again))

    def test_invalid_consolidations_are_refused(self) -> None:
        self.create_duplicate()
        self.corpus({DUP_FILE: DUP_TEXT, MERGE_FILE: MERGE_TEXT})
        cycle = self.merge([self.entry(), self.entry(test="TC-004", survivor="TC-013")])
        self.assertIn("no chains or cycles", self.rejected(cycle))
        distinct = self.merge([self.entry(test="TC-009", survivor="TC-010")])
        self.assertIn("differ in primary_type", self.rejected(distinct))
        composed = self.merge([self.entry(test="TC-001", survivor="TC-003")])
        self.assertIn("dangling stage", self.rejected(composed))
        vague = self.merge([self.entry(equivalence="similar")])
        self.assertIn("similar wording is not equivalence", self.rejected(vague))
        itself = self.merge([self.entry(survivor="TC-013")])
        self.assertIn("into itself", self.rejected(itself))


class MultiRoundMaintenanceTests(MaintenanceCase):
    """CORRECT, RETRACE, a new case and CONSOLIDATE in four successive rounds over one suite: each round
    keeps what the earlier rounds did, touches nothing else, and the lineage reaches the executor."""

    create_duplicate = ConsolidationTests.create_duplicate
    merge = ConsolidationTests.merge
    entry = ConsolidationTests.entry

    def round(self, files: dict[str, str], analysis_payload: dict, procedures_payload: dict | None = None) -> str:
        self.corpus(files)
        adr_id = adr.start_adr(self.run.run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(self.run.run_dir, adr_id, analysis_payload)
        adr.submit_procedures(self.run.run_dir, adr_id, procedures_payload or {"procedures": []})
        result = adr.finalize_adr(self.run.run_dir, adr_id)
        self.assertEqual(0, result["metrics"]["unaffected_cases_changed"], adr_id)
        return adr_id

    def test_four_rounds_keep_every_earlier_change_and_the_lineage(self) -> None:
        import handoff  # local: the executor view of the final round

        correction = CorrectionTests.correction(self)
        r1 = self.round({QA_FILE: QA_TEXT}, correction, CorrectionTests.positive_control(self))
        corrected = self.case(self.effective(r1), "TC-004")

        retrace = RetraceTests.retrace(self, [{
            "test": "TC-012", "action": "RETRACE", "impact": "DIRECT", "decisions": ["D1"],
            "reason": "The journey does not verify the member list rule.",
            "remove_requirements": [{"requirement": "REQ-005", "reason": "TC-008 verifies the member list rule"}]}])
        r2 = self.round({QA_FILE: QA_TEXT, TRACE_FILE: TRACE_TEXT}, retrace)
        after_r2 = self.effective(r2)
        self.assertEqual(corrected, self.case(after_r2, "TC-004"))
        self.assertNotIn("REQ-005", self.case(after_r2, "TC-012")["requirement_refs"])

        # round 3 adds a duplicate of the corrected case; round 4 retires it into the survivor
        r3 = self.create_duplicate()
        self.assertNotIn("REQ-005", self.case(self.effective(r3), "TC-012")["requirement_refs"])
        r4 = self.round({DUP_FILE: DUP_TEXT, MERGE_FILE: MERGE_TEXT}, self.merge([self.entry()]))
        final = self.effective(r4)

        survivor = self.case(final, "TC-004")
        self.assertEqual(corrected["steps"], survivor["steps"])  # the correction survives consolidation
        self.assertNotIn("REQ-005", self.case(final, "TC-012")["requirement_refs"])  # the retrace survives too
        self.assertEqual(["CORRECT", "ABSORB"], [h["action"] for h in final["case_history"]["TC-004"]
                                                 if h["action"] in ("CORRECT", "ABSORB")])
        self.assertEqual("RETRACE", final["case_history"]["TC-012"][-1]["action"])
        self.assertEqual("CONSOLIDATED", final["case_states"]["TC-013"]["state"])
        for case in self.base["cases"]:
            if case["id"] not in ("TC-004", "TC-012"):
                self.assertEqual(adr.case_digest(case), adr.case_digest(self.case(final, case["id"])), case["id"])

        package = handoff.build_handoff(self.run.run_dir, r4)
        cases = {c["case_id"]: c for c in package["test_cases"]}
        self.assertEqual(["CORRECT", "ABSORB"], [m["action"] for m in cases["TC-004"]["lineage"]["maintenance"]
                                                 if m["action"] in ("CORRECT", "ABSORB")])
        self.assertEqual("RETRACE", cases["TC-012"]["lineage"]["maintenance"][-1]["action"])
        self.assertTrue(cases["TC-013"]["execution"]["retired"])


if __name__ == "__main__":
    unittest.main()
