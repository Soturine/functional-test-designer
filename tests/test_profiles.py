"""Front T (addendum rev. 2): generation profiles as separate axes, applied directly by the model.
The default stays the legacy contract; a consolidating profile keeps every claim witnessed by its
own step and verdict; unimplemented scopes are refused instead of silently narrowing coverage."""
from __future__ import annotations

import copy
import unittest

from support import PackRun, by_key
from common import StageError
import instructions
import profiles


def consolidate_transfer(pack, granularity="BALANCED", kind="SAME_ACTION_OBSERVATIONS", claim_steps=None):
    """One transfer, two observations (pallet at destination, origin free): T2 + T3 as one case."""
    pack["profile"] = {"granularity": granularity, "modality": "MANUAL", "design_scope": "FULL"}
    for procedure in pack["stages"]["procedures"]["procedures"]:  # T07: people run it, so say how to get each fixture
        for row in procedure["test_data"]:
            row.setdefault("how_to_obtain", "No cadastro do armazém, filtrar pelo estado descrito e escolher um registro")
    design = pack["stages"]["design"]
    t2, t3 = by_key(design["tests"], "T2"), by_key(design["tests"], "T3")
    t2["claims"] = ["C2", "C3"]
    t2["expected"] = "O palete fica na posição de destino; a posição de origem fica livre."
    t2["consolidation"] = {
        "kind": kind, "continue_after_failure": True,
        "rationale": "a mesma transferência produz as duas observações sem nova preparação",
        "failure_note": "se o palete não chegar ao destino, a verificação da origem continua informativa",
        "checks": [{"claim": "C2", "failure_domain": t2["failure_domain"], "expected": "O palete fica na posição de destino."},
                   {"claim": "C3", "failure_domain": t3["failure_domain"], "expected": t3["expected"]}]}
    design["tests"] = [t for t in design["tests"] if t["key"] != "T3"]
    procedures = pack["stages"]["procedures"]["procedures"]
    t2p, t3p = (next(p for p in procedures if p["test"] == key) for key in ("T2", "T3"))
    t2p["steps"] = t2p["steps"] + [copy.deepcopy(t3p["steps"][-1])]
    t2p["claim_steps"] = {"C2": 2, "C3": 3} if claim_steps is None else claim_steps
    t2p["oracle_step"] = 2 if "oracle_step" in t2p else t2p.get("oracle_step")
    pack["stages"]["procedures"]["procedures"] = [p for p in procedures if p["test"] != "T3"]
    # what referred to T3 now refers to the case that carries its check
    def drop_t3_stage(node):
        if isinstance(node, dict):
            if isinstance(node.get("stages"), list):
                node["stages"] = [st for st in node["stages"] if not (isinstance(st, dict) and st.get("test") == "T3")]
            for value in node.values():
                drop_t3_stage(value)
        elif isinstance(node, list):
            for value in node:
                drop_t3_stage(value)
    drop_t3_stage(pack["stages"]["expansion"])  # a journey no longer composes a stage the case already carries
    pack["stages"]["expansion"] = __import__("json").loads(
        __import__("json").dumps(pack["stages"]["expansion"]).replace('"T3"', '"T2"'))


