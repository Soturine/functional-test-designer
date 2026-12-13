"""Mandatory second pass: evaluated dimensions, checklists, semantic coverage, E2E."""

from __future__ import annotations

import json
import unittest

from support import PackRun, candidate

from common import StageError


def expansion(pack):
    return pack["stages"]["expansion"]


class ExpansionStageTests(unittest.TestCase):
    def reach_expansion(self, name, mutate=None):
        run = PackRun(name, mutate)
        self.addCleanup(run.close)
        run.through("design")
        return run

    def test_operator_error_discovery_produces_candidates(self) -> None:  # 7
        run = self.reach_expansion("logistics-storage")
        result = run.submit("expansion")
        self.assertEqual("procedures", result["next_stage"])
        run.submit("procedures")
        import pipeline
        final = pipeline.finalize_run(run.run_dir, ["JSON", "DIAGNOSTICS"])
        summary = {item["dimension"]: item for item in run.output("test-cases.json")["expansion_summary"]}
        self.assertEqual(3, summary["OPERATOR_ERROR"]["candidates_considered"])
        self.assertEqual(1, summary["OPERATOR_ERROR"]["materialized"])
        self.assertEqual(1, final["metrics"]["by_dimension"]["OPERATOR_ERROR"])

    def test_zero_operator_error_candidates_requires_an_evaluation(self) -> None:  # 8
        def skip(pack):
            expansion(pack)["dimensions"] = [d for d in expansion(pack)["dimensions"] if d["dimension"] != "OPERATOR_ERROR"]
        run = self.reach_expansion("saas-accounts", skip)
        with self.assertRaisesRegex(StageError, "dimensions were not evaluated: OPERATOR_ERROR"):
            run.submit("expansion")

    def test_zero_operator_error_candidates_is_valid_after_evaluation(self) -> None:  # 8
        def none_apply(pack):
            record = next(d for d in expansion(pack)["dimensions"] if d["dimension"] == "OPERATOR_ERROR")
            record["candidates"] = []
            record["patterns_reviewed"] = [{"items": [
                "WRONG_RESOURCE", "WRONG_ASSOCIATION", "WRONG_ACTOR", "WRONG_STATE", "WRONG_SEQUENCE", "REPEATED_ACTION",
                "OMITTED_ACTION", "STALE_OPERATION", "PARTIAL_OPERATION", "CROSS_CONTEXT_MISTAKE",
                "PHYSICAL_DIGITAL_MISMATCH", "WRONG_ACKNOWLEDGEMENT", "MANUAL_AFTER_AUTOMATIC", "ABANDONED_OPERATION",
            ], "status": "NOT_APPLICABLE", "reason": "readings arrive from sensors without human data entry in this scope"}]
            record["summary"] = "Human interaction was evaluated and is limited to acknowledgement, covered by authorization tests."
        run = self.reach_expansion("iot-line-monitoring", none_apply)
        self.assertTrue(run.submit("expansion")["recorded"])

    def test_every_operator_pattern_must_be_evaluated(self) -> None:  # 8
        def partial(pack):
            record = next(d for d in expansion(pack)["dimensions"] if d["dimension"] == "OPERATOR_ERROR")
            record["patterns_reviewed"] = record["patterns_reviewed"][:1]
        run = self.reach_expansion("saas-accounts", partial)
        with self.assertRaisesRegex(StageError, "OPERATOR_ERROR patterns_reviewed did not evaluate"):
            run.submit("expansion")

    def test_chaos_evaluates_failure_surfaces_even_when_none_materialize(self) -> None:  # 9
        run = self.reach_expansion("aerospace-inspection")
        self.assertTrue(run.submit("expansion")["recorded"])

        def missing(pack):
            next(d for d in expansion(pack)["dimensions"] if d["dimension"] == "CHAOS").pop("surfaces_reviewed")
        other = self.reach_expansion("aerospace-inspection", missing)
        with self.assertRaisesRegex(StageError, "CHAOS surfaces_reviewed did not evaluate"):
            other.submit("expansion")

    def test_already_covered_requires_semantic_compatibility(self) -> None:  # 10
        def unrelated(pack):
            item = candidate(pack, "STATE_TRANSITION", "S1")
            item["intent"] = {"actor": "Owner", "state": "account with free seats", "trigger": "owner exports the audit log",
                              "failure_domain": "audit export format", "expected": "a CSV file is downloaded"}
        run = self.reach_expansion("saas-accounts", unrelated)
        with self.assertRaisesRegex(StageError, r"S1 is not semantically covered by \['T3'\]"):
            run.submit("expansion")

    def test_unrelated_test_asset_cannot_map_to_a_generic_test(self) -> None:  # 11
        def generic(pack):
            assets = expansion(pack)["test_assets"]
            index = next(i for i, a in enumerate(assets) if a["asset"].endswith("::test_fourth_refund_is_rejected"))
            assets[index] = {
                "asset": assets[index]["asset"], "disposition": "ALREADY_COVERED_BY", "covered_by": ["T1"],
                "intent": assets[index]["intent"],
            }
        run = self.reach_expansion("api-refunds", generic)
        with self.assertRaisesRegex(StageError, "test_fourth_refund_is_rejected is not semantically covered"):
            run.submit("expansion")

    def test_every_discovered_test_asset_needs_a_disposition(self) -> None:
        def forget(pack):
            expansion(pack)["test_assets"].pop()
        run = self.reach_expansion("api-refunds", forget)
        with self.assertRaisesRegex(StageError, "1 discovered test asset behavior"):
            run.submit("expansion")

    def test_e2e_stage_must_map_the_composed_atomic_behavior(self) -> None:  # 19
        def wrong_stage(pack):
            stage = candidate(pack, "E2E", "E1")["test"]["stages"][1]
            stage["test"] = "T6"
        run = self.reach_expansion("saas-accounts", wrong_stage)
        with self.assertRaisesRegex(StageError, "stage 2 does not map to the behavior of T6"):
            run.submit("expansion")

    def test_e2e_needs_at_least_two_distinct_atomic_stages(self) -> None:  # 19
        def single(pack):
            test = candidate(pack, "E2E", "E1")["test"]
            test["stages"] = test["stages"][:1]
        run = self.reach_expansion("iot-line-monitoring", single)
        with self.assertRaisesRegex(StageError, "at least two distinct atomic stages"):
            run.submit("expansion")

    def test_every_use_case_gets_a_journey_disposition(self) -> None:  # 23 (journeys)
        def drop(pack):
            record = next(d for d in expansion(pack)["dimensions"] if d["dimension"] == "E2E")
            record["candidates"] = []
        run = self.reach_expansion("erp-sales-orders", drop)
        with self.assertRaisesRegex(StageError, "use case CU-01 has no E2E journey disposition"):
            run.submit("expansion")

    def test_derived_tests_need_an_authority_oracle(self) -> None:
        def implementation_oracle(pack):
            candidate(pack, "BOUNDARY", "B1")["test"]["oracle_source"] = {"source": "src/invitations.py", "reference": "invite"}
        run = self.reach_expansion("saas-accounts", implementation_oracle)
        with self.assertRaisesRegex(StageError, "DERIVED and needs oracle_source in Functional Authority"):
            run.submit("expansion")


