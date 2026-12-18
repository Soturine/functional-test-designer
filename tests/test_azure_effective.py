"""v2.8.0 H08 (DF-11, DF-13, DF-14, DF-15, DF-16, DF-20): first publication of the complete
effective suite after several ADR rounds, root-only versus grouped layout, and a read-back of
every managed field and placement. A fake Azure DevOps only; nothing connects anywhere.

Rounds (synthetic `saas-accounts`): 1 updates TC-002 and creates TC-013; 2 updates TC-013 and
creates TC-014; 3 supersedes TC-005 with TC-015. The effective suite is therefore the canonical
cases minus TC-005, with TC-002 and TC-013 at their latest definitions, plus TC-014 and TC-015."""

from __future__ import annotations

import io
import html
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import adr_azure  # noqa: E402
import adr_cases  # noqa: E402
import adr_support as fx  # noqa: E402
import azure_export as az  # noqa: E402
import azure_publish as pub  # noqa: E402
import workflow  # noqa: E402
from common import StageError  # noqa: E402
from integrations import azure_devops as ado  # noqa: E402
from test_azure_publish import ORG, TARGET, FakeAzure  # noqa: E402


class VariantEvidencePublicationTests(unittest.TestCase):
    def test_variant_evidence_survives_a_later_patch_and_remote_read_back(self) -> None:
        fixture = fx.AdrRun()
        self.addCleanup(fixture.close)
        fx.write_corpus(fixture.corpus)
        procedures = fx.procedures()
        refs = [
            {"source": fx.ADR_FILE, "reference": "Physical client instructions"},
            {"source": "docs/requirements.md", "reference": "FR-01", "line_start": 3, "line_end": 4},
        ]
        (fixture.corpus / fx.ADR_FILE).write_text(
            fx.ADR_TEXT + "\nPhysical client instructions: the legacy invitation link opens on a handheld client.\n",
            encoding="utf-8")
        variant = {"kind": "PHYSICAL_DEVICE",
                   "description": "Open the legacy link received by EMAIL_LEGACY on a handheld client.",
                   "evidence_refs": [{"source": "unselected.md", "reference": "Instructions"}]}
        procedures["procedures"][1]["execution_variants"] = [variant]
        first = adr.start_adr(fixture.run_dir, fixture.corpus)["adr_run_id"]
        adr.submit_analysis(fixture.run_dir, first, fx.analysis())
        with self.assertRaisesRegex(StageError, "neither an ADR file nor a parent source"):
            adr.submit_procedures(fixture.run_dir, first, procedures)
        variant["evidence_refs"] = [*refs, refs[0]]
        adr.submit_procedures(fixture.run_dir, first, procedures)
        adr.finalize_adr(fixture.run_dir, first)

        (fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        updated = fx.round2_procedures()
        fields = updated["procedures"][0]
        # PM-21: the patch replaces round 1's preconditions, unknowns and evidence; it says so on purpose
        prior = procedures["procedures"][1]
        remove = {}
        for field in adr_cases.GUARDED:
            if field in fields:
                kept = {adr_cases.item_identity(field, v) for v in fields[field]}
                dropped = [v for v in prior.get(field, []) if adr_cases.item_identity(field, v) not in kept]
                if dropped:
                    remove[field] = dropped
        self.assertEqual({"preconditions", "unknowns", "evidence_refs"}, set(remove))
        updated["procedures"][0] = {"test": fields["test"], "remove": remove, "patch": {
            **{key: value for key, value in fields.items() if key != "test"}, "oracle_step": 2,
        }}
        second = fixture.round(fx.round2_analysis(), updated)["adr_run_id"]
        effective = adr.load_effective(fixture.run_dir, second)
        case = next(case for case in effective["cases"] if case["id"] == "TC-013")
        self.assertEqual(refs, case["execution_variants"][0]["evidence_refs"])
        package = adr_azure.build_effective_package(fixture.run_dir, effective)
        record = next(case for case in package["test_cases"] if case["export_key"] == "adr:TC-013")
        self.assertEqual(refs, record["execution_variants"][0]["evidence_refs"])
        azure = FakeAzure()
        result = pub.prepare(fixture.run_dir, TARGET, azure, adr=second, selection="effective")
        plan = Path(result["plan"])
        self.assertEqual("APPLIED", pub.apply(plan, azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(plan, azure)["status"])
        wid = int(ado.load_integration_state(fixture.run_dir)["test_cases"]["adr:TC-013"]["external_id"])
        description = azure.items[wid]["fields"]["System.Description"]
        self.assertIn("Variant source: docs/requirements.md:3-4 (FR-01)", description)
        self.assertIn(f"Variant source: {fx.ADR_FILE} (Physical client instructions)", description)


class EffectivePublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fx.AdrRun()
        fx.write_corpus(cls.fixture.corpus)
        cls.fixture.round()
        (cls.fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        cls.fixture.round(fx.round2_analysis(), fx.round2_procedures())
        (cls.fixture.corpus / fx.ROUND3_FILE).write_text(fx.ROUND3_TEXT, encoding="utf-8")
        procedures = fx.round3_procedures()
        procedures["procedures"][0]["notes"] = ["Keep the invitation page open while recording the result."]
        cls.last = cls.fixture.round(fx.round3_analysis(), procedures)["adr_run_id"]
        cls.document = adr.load_effective(cls.fixture.run_dir, cls.last)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.fixture.close()

    def setUp(self) -> None:
        state = self.fixture.run_dir / "integration-state"
        if state.exists():
            shutil.rmtree(state)
        self.azure = FakeAzure()

    def prepare(self, layout: str = "root-only", selection: str = "effective", target=None, **options) -> dict:
        return pub.prepare(self.fixture.run_dir, target or TARGET, self.azure, adr=self.last, selection=selection,
                           layout=layout, **options)

    def plan_path(self) -> Path:
        return Path(self.prepare_result["plan"])

    def publish(self, layout: str = "root-only") -> dict:
        self.prepare_result = self.prepare(layout)
        return pub.apply(self.plan_path(), self.azure, approved=True)

    def test_the_effective_package_is_every_active_case_at_its_current_definition(self) -> None:
        package = adr_azure.build_effective_package(self.fixture.run_dir, self.document)
        states = self.document["case_states"]
        active = [c for c in self.document["cases"] if states[c["id"]]["state"] == "ACTIVE"]
        self.assertEqual([states[c["id"]]["export_key"] for c in active], [r["export_key"] for r in package["test_cases"]])
        by_key = {r["export_key"]: r for r in package["test_cases"]}
        self.assertNotIn("canonical:TC-005", by_key)
        self.assertEqual(["canonical:TC-005"], [r["export_key"] for r in package["retired"]])
        self.assertEqual("adr-001", by_key["canonical:TC-002"]["adr"]["adr_run_id"])  # not the latest round
        self.assertEqual("adr-002", by_key["adr:TC-013"]["adr"]["adr_run_id"])
        self.assertNotIn("adr", by_key["canonical:TC-001"])  # untouched: canonical representation
        tc002 = next(c for c in self.document["cases"] if c["id"] == "TC-002")
        self.assertEqual(tc002["steps"][-1]["expected_result"],
                         by_key["canonical:TC-002"]["steps"][-1]["expected_result"])

    def test_a_first_root_only_publication_creates_every_active_case_once_and_no_suite(self) -> None:
        result = self.publish("root-only")
        self.assertEqual("APPLIED", result["status"])
        active = sum(s["state"] == "ACTIVE" for s in self.document["case_states"].values())
        self.assertEqual(active, self.azure.calls.count("create_test_case"))
        self.assertEqual(0, self.azure.calls.count("create_suite"))
        self.assertEqual(active, len(self.azure.members[100]))
        self.assertEqual(len(set(self.azure.members[100])), len(self.azure.members[100]))
        report = pub.verify(self.plan_path(), self.azure)
        self.assertEqual("VERIFIED", report["status"])
        self.assertEqual((active, 0, active), (report["summary"]["verified"], report["summary"]["mismatch"],
                                               report["summary"]["placements_verified"]))
        # repeated: no write at all
        again = self.prepare("root-only")
        self.assertEqual((0, 0, active, 0), (again["summary"]["create_test_cases"], again["summary"]["update_test_cases"],
                                             again["summary"]["unchanged"], again["summary"]["add_suite_placements"]))

    def test_grouped_layout_keeps_one_suite_per_group(self) -> None:
        self.publish("grouped")
        self.assertGreater(self.azure.calls.count("create_suite"), 0)
        self.assertEqual("VERIFIED", pub.verify(self.plan_path(), self.azure)["status"])

    def test_procedure_notes_plan_round_trips_for_delta_and_effective(self) -> None:
        for selection in ("delta", "effective"):
            with self.subTest(selection=selection):
                self.prepare_result = workflow.dispatch(
                    "ftd-azure-publish", phase="prepare", run_dir=str(self.fixture.run_dir), remote=self.azure,
                    adr=self.last, selection=selection, layout="root-only", procedure_notes=True, **TARGET)
                plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
                self.assertTrue(plan["source"]["options"]["procedure_notes"])
                self.assertEqual("APPLIED", pub.apply(self.plan_path(), self.azure, approved=True)["status"])
                self.assertEqual("VERIFIED", pub.verify(self.plan_path(), self.azure)["status"])
                mapping = ado.load_integration_state(self.fixture.run_dir)["test_cases"]
                wid = int(mapping["adr:TC-015"]["external_id"])
                self.assertIn("<li>Keep the invitation page open while recording the result.</li>",
                              self.azure.items[wid]["fields"]["System.Description"])
                repeated = self.prepare(selection=selection, procedure_notes=True)
                self.assertEqual(0, repeated["summary"]["update_test_cases"])

    def test_effective_publication_adds_current_context_to_existing_items(self) -> None:
        self.publish()
        before = {wid: dict(item["fields"]) for wid, item in self.azure.items.items()}
        with mock.patch.object(self.azure, "test_case_history", return_value={"executed": True}, create=True):
            self.prepare_result = workflow.dispatch(
                "ftd-azure-publish", phase="prepare", run_dir=str(self.fixture.run_dir), remote=self.azure,
                adr=self.last, selection="effective", layout="root-only", case_context=True, question_details=True,
                **TARGET)
            self.assertEqual(0, self.prepare_result["summary"]["create_test_cases"])
            self.assertEqual(0, self.prepare_result["summary"]["review_required"])
            self.assertGreater(self.prepare_result["summary"]["update_test_cases"], 0)
            self.assertEqual("APPLIED", pub.apply(self.plan_path(), self.azure, approved=True)["status"])
        verified = workflow.dispatch("ftd-azure-publish", phase="verify", plan_file=self.plan_path(), remote=self.azure)
        self.assertEqual("VERIFIED", verified["status"])
        mapping = ado.load_integration_state(self.fixture.run_dir)["test_cases"]
        descriptions = {}
        for key, entry in mapping.items():
            wid = int(entry["external_id"])
            after = dict(self.azure.items[wid]["fields"])
            descriptions[key] = after.pop("System.Description")
            before[wid].pop("System.Description")
            self.assertEqual(before[wid], after)
        changed = descriptions["canonical:TC-002"]
        self.assertIn("<h3>Priority</h3>", changed)
        self.assertIn("<h3>Evidence</h3>", changed)
        self.assertIn("Two expiry windows coexist", changed)
        for q in self.document["questions"]:
            if q["id"] == "Q-003":
                self.assertTrue(all(q["question"] not in text for text in descriptions.values()))
        self.assertTrue(any("<h3>Open questions</h3>" in text for text in descriptions.values()))
        self.assertEqual(0, self.prepare(case_context=True, question_details=True)["summary"]["update_test_cases"])

    def test_verify_detects_partial_questions_missing_finding_text_and_incorrect_blocking(self) -> None:
        self.prepare_result = self.prepare(case_context=True, question_details=True)
        self.assertEqual("APPLIED", pub.apply(self.plan_path(), self.azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(self.plan_path(), self.azure)["status"])
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        cases = plan["operations"]["test_cases"]
        with_question = next(case for case in cases if case["payload"].get("question_details"))
        question = with_question["payload"]["question_details"][0]
        with_finding = next(case for case in cases if case["payload"].get("finding_details"))
        finding = with_finding["payload"]["finding_details"][0]
        self.assertNotIn("Q-003", [q["id"] for case in cases for q in case["payload"].get("question_details", [])])
        question_text = html.escape(question["question"])
        flag = " (blocking)" if question["blocking"] else ""
        mutations = [
            (with_question, question_text, html.escape(question["question"][:len(question["question"]) // 2])),
            (with_finding, html.escape(finding["statement"]), ""),
            (with_question, f"{question['id']}{flag}: {question_text}",
             f"{question['id']}{'' if flag else ' (blocking)'}: {question_text}"),
        ]
        mapping = ado.load_integration_state(self.fixture.run_dir)["test_cases"]
        for case, original, revised in mutations:
            key = case["export_key"]
            with self.subTest(case=key, changed=original):
                wid = int(mapping[key]["external_id"])
                description = self.azure.items[wid]["fields"]["System.Description"]
                self.assertIn(original, description)
                self.azure.edit(wid, **{"System.Description": description.replace(original, revised, 1)})
                report = pub.verify(self.plan_path(), self.azure)
                outcome = next(item for item in report["test_cases"] if item["export_key"] == key)
                self.assertEqual("MISMATCH", outcome["status"])
                self.assertEqual(["System.Description"], [difference["field"] for difference in outcome["differences"]])
                self.azure.edit(wid, **{"System.Description": description})

    def test_interrupted_create_requires_reprepare_and_adopts_the_remote_item(self) -> None:
        self.prepare_result = self.prepare()
        create = self.azure.create_test_case

        def lose_response(*args):
            create(*args)
            raise OSError("synthetic lost response")

        with mock.patch.object(self.azure, "create_test_case", side_effect=lose_response):
            with self.assertRaisesRegex(OSError, "synthetic lost response"):
                pub.apply(self.plan_path(), self.azure, approved=True)
        self.assertEqual(1, len(self.azure.items))
        with self.assertRaisesRegex(ado.PublicationError, "prepare again"):
            pub.apply(self.plan_path(), self.azure, approved=True)
        self.prepare_result = self.prepare()
        # PM-01: the lost create holds exactly the ADR definition, so it is adopted without a write
        self.assertEqual(0, self.prepare_result["summary"]["update_test_cases"])
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        adopted = [op for op in plan["operations"]["test_cases"] if op.get("reason") == "ADOPTED_BY_FTD_KEY"]
        self.assertEqual([("UNCHANGED", True)], [(op["action"], op.get("adopt")) for op in adopted])
        self.assertEqual("APPLIED", pub.apply(self.plan_path(), self.azure, approved=True)["status"])
        self.assertEqual(self.prepare_result["summary"]["create_test_cases"] + 1, len(self.azure.items))
        self.assertEqual("VERIFIED", pub.verify(self.plan_path(), self.azure)["status"])

    def test_an_older_effective_round_cannot_replace_a_published_newer_definition(self) -> None:
        old = pub.prepare(self.fixture.run_dir, TARGET, self.azure, adr="adr-001", selection="effective")
        self.publish()
        with self.assertRaisesRegex(ado.PublicationError, "already published ADR definitions for adr:TC-013"):
            pub.prepare(self.fixture.run_dir, TARGET, self.azure, adr="adr-001", selection="effective")
        with self.assertRaisesRegex(ado.PublicationError, "already published ADR definitions for adr:TC-013"):
            pub.apply(Path(old["plan"]), self.azure, approved=True)

    def test_read_back_reports_a_field_that_differs_remotely(self) -> None:
        self.publish("root-only")
        mapping = ado.load_integration_state(self.fixture.run_dir)["test_cases"]
        self.azure.edit(int(mapping["canonical:TC-001"]["external_id"]), **{"System.Title": "edited by hand"})
        report = pub.verify(self.plan_path(), self.azure)
        self.assertEqual("MISMATCH", report["status"])
        wrong = [c for c in report["test_cases"] if c["status"] == "MISMATCH"]
        self.assertEqual(["canonical:TC-001"], [c["export_key"] for c in wrong])
        self.assertEqual([{"field": "System.Title"}], wrong[0]["differences"])
        self.assertEqual(0, len(self.azure.writes()) - self.azure.writes().count("create_test_case")
                         - self.azure.writes().count("add_test_cases_to_suite"))

    def test_a_created_plan_and_root_placement_are_read_back(self) -> None:
        self.prepare_result = self.prepare("root-only", target={**TARGET, "plan": "Fresh", "create_plan": True})
        self.assertEqual("APPLIED", pub.apply(self.plan_path(), self.azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(self.plan_path(), self.azure)["status"])

    def test_the_lineage_metadata_names_the_round_that_defined_each_case(self) -> None:
        self.publish("root-only")
        mapping = ado.load_integration_state(self.fixture.run_dir)["test_cases"]
        self.assertEqual("adr-001", mapping["canonical:TC-002"]["adr_run_id"])
        self.assertNotIn("adr_run_id", mapping["canonical:TC-001"])
        described = self.azure.items[int(mapping["adr:TC-013"]["external_id"])]["fields"]["System.Description"]
        self.assertEqual("adr-002", adr_azure.read_adr_metadata(described)["adr_run_id"])

    def test_a_plan_applies_the_root_it_lives_in(self) -> None:
        self.prepare_result = self.prepare("root-only")
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / "copy"
            shutil.copytree(self.fixture.artifacts, copy)
            plan = copy / self.plan_path().resolve().relative_to(self.fixture.artifacts.resolve())
            self.assertEqual(copy.resolve() / ".ftd" / "runs" / self.fixture.run_dir.name,
                             pub.run_of_plan(plan, self.fixture.run_dir.name))

    def test_an_unsupported_combination_is_refused_before_any_credential(self) -> None:
        with mock.patch.object(pub, "remote_for", side_effect=AssertionError("credential requested")):
            out = io.StringIO()
            with redirect_stdout(out):
                code = pub.main(["--prepare", "--run", str(self.fixture.run_dir), "--organization", ORG, "--project", "Shop",
                                 "--plan", "Release", "--selection", "effective"])
        self.assertEqual(1, code)
        self.assertIn("--selection effective publishes a finalized ADR round", out.getvalue())


if __name__ == "__main__":
    unittest.main()


class ReadBackTests(unittest.TestCase):
    """The read-back proves the whole publication, not only this apply's new operations (v2.8.0
    audit): a no-op republish still checks every membership, and a removed member, a stale FTD
    tag, a second item claiming the key or a case left unpublished is never VERIFIED."""

    def setUp(self) -> None:
        from support import PackRun
        from test_azure_publish import FakeAzure, TARGET
        self.run = PackRun("saas-accounts")
        self.addCleanup(self.run.close)
        self.run.finalize(("JSON",))
        az.convert_run(self.run.run_dir)
        self.azure, self.target = FakeAzure(), TARGET
        self.plan = self.run.artifacts / "output" / "azure" / "publication-plan.json"
        for _ in range(2):  # the second publication has nothing left to do
            pub.prepare(self.run.run_dir, TARGET, self.azure)
            pub.apply(self.plan, self.azure, approved=True)

    def test_noop_republish_still_checks_every_membership(self) -> None:
        report = pub.verify(self.plan, self.azure)
        self.assertEqual("VERIFIED", report["status"])
        self.assertGreater(report["summary"]["placements_verified"], 0)
        suite = next(k for k, v in self.azure.members.items() if v)
        self.azure.members[suite] = self.azure.members[suite][1:]
        self.assertEqual("MISMATCH", pub.verify(self.plan, self.azure)["status"])

    def test_stale_managed_tag_is_a_mismatch(self) -> None:
        item = next(iter(self.azure.items.values()))
        item["fields"]["System.Tags"] += "; FTD_STATUS:NEEDS_REVIEW"
        report = pub.verify(self.plan, self.azure)
        self.assertEqual("MISMATCH", report["status"])
        diff = next(c for c in report["test_cases"] if c["status"] == "MISMATCH")["differences"]
        self.assertEqual(["FTD_STATUS:NEEDS_REVIEW"], diff[0]["stale_managed_tags"])

    def test_second_item_with_the_key_is_duplicated(self) -> None:
        wid, item = next(iter(self.azure.items.items()))
        copy = max(self.azure.items) + 1
        self.azure.items[copy] = {**item, "id": copy, "fields": dict(item["fields"])}
        report = pub.verify(self.plan, self.azure)
        self.assertEqual("MISMATCH", report["status"])
        self.assertEqual(1, report["summary"]["duplicated"])

    def test_case_left_unpublished_is_incomplete(self) -> None:
        wid = next(iter(self.azure.items))
        self.azure.edit(wid, **{"System.Title": "changed by a person in Azure"})
        pub.prepare(self.run.run_dir, self.target, self.azure)
        pub.apply(self.plan, self.azure, approved=True)
        report = pub.verify(self.plan, self.azure)
        self.assertEqual("INCOMPLETE", report["status"])
        self.assertEqual(1, len(report["unpublished"]))