class ProfileContractTests(unittest.TestCase):
    def test_the_default_is_the_legacy_contract(self) -> None:
        self.assertEqual((profiles.DEFAULT, "DEFAULT"),
                         (profiles.layer({}, None)[0], profiles.layer({}, None)[1]["profile.granularity"]))
        self.assertTrue(profiles.is_default(None) and profiles.is_default(profiles.DEFAULT))
        self.assertIsNone(profiles.guidance(profiles.DEFAULT))

    def test_explicit_beats_instructions_beats_presets_beats_default(self) -> None:
        effective, provenance = profiles.layer({"modality": "AUTOMATED"}, {"preset": "manual-compact"})
        self.assertEqual({"granularity": "CONSOLIDATED", "modality": "AUTOMATED", "design_scope": "FULL"}, effective)
        self.assertEqual(("INSTRUCTIONS_PRESET", "EXPLICIT", "DEFAULT"),
                         (provenance["profile.granularity"], provenance["profile.modality"], provenance["profile.design_scope"]))
        effective, provenance = profiles.layer({"preset": "atomic"}, {"granularity": "CONSOLIDATED"})
        self.assertEqual(("ATOMIC", "EXPLICIT_PRESET"), (effective["granularity"], provenance["profile.granularity"]))

    def test_unimplemented_or_unknown_requests_are_refused_not_narrowed(self) -> None:
        for request in ({"design_scope": "IMPACTED"},
                        {"granularity": "TINY"}, {"preset": "detailed"}, {"surprise": 1}):
            with self.subTest(request=request):
                self.assertTrue(profiles.validate(request))
        with self.assertRaises(profiles.ProfileError):
            profiles.layer({"design_scope": "IMPACTED"}, None)
        # front T: hybrid and risk-focused are implemented presets now
        self.assertEqual({"granularity": "BALANCED", "modality": "MIXED"}, profiles.from_preset("hybrid"))
        self.assertEqual({"design_scope": "RISK_FOCUSED"}, profiles.from_preset("risk-focused"))

    def test_a_partial_or_preset_profile_is_completed_never_half_specified(self) -> None:
        full = {"granularity": "LEGACY", "modality": "UNSPECIFIED", "design_scope": "RISK_FOCUSED"}
        self.assertEqual(full, profiles.effective({"design_scope": "RISK_FOCUSED"}))
        self.assertEqual(full, profiles.effective({"preset": "risk-focused"}))
        self.assertEqual(profiles.DEFAULT, profiles.effective(None))
        for bad in ({"design_scope": "IMPACTED"}, {"granularity": "HUGE"}, {"scope": "FULL"}, ["BALANCED"]):
            with self.assertRaises(profiles.ProfileError, msg=repr(bad)):
                profiles.effective(bad)

    def test_the_index_schema_accepts_every_implemented_axis_value(self) -> None:
        import json
        from pathlib import Path
        schema = json.loads((Path(profiles.__file__).resolve().parents[1] / "schemas" / "test-case-index.schema.json")
                            .read_text(encoding="utf-8"))
        allowed = schema["properties"]["generation_profile"]["properties"]
        self.assertEqual({"granularity": list(profiles.GRANULARITIES), "modality": list(profiles.MODALITIES),
                          "design_scope": list(profiles.DESIGN_SCOPES)},
                         {axis: allowed[axis]["enum"] for axis in profiles.AXES})

    def test_a_run_started_with_a_preset_only_records_every_axis(self) -> None:
        def preset_only(pack):
            pack["profile"] = {"preset": "risk-focused"}  # no axis key: must not fall back to FULL
        run = PackRun("logistics-storage", preset_only)
        self.addCleanup(run.close)
        run.start()
        recorded = __import__("json").loads((run.run_dir / "run.json").read_text(encoding="utf-8"))["profile"]
        self.assertEqual({"granularity": "LEGACY", "modality": "UNSPECIFIED", "design_scope": "RISK_FOCUSED"}, recorded)

    def test_the_instructions_normalization_carries_the_profile(self) -> None:
        request = {"profile": {"preset": "balanced"}}
        self.assertEqual([], instructions.validate_request(request, None))
        effective = instructions.effective_request(request, {"modality": "MANUAL"}, default_output_dir=__import__("pathlib").Path("."))
        self.assertEqual({"granularity": "BALANCED", "modality": "MANUAL", "design_scope": "FULL"}, effective["profile"])
        self.assertEqual("EXPLICIT", effective["provenance"]["profile.modality"])
        self.assertEqual([], instructions.validate_request({"profile": {"preset": "hybrid"}}, None))
        self.assertTrue(instructions.validate_request({"profile": {"design_scope": "IMPACTED"}}, None))


    def test_design_scope_is_an_explicit_axis_like_the_others(self) -> None:
        effective = instructions.effective_request({}, {"design_scope": "risk_focused"},
                                                   default_output_dir=__import__("pathlib").Path("."))
        self.assertEqual(("RISK_FOCUSED", "EXPLICIT"),
                         (effective["profile"]["design_scope"], effective["provenance"]["profile.design_scope"]))
        import workflow
        from unittest import mock
        with mock.patch.object(workflow, "generate", return_value={}) as generate:
            workflow.main(["gen", "--input-file", "x.md", "--design-scope", "RISK_FOCUSED"])
        self.assertEqual("RISK_FOCUSED", generate.call_args.kwargs["explicit"]["design_scope"])

    def test_the_host_is_told_every_implemented_preset_and_value(self) -> None:
        order = instructions.normalization_order({"path": "x.md", "digest": "d", "text": ""}, {}, command="gen")
        text = __import__("json").dumps(order, ensure_ascii=False)
        for value in (*profiles.PRESETS, *profiles.GRANULARITIES, *profiles.MODALITIES[1:], *profiles.DESIGN_SCOPES):
            self.assertIn(value, text)