class ImplementationTestAssetTests(unittest.TestCase):
    """Existing tests below an implementation selection challenge the suite; they keep
    the implementation role and never become authority."""

    @staticmethod
    def as_implementation(pack):
        for source in pack["sources"].values():
            if source["role"] == "TEST_ASSET":
                source["role"] = "IMPLEMENTATION_EVIDENCE"

    def check(self, name: str) -> None:
        explicit = PackRun(name)
        self.addCleanup(explicit.close)
        explicit_assets = explicit.start()["test_assets"]
        run = PackRun(name, self.as_implementation)
        self.addCleanup(run.close)
        started = run.start()
        self.assertGreater(started["test_assets"], 0)
        self.assertEqual(explicit_assets, started["test_assets"])
        state = json.loads((run.run_dir / "sources.json").read_text(encoding="utf-8"))
        roles = {record["path"]: record["role"] for record in state["records"]}
        for asset in state["test_assets"]:
            self.assertEqual("IMPLEMENTATION_EVIDENCE", asset["source_role"])
            self.assertEqual("IMPLEMENTATION_EVIDENCE", roles[asset["source"]])
        authority_sources = {item["source"] for item in state["authority_index"]}
        self.assertTrue(authority_sources)
        self.assertFalse({a["source"] for a in state["test_assets"]} & authority_sources)
        run.submit("design")
        run.submit("expansion")
        result = json.loads((run.run_dir / "stages" / "expansion.result.json").read_text(encoding="utf-8"))
        challenge = result["test_asset_challenge"]
        self.assertEqual(started["test_assets"], len(challenge))
        self.assertTrue(all(item["source_role"] == "IMPLEMENTATION_EVIDENCE" for item in challenge))

    def test_saas_tests_inside_implementation_are_challenged(self) -> None:
        self.check("saas-accounts")

    def test_refund_api_tests_inside_implementation_are_challenged(self) -> None:
        self.check("api-refunds")

    def test_expansion_tests_cite_each_evidence_reference_once(self) -> None:
        # A promotion without its own oracle_source uses the asset itself as oracle; the
        # asset reference must then be cited once, not twice.
        def asset_as_oracle(pack):
            for item in pack["stages"]["expansion"]["test_assets"]:
                if item["disposition"] == "PROMOTE_CHARACTERIZATION":
                    item["test"].pop("oracle_source", None)
        run = PackRun("api-refunds", asset_as_oracle)
        self.addCleanup(run.close)
        run.through("expansion")
        result = json.loads((run.run_dir / "stages" / "expansion.result.json").read_text(encoding="utf-8"))
        for test in result["tests"]:
            keys = [json.dumps(ref, sort_keys=True) for ref in test["source_refs"]]
            self.assertEqual(len(keys), len(set(keys)), test["key"])
        self.assertTrue(any(item["disposition"].startswith("PROMOTE") for item in result["test_asset_challenge"]))

    def test_undispositioned_implementation_side_test_is_rejected(self) -> None:
        def mutate(pack):
            self.as_implementation(pack)
            pack["stages"]["expansion"]["test_assets"].pop()
        run = PackRun("saas-accounts", mutate)
        self.addCleanup(run.close)
        run.through("design")
        with self.assertRaisesRegex(StageError, "1 discovered test asset behavior"):
            run.submit("expansion")