class ConsolidatedMaterializationTests(unittest.TestCase):
    def run_pack(self, mutate):
        run = PackRun("logistics-storage", mutate)
        self.addCleanup(run.close)
        return run

    def test_a_declared_consolidation_is_materialized_directly_with_one_verdict_per_check(self) -> None:
        run = self.run_pack(consolidate_transfer)
        started = run.start()
        order = __import__("json").loads(open(started["work_order"], encoding="utf-8").read())
        self.assertEqual("BALANCED", order["generation_profile"]["profile"]["granularity"])
        for stage in ("design", "expansion", "procedures"):
            run.submit(stage)
        __import__("pipeline").finalize_run(run.run_dir, ["JSON"])
        index = run.output("test-cases.json")
        self.assertEqual("BALANCED", index["generation_profile"]["granularity"])
        case = next(run.output(f"test-cases/{c['id']}.json") for c in index["test_cases"]
                    if c["title"] == by_key(run.pack["stages"]["design"]["tests"], "T2")["title"])
        self.assertEqual("SAME_ACTION_OBSERVATIONS", case["consolidation"]["kind"])
        self.assertNotIn("atomicity_exception", case)
        steps = {m["claim_id"]: m["step_refs"] for m in case["claim_exercise_map"]}
        self.assertEqual(2, len(steps))
        self.assertEqual(2, len({tuple(v) for v in steps.values()}))  # each check judged on its own step
        checks = case["consolidation"]["checks"]
        self.assertEqual(steps, {c["claim_id"]: c["step_refs"] for c in checks})
        __import__("pipeline").render_run(run.run_dir, ["MARKDOWN", "HTML"])
        output = run.artifacts / "output"
        markdown = next((output / "test-cases-md").glob(f"{case['id']}*.md")).read_text(encoding="utf-8")
        self.assertIn("## Verificações julgadas separadamente", markdown)
        self.assertEqual(2, markdown.count("- [ ] passo "))
        self.assertIn("Verificações julgadas separadamente", (output / "report.html").read_text(encoding="utf-8"))
        handoff = __import__("handoff").build_handoff(run.run_dir)
        entry = next(c for c in handoff["test_cases"] if c["case_id"] == case["id"])
        self.assertEqual(sorted(steps.items()), sorted((c["claim_id"], c["step_refs"]) for c in entry["checks"]))
        others = [c for c in handoff["test_cases"] if c["case_id"] != case["id"]]
        self.assertTrue(others and all("checks" not in c for c in others))  # legacy cases unchanged

    def test_consolidated_publication_is_opt_in_and_reads_back_with_one_result_per_step(self) -> None:
        import azure_export
        import azure_publish
        from integrations.azure_devops import PublicationError
        from test_azure_publish import TARGET, FakeAzure
        run = self.run_pack(consolidate_transfer)
        run.finalize(("JSON",))
        azure_export.convert_run(run.run_dir)
        azure = FakeAzure()
        with self.assertRaises(PublicationError) as raised:
            azure_publish.prepare(run.run_dir, TARGET, azure)
        self.assertEqual("CONSOLIDATED_REQUIRES_OPT_IN", raised.exception.code)
        plan = azure_publish.prepare(run.run_dir, TARGET, azure, publish_consolidated=True)
        self.assertEqual("APPLIED", azure_publish.apply(plan["plan"], azure, approved=True)["status"])
        self.assertEqual("VERIFIED", azure_publish.verify(plan["plan"], azure)["status"])
        descriptions = [item["fields"]["System.Description"] for item in azure.items.values()]
        self.assertEqual(1, sum("Checks judged separately" in d for d in descriptions))

    def test_legacy_runs_refuse_a_consolidation(self) -> None:
        def legacy(pack):
            consolidate_transfer(pack)
            pack.pop("profile")
        run = self.run_pack(legacy)
        run.start()
        with self.assertRaisesRegex(StageError, "declares a consolidation, but the run's granularity LEGACY"):
            run.submit("design")

    def test_balanced_refuses_a_shared_setup_sequence_consolidated_accepts_it(self) -> None:
        run = self.run_pack(lambda pack: consolidate_transfer(pack, kind="SHARED_SETUP_SEQUENCE"))
        run.start()
        with self.assertRaisesRegex(StageError, "consolidation.kind must be one of"):
            run.submit("design")
        run = self.run_pack(lambda pack: consolidate_transfer(pack, granularity="CONSOLIDATED", kind="SHARED_SETUP_SEQUENCE"))
        run.start()
        run.submit("design")

    def test_checks_that_share_a_step_or_lack_one_are_refused(self) -> None:
        for claim_steps, message in (({"C2": 2, "C3": 2}, "two claims share one step"),
                                     ({"C2": 2}, "missing"), ({}, "must map every claim")):
            with self.subTest(claim_steps=claim_steps):
                run = self.run_pack(lambda pack: consolidate_transfer(pack, claim_steps=claim_steps))
                run.through("expansion")
                with self.assertRaisesRegex(StageError, message):
                    run.submit("procedures")

    def test_an_undeclared_merge_stays_refused_even_when_consolidating(self) -> None:
        def undeclared(pack):
            consolidate_transfer(pack)
            del by_key(pack["stages"]["design"]["tests"], "T2")["consolidation"]
        run = self.run_pack(undeclared)
        run.start()
        with self.assertRaisesRegex(StageError, "or a consolidation is declared"):
            run.submit("design")

    def test_every_check_must_be_described(self) -> None:
        def partial(pack):
            consolidate_transfer(pack)
            by_key(pack["stages"]["design"]["tests"], "T2")["consolidation"]["checks"].pop()
        run = self.run_pack(partial)
        run.start()
        with self.assertRaisesRegex(StageError, "checks must describe each claim of the case exactly once"):
            run.submit("design")

    def test_a_consolidation_must_say_why(self) -> None:
        def vague(pack):
            consolidate_transfer(pack)
            by_key(pack["stages"]["design"]["tests"], "T2")["consolidation"].update(rationale="same", continue_after_failure="yes")
        run = self.run_pack(vague)
        run.start()
        with self.assertRaisesRegex(StageError, "rationale must say why"):
            run.submit("design")