class GuidanceAccountabilityTests(unittest.TestCase):
    """Guidance from the instructions file must end with an explicit disposition. It is never
    authority and never forces a Test Case."""

    REQUEST = {"guidance": ["Explore sustained load and bursts on invitations."],
               "seeds": [{"text": "Follow the invitation flow from invite to acceptance.", "section": "Main flow"}],
               "source_order": [], "effective": {}}

    def reach(self, dispositions=None):
        import pipeline
        from pathlib import Path as _Path
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        result = pipeline.start_run(
            workspace=run.workspace, artifact_root=run.artifacts, run_id=run.pack["name"],
            sources_selected=[{"path": path, "role": item["role"]} for path, item in run.pack["sources"].items()],
            locale=run.pack.get("locale"), request_text=run.pack.get("request", ""), reading={"strategy": "SEQUENTIAL"},
            normalized_request=self.REQUEST)
        run.run_dir = _Path(result["run_dir"])
        run.submit("design")
        if dispositions is not None:
            run.pack["stages"]["expansion"]["guidance_dispositions"] = dispositions
        return run

    LOAD = "instructions.md#guidance-001"
    FLOW = "instructions.md#seed-001"

    def test_unanswered_guidance_is_rejected(self) -> None:
        run = self.reach()
        with self.assertRaisesRegex(StageError, r"2 instructions guidance item\(s\) have no disposition"):
            run.submit("expansion")

    def test_explored_is_not_an_answer_without_cases_a_question_or_a_reason(self) -> None:
        run = self.reach([{"item": self.LOAD, "disposition": "MATERIALIZED"},
                          {"item": self.FLOW, "disposition": "USED_FOR_ORDERING"}])
        with self.assertRaises(StageError) as raised:
            run.submit("expansion")
        text = str(raised.exception)
        self.assertIn("MATERIALIZED must name the tests that exercise it", text)
        self.assertIn("USED_FOR_ORDERING needs a reason", text)

    def test_a_question_disposition_needs_a_real_question(self) -> None:
        run = self.reach([{"item": self.LOAD, "disposition": "QUESTION_REQUIRED", "question": "Q-NOPE"},
                          {"item": self.FLOW, "disposition": "USED_FOR_ORDERING",
                           "reason": "orders the invitation cases along the flow"}])
        with self.assertRaisesRegex(StageError, "QUESTION_REQUIRED must name a known Question"):
            run.submit("expansion")

    def test_accounted_guidance_is_published_without_changing_the_test_case_count(self) -> None:
        import pipeline
        baseline = PackRun("saas-accounts")
        self.addCleanup(baseline.close)
        baseline.finalize(("JSON",))
        run = self.reach([
            {"item": self.LOAD, "disposition": "ALREADY_COVERED", "tests": ["D2"]},
            {"item": self.FLOW, "disposition": "USED_FOR_ORDERING", "reason": "orders the invitation cases along the flow"}])
        run.submit("expansion")
        run.submit("procedures")
        pipeline.finalize_run(run.run_dir, ["JSON"])
        index = run.output("test-cases.json")
        self.assertEqual(len(baseline.output("test-cases.json")["test_cases"]), len(index["test_cases"]))
        load = next(d for d in index["guidance_dispositions"] if d["item"] == self.LOAD)
        self.assertEqual(("ALREADY_COVERED", 1), (load["disposition"], len(load["test_refs"])))
        self.assertTrue(load["test_refs"][0].startswith("TC-"))

    def test_runs_without_instructions_need_no_dispositions(self) -> None:
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        run.finalize(("JSON",))
        self.assertNotIn("guidance_dispositions", run.output("test-cases.json"))