class AdrCarriesConsolidationTests(unittest.TestCase):
    """An ADR update keeps the per-check judgment only where the revalidated claim mapping holds."""

    def previous(self, claims=("C1", "C2", "C3")) -> dict:
        checks = [{"claim": f"claim {c}", "claim_id": c, "failure_domain": f"domain {c}", "expected": f"old {c}",
                   "step_refs": [n]} for n, c in enumerate(claims, 1)]
        return {"consolidation": {"kind": "SAME_ACTION_OBSERVATIONS", "rationale": "one action shows several results",
                                  "failure_note": "each observation is judged on its own step",
                                  "continue_after_failure": True, "checks": checks}}

    steps = [{"action": "a", "expected_result": f"new {n}"} for n in (1, 2, 3)]

    def carried(self, previous, kept, record=()):
        import adr_cases
        return adr_cases.carried_consolidation(previous, kept, self.steps, list(record))

    def test_unchanged_mapping_keeps_every_check(self) -> None:
        kept = [{"claim_id": c, "step_refs": [n]} for n, c in enumerate(("C1", "C2", "C3"), 1)]
        consolidation, note = self.carried(self.previous(), kept)
        self.assertEqual("KEPT", note)
        self.assertEqual(self.previous()["consolidation"], consolidation)

    def test_a_claim_no_longer_exercised_narrows_and_a_revalidated_one_takes_the_new_oracle(self) -> None:
        kept = [{"claim_id": "C1", "step_refs": [1]}, {"claim_id": "C3", "step_refs": [2]}]
        consolidation, note = self.carried(self.previous(), kept, [{"claim": "C3", "result": "REVALIDATED", "step": 2}])
        self.assertEqual("NARROWED", note)
        self.assertEqual([("C1", [1], "old C1"), ("C3", [2], "new 2")],
                         [(c["claim_id"], c["step_refs"], c["expected"]) for c in consolidation["checks"]])

    def test_fewer_than_two_checks_or_a_shared_step_withdraws_it(self) -> None:
        self.assertEqual((None, "WITHDRAWN: fewer than two claims remain on distinct steps"),
                         self.carried(self.previous(("C1", "C2")), [{"claim_id": "C1", "step_refs": [1]}]))
        shared = [{"claim_id": "C1", "step_refs": [1]}, {"claim_id": "C2", "step_refs": [1]}]
        self.assertEqual((None, "WITHDRAWN: two remaining claims share a step"),
                         self.carried(self.previous(("C1", "C2")), shared))

    def test_a_case_without_consolidation_gets_none(self) -> None:
        self.assertEqual((None, None), self.carried({}, [{"claim_id": "C1", "step_refs": [1]}]))