if __name__ == "__main__":
    unittest.main()


class OppositeOutcomeCoverageTests(unittest.TestCase):
    """Shared words are not shared meaning (v2.6.0). Negation words are stopwords for the overlap
    scores, so before v2.6.0 an outcome and its negation scored 1.0 and ALREADY_COVERED accepted
    the opposite behavior as covered."""

    TARGET = {"actor": "Owner", "state": "account with free seats", "trigger": "owner submits an invitation",
              "failure_domain": "invitation creation", "expected": "A pending invitation is created for the email."}

    def alignment(self, **changes):
        import expansion as stage
        return stage.intent_alignment({**self.TARGET, **changes}, self.TARGET)

    def test_an_opposite_outcome_with_the_same_words_is_not_coverage(self) -> None:
        for expected in ("No pending invitation is created for the email.",
                         "A pending invitation is not created for the email.",
                         "A pending invitation can't be created for the email."):
            with self.subTest(expected=expected):
                result = self.alignment(expected=expected, failure_domain="invitation creation refused")
                self.assertFalse(result["aligned"])
                self.assertIn("expected_polarity", result["misaligned_fields"])

    def test_portuguese_and_spanish_negations_are_recognized(self) -> None:
        import expansion as stage
        pt = {"actor": "vendedor", "state": "pedido aberto", "trigger": "vendedor emite o pedido",
              "failure_domain": "emissao do pedido", "expected": "O pedido e emitido com numero unico."}
        self.assertFalse(stage.intent_alignment({**pt, "expected": "O pedido nao e emitido com numero unico."}, pt)["aligned"])
        es = {**pt, "expected": "El pedido se emite con numero unico."}
        self.assertFalse(stage.intent_alignment({**es, "expected": "El pedido no se emite con numero unico."}, es)["aligned"])

    def test_same_polarity_and_differently_worded_equivalents_still_align(self) -> None:
        self.assertTrue(self.alignment()["aligned"])
        double = self.alignment(expected="A pending invitation is never not created for the email.")
        self.assertTrue(double["expected_polarity_match"])  # multiple markers do not establish a contradiction
        import expansion as stage
        # The frozen api-refunds case: "only one refund exists" and "no second refund exists" agree.
        refund = {"actor": "API client operator", "state": "refund already created", "trigger": "the client repeats the request",
                  "failure_domain": "idempotent creation", "expected": "The API returns the original response and no second refund exists."}
        self.assertTrue(stage.intent_alignment(
            {**refund, "expected": "the original response is returned and only one refund exists"}, refund)["aligned"])

    def test_a_pack_cannot_claim_its_happy_path_covers_the_opposite_outcome(self) -> None:
        def flip(pack):
            entry = candidate(pack, "STATE_TRANSITION", "S1")
            entry["intent"]["expected"] = "The user does not join the account with the Member role."
        run = PackRun("saas-accounts", flip)
        self.addCleanup(run.close)
        run.through("design")
        with self.assertRaises(StageError) as caught:
            run.submit("expansion")
        self.assertIn("expected_polarity", " ".join(caught.exception.errors))