AUDIT_REASON = "a trilha de auditoria tem risco menor neste piloto controlado"


def declare_out_of_scope(design_scope, reason=AUDIT_REASON):
    """DI1 (audit trail, ALREADY_COVERED by T6) left out on purpose, under the given design scope."""
    def mutate(pack):
        pack["profile"] = {"design_scope": design_scope}
        for dimension in pack["stages"]["expansion"]["dimensions"]:
            for candidate in dimension.get("candidates", []):
                if candidate["key"] == "DI1":
                    candidate.pop("covered_by", None)
                    candidate.update(disposition="OUT_OF_SCOPE", reason=reason)
    return mutate


class RiskFocusedScopeTests(unittest.TestCase):
    """Front T end to end: a RISK_FOCUSED run may leave an expansion candidate out only when it says
    why, and says so everywhere a reader looks; a FULL run refuses the same declaration; the authority's
    claims stay covered either way."""

    def run_pack(self, mutate=None):
        run = PackRun("logistics-storage", mutate)
        self.addCleanup(run.close)
        return run

    def test_a_declared_exclusion_is_listed_in_index_catalog_and_report(self) -> None:
        import pipeline
        full = self.run_pack()
        full.finalize(("JSON",))
        focused = self.run_pack(declare_out_of_scope("RISK_FOCUSED"))
        focused.finalize(("JSON",))
        index = focused.output("test-cases.json")
        self.assertEqual("RISK_FOCUSED", index["generation_profile"]["design_scope"])
        self.assertEqual([("DATA_INTEGRITY", "DI1", AUDIT_REASON)],
                         [(e["dimension"], e["key"], e["reason"]) for e in index["scope_exclusions"]])
        # only the candidate left: every case, and so every claim witness, is still there
        self.assertEqual(sorted(c["title"] for c in full.output("test-cases.json")["test_cases"]),
                         sorted(c["title"] for c in index["test_cases"]))
        self.assertNotIn("scope_exclusions", full.output("test-cases.json"))
        pipeline.render_run(focused.run_dir, ["HTML", "OPERATIONAL"])
        output = focused.artifacts / "output"
        catalog = (output / "operational-scenarios.md").read_text(encoding="utf-8")
        report = (output / "report.html").read_text(encoding="utf-8")
        self.assertIn("Escopo declarado: focado em risco", catalog)
        self.assertIn(AUDIT_REASON, catalog)
        self.assertIn('class="scope-banner"', report)
        self.assertIn(AUDIT_REASON, report)

    def test_a_full_scope_run_refuses_the_same_exclusion(self) -> None:
        run = self.run_pack(declare_out_of_scope("FULL"))
        run.start()
        run.submit("design")
        with self.assertRaisesRegex(StageError, "OUT_OF_SCOPE, but this run's design scope is FULL"):
            run.submit("expansion")

    def test_an_exclusion_without_a_real_reason_is_refused(self) -> None:
        run = self.run_pack(declare_out_of_scope("RISK_FOCUSED", reason="menos importante agora"))
        run.start()
        run.submit("design")
        with self.assertRaisesRegex(StageError, "at least five words"):
            run.submit("expansion")


if __name__ == "__main__":
    unittest.main()