class CoverageAlignmentTests(unittest.TestCase):
    """v2.8.0: word overlap is a first signal, not the judgement. A correct coverage claim worded
    differently from its covering test is accepted when the agent states how the covering test's
    expected result observes the candidate's, naming both; it is surfaced for the reviewer. A
    generic statement connects nothing, and no statement excuses an opposite outcome."""

    REWORDED = "EMAIL_NEW appears in the people list of the account labelled Member"

    def submit(self, expected, alignment=None, **intent):
        def change(pack):
            entry = candidate(pack, "STATE_TRANSITION", "S1")
            entry["intent"]["expected"] = expected
            entry["intent"].update(intent)
            if alignment is not None:
                entry["coverage_alignment"] = alignment
        run = PackRun("saas-accounts", change)
        self.addCleanup(run.close)
        run.through("design")
        return run

    def test_a_different_wording_alone_is_refused_with_the_way_out(self) -> None:
        with self.assertRaisesRegex(StageError, r"S1 is not semantically covered .*coverage_alignment"):
            self.submit(self.REWORDED).submit("expansion")

    def test_an_oracle_alignment_cannot_replace_an_incompatible_trigger(self) -> None:
        statement = "joining the account with the Member role is what puts EMAIL_NEW in its people list as Member"
        with self.assertRaisesRegex(StageError, r"S1 is not semantically covered .*trigger"):
            self.submit(self.REWORDED, statement, trigger="Archive an old invoice").submit("expansion")

    def test_a_grounded_statement_credits_the_coverage_and_is_surfaced(self) -> None:
        statement = "joining the account with the Member role is what puts EMAIL_NEW in its people list as Member"
        result = self.submit(self.REWORDED, statement).submit("expansion")
        self.assertTrue(result["recorded"])
        self.assertTrue(any(w.startswith("COVERAGE_ALIGNED_BY_AGENT: STATE_TRANSITION candidate S1") for w in result["warnings"]))

    def test_a_generic_statement_is_not_evidence(self) -> None:
        with self.assertRaisesRegex(StageError, "S1 is not semantically covered"):
            self.submit(self.REWORDED, "the existing test already covers this scenario completely").submit("expansion")

    def test_no_statement_excuses_the_opposite_outcome(self) -> None:
        statement = "the user joins the account with the Member role, so the Member role check is the same"
        with self.assertRaises(StageError) as caught:
            self.submit("The user does not join the account with the Member role.", statement).submit("expansion")
        self.assertIn("expected_polarity", " ".join(caught.exception.errors))


class ExternalSeedIdentityTests(GuidanceAccountabilityTests):
    """A seed handed over by another tool (a PBD handoff 1.1 puts the canonical criterion id at the
    start of the seed) is published verbatim, so the other tool can join its ids back by exact token.
    The seed stays context: it never becomes authority and links nothing by title or order."""

    SEED = "[PBD-AC-B4GAJDQFPQP1 · CA-01] um leitor com 3 empréstimos ativos — o empréstimo é recusado"
    REQUEST = {"guidance": ["Explore sustained load and bursts on invitations."],
               "seeds": [{"text": SEED, "section": "Emprestar livros no balcão"}],
               "source_order": [], "effective": {}}

    def test_the_seed_text_and_its_canonical_id_survive_byte_for_byte(self) -> None:
        import pipeline
        run = self.reach([{"item": self.LOAD, "disposition": "ALREADY_COVERED", "tests": ["D2"]},
                          {"item": self.FLOW, "disposition": "NOT_APPLICABLE_WITH_REASON",
                           "reason": "the seed describes a library loan, which no selected source defines"}])
        run.submit("expansion")
        run.submit("procedures")
        pipeline.finalize_run(run.run_dir, ["JSON"])
        seed = next(d for d in run.output("test-cases.json")["guidance_dispositions"] if d["item"] == self.FLOW)
        self.assertEqual(self.SEED, seed["text"])
        self.assertEqual(([], "NOT_APPLICABLE_WITH_REASON"), (seed["test_refs"], seed["disposition"]))
