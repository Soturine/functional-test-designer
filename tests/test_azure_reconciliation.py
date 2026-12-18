"""FTD-I08 / I06 / I05: protected reconciliation of /ftd-azure-publish against a REST double.

Defaults keep the v2.6.0 decisions (frozen by the regression firewall); every new remote effect is
opt-in and approval-gated. No live Azure organization is contacted."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import azure_export as az  # noqa: E402
import azure_publish as pub  # noqa: E402
from integrations import azure_devops as ado  # noqa: E402
from support import PackRun  # noqa: E402
from test_azure_publish import TARGET, FakeAzure  # noqa: E402


class LostResponse(Exception):
    pass


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.addCleanup(self.run.close)
        self.run.finalize(("JSON",))
        az.convert_run(self.run.run_dir)
        self.azure = FakeAzure()

    @property
    def plan_path(self) -> Path:
        return self.run.artifacts / "output" / "azure" / "publication-plan.json"

    def prepare(self, remote=None, target=None, **options) -> dict:
        pub.prepare(self.run.run_dir, target or TARGET, remote or self.azure, **options)
        return json.loads(self.plan_path.read_text(encoding="utf-8"))

    def publish(self, remote=None, **options) -> dict:
        self.prepare(remote, **options)
        return pub.apply(self.plan_path, remote or self.azure, approved=True)

    def ops(self, plan: dict) -> dict:
        return {op["export_key"]: op for op in plan["operations"]["test_cases"]}

    def mapping(self) -> dict:
        return json.loads((self.run.run_dir / "integration-state" / "azure-devops.json").read_text(encoding="utf-8"))


class LostCreateTests(Base):
    def test_a_create_whose_response_was_lost_is_adopted_not_duplicated(self) -> None:
        original, calls = self.azure.create_test_case, {"n": 0}

        def flaky(project_id, fields):
            calls["n"] += 1
            created = original(project_id, fields)
            if calls["n"] == 3:
                raise LostResponse("connection reset after the server created the Test Case")
            return created
        self.azure.create_test_case = flaky
        self.prepare()
        with self.assertRaises(LostResponse):
            pub.apply(self.plan_path, self.azure, approved=True)
        self.assertEqual(3, len(self.azure.items))
        self.assertEqual(2, len(self.mapping()["test_cases"]))  # saved after each confirmed write
        lost = pub.uncertain_creates(self.run.run_dir)
        self.assertEqual(1, len(lost))
        self.azure.create_test_case = original
        plan = self.prepare()
        operation = self.ops(plan)[lost[0]]
        # PM-01: the found Work Item holds exactly what FTD would write: adopted without a write
        self.assertEqual(("UNCHANGED", "ADOPTED_BY_FTD_KEY", True), (operation["action"], operation["reason"], operation["adopt"]))
        self.assertEqual(lost, plan["reconciliation"]["adopted"])
        before = len(self.azure.writes())
        result = pub.apply(self.plan_path, self.azure, approved=True)
        self.assertEqual("APPLIED", result["status"])
        self.assertNotIn("update_test_case", self.azure.writes()[before:])  # the rest are the cases never created
        self.assertIn(lost[0], self.mapping()["test_cases"])
        cases = len(json.loads((self.run.artifacts / "output" / "azure" / "azure-export-package.json")
                               .read_text(encoding="utf-8"))["test_cases"])
        self.assertEqual(cases, len(self.azure.items))  # nothing created twice
        self.assertEqual([], pub.uncertain_creates(self.run.run_dir))
        again = self.prepare()["summary"]
        self.assertEqual((0, 0, 0), (again["create_test_cases"], again["update_test_cases"], again["conflicts"]))

    def _lose_mapping(self) -> tuple[str, int]:
        """Published, then the local mapping is lost: every case is found again by its ftd-key."""
        self.publish()
        key, entry = next(iter(self.mapping()["test_cases"].items()))
        (self.run.run_dir / "integration-state" / "azure-devops.json").unlink()
        return key, int(entry["external_id"])

    def test_an_adoption_candidate_that_differs_is_never_overwritten(self) -> None:
        """PM-01: without a base, a difference may be a person's edit; it is a person's decision."""
        key, work_item = self._lose_mapping()
        fields = self.azure.items[work_item]["fields"]
        fields["Microsoft.VSTS.TCM.Steps"] = '<steps id="0" last="1"></steps>'
        fields["System.Description"] = fields["System.Description"].replace("<h3>", '<h3 style="display:none">', 1)
        operation = self.ops(self.prepare())[key]
        self.assertEqual(("CONFLICT", "ADOPTION_DIFFERS"), (operation["action"], operation["reason"]))
        self.assertEqual({"Microsoft.VSTS.TCM.Steps": "MATERIAL_MISMATCH", "System.Description": "UNVERIFIABLE"},
                         {d["field"]: d.get("class") for d in operation["differences"]})
        self.assertEqual("CONFLICTS", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual('<steps id="0" last="1"></steps>', fields["Microsoft.VSTS.TCM.Steps"])

    def test_an_adoption_candidate_that_cannot_be_read_is_never_adopted(self) -> None:
        class NoDetail(FakeAzure):
            get_work_item_detail = None
        azure = NoDetail()
        self.publish(azure)
        key = next(iter(self.mapping()["test_cases"]))
        (self.run.run_dir / "integration-state" / "azure-devops.json").unlink()
        operation = self.ops(self.prepare(azure))[key]
        self.assertEqual(("CONFLICT", "ADOPTION_UNREADABLE"), (operation["action"], operation["reason"]))

    def test_a_reserialized_candidate_is_adopted_and_verifies(self) -> None:
        key, work_item = self._lose_mapping()
        fields = self.azure.items[work_item]["fields"]
        fields["Microsoft.VSTS.TCM.Steps"] = fields["Microsoft.VSTS.TCM.Steps"].replace(
            "</parameterizedString>", " </parameterizedString>")
        fields["System.Tags"] += "; regression-q4"  # a person's manual tag is not a difference
        operation = self.ops(self.prepare())[key]
        self.assertEqual(("UNCHANGED", ["Microsoft.VSTS.TCM.Steps"]), (operation["action"], operation["representation_only"]))
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        case = next(c for c in pub.verify(self.plan_path, self.azure)["test_cases"] if c["export_key"] == key)
        self.assertEqual("VERIFIED", case["status"])

    def test_a_candidate_edited_after_prepare_is_not_adopted(self) -> None:
        key, work_item = self._lose_mapping()
        self.prepare()
        self.azure.edit(work_item, **{"System.Description": "<p>edited after prepare</p>"})
        result = pub.apply(self.plan_path, self.azure, approved=True)
        self.assertEqual(("CONFLICTS", 0), (result["status"], result["writes"]))
        state = self.run.run_dir / "integration-state" / "azure-devops.json"
        self.assertFalse(state.exists() and key in json.loads(state.read_text(encoding="utf-8")).get("test_cases", {}))

    def test_an_uncertain_create_is_never_repeated_blindly(self) -> None:
        class NoSearch(FakeAzure):
            find_test_cases_by_key = None
        azure = NoSearch()
        original, calls = azure.create_test_case, {"n": 0}

        def flaky(project_id, fields):
            calls["n"] += 1
            created = original(project_id, fields)
            if calls["n"] == 1:
                raise LostResponse("timeout")
            return created
        azure.create_test_case = flaky
        self.prepare(azure)
        with self.assertRaises(LostResponse):
            pub.apply(self.plan_path, azure, approved=True)
        plan = self.prepare(azure)
        lost = pub.uncertain_creates(self.run.run_dir)[0]
        self.assertEqual(("CONFLICT", "UNCERTAIN_CREATE"), (self.ops(plan)[lost]["action"], self.ops(plan)[lost]["reason"]))
        self.assertEqual("UNSUPPORTED", plan["reconciliation"]["key_lookup"])
        self.assertEqual("CONFLICTS", pub.apply(self.plan_path, azure, approved=True)["status"])

    def test_two_work_items_with_one_ftd_key_are_a_conflict(self) -> None:
        self.publish()
        first_key, first = next(iter(self.mapping()["test_cases"].items()))
        (self.run.run_dir / "integration-state" / "azure-devops.json").unlink()  # mapping lost
        copy = self.azure.items[int(first["external_id"])]
        self.azure.items[9001] = {**copy, "id": 9001, "fields": dict(copy["fields"])}
        plan = self.prepare()
        self.assertEqual("DUPLICATE_FTD_KEY", self.ops(plan)[first_key]["reason"])
        self.assertEqual([int(first["external_id"]), 9001], self.ops(plan)[first_key]["candidates"])

    def test_the_receipt_journal_is_hash_chained(self) -> None:
        self.publish()
        events = pub.read_receipts(self.run.run_dir)
        self.assertTrue(events)
        self.assertEqual({"INTENT", "DONE"}, {e["event"] for e in events})
        path = pub.receipts_path(self.run.run_dir)
        lines = path.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[0])
        tampered["export_key"] = "canonical:TC-999"
        path.write_text("\n".join([json.dumps(tampered, sort_keys=True), *lines[1:]]) + "\n", encoding="utf-8")
        with self.assertRaises(ado.PublicationError) as raised:
            pub.read_receipts(self.run.run_dir)
        self.assertEqual("RECEIPTS_CORRUPT", raised.exception.code)


class ThreeWayTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.publish()
        self.key, entry = next(iter(self.mapping()["test_cases"].items()))
        self.work_item = int(entry["external_id"])

    def test_an_unmanaged_remote_edit_stays_a_conflict_by_default_with_a_diagnosis(self) -> None:
        self.azure.edit(self.work_item, **{"System.State": "Closed", "System.AssignedTo": "tester"})
        operation = self.ops(self.prepare())[self.key]
        self.assertEqual(("CONFLICT", "REMOTE_CHANGED_SINCE_LAST_SYNC"), (operation["action"], operation["reason"]))
        self.assertEqual(("KNOWN", []), (operation["diagnosis"]["base"], operation["diagnosis"]["remote_changed_managed"]))

    def test_rebase_accepts_an_unmanaged_edit_without_writing(self) -> None:
        self.azure.edit(self.work_item, **{"System.State": "Closed"})
        plan = self.prepare(rebase_unmanaged=True)
        self.assertEqual("UNCHANGED", self.ops(plan)[self.key]["action"])
        self.assertEqual([self.key], plan["reconciliation"]["rebased"])
        before = len(self.azure.writes())
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual([], [w for w in self.azure.writes()[before:] if w in {"create_test_case", "update_test_case"}])
        self.assertEqual("Closed", self.azure.items[self.work_item]["fields"]["System.State"])
        summary = self.prepare()["summary"]
        self.assertEqual((0, 0), (summary["conflicts"], summary["update_test_cases"]))

    def test_a_rebase_is_revalidated_at_apply(self) -> None:
        """A rebase writes nothing remotely but records a revision: a newer edit must stop it."""
        self.azure.edit(self.work_item, **{"System.State": "Closed"})
        self.assertEqual("UNCHANGED", self.ops(self.prepare(rebase_unmanaged=True))[self.key]["action"])
        synchronized = self.mapping()["test_cases"][self.key]["last_synchronized_version"]
        self.azure.edit(self.work_item, **{"System.Description": "<p>edited after prepare</p>"})
        self.assertEqual("CONFLICTS", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual(synchronized, self.mapping()["test_cases"][self.key]["last_synchronized_version"])

    def test_a_managed_field_edited_remotely_is_never_overwritten(self) -> None:
        self.azure.edit(self.work_item, **{"System.Description": "<p>edited by a tester</p>"})
        operation = self.ops(self.prepare(rebase_unmanaged=True))[self.key]
        self.assertEqual("CONFLICT", operation["action"])
        self.assertEqual(["System.Description"], operation["diagnosis"]["remote_changed_managed"])
        self.assertEqual("CONFLICTS", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual("<p>edited by a tester</p>", self.azure.items[self.work_item]["fields"]["System.Description"])

    def _reserialize_steps(self) -> None:
        """A provider re-serialization (padding before closing tags) and an unrelated edit."""
        steps = self.azure.items[self.work_item]["fields"]["Microsoft.VSTS.TCM.Steps"]
        self.azure.edit(self.work_item, **{"Microsoft.VSTS.TCM.Steps": steps.replace(
            "</parameterizedString>", " </parameterizedString>"), "System.State": "Closed"})

    def _rewrite_state(self, change) -> None:
        state_path = self.run.run_dir / "integration-state" / "azure-devops.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        change(state["test_cases"][self.key])
        state_path.write_text(json.dumps(state), encoding="utf-8")

    def test_a_provider_reserialization_is_not_a_managed_edit(self) -> None:
        """PM-29 in three_way (A05/A06): rebase after a re-serialization, without a write."""
        self.assertEqual(ado.STRUCTURE_VERSION, self.mapping()["test_cases"][self.key]["structure_hashes"]["version"])
        self._reserialize_steps()
        plan = self.prepare(rebase_unmanaged=True)
        operation = self.ops(plan)[self.key]
        self.assertEqual(("UNCHANGED", [], ["Microsoft.VSTS.TCM.Steps"]),
                         (operation["action"], operation["diagnosis"]["remote_changed_managed"],
                          operation["diagnosis"].get("representation_only")))
        before = len(self.azure.writes())
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual([], [w for w in self.azure.writes()[before:] if w in {"create_test_case", "update_test_case"}])

    def test_a_material_or_structural_remote_edit_stays_managed(self) -> None:
        fields = self.azure.items[self.work_item]["fields"]
        cases = (("Microsoft.VSTS.TCM.Steps", '<steps id="0" last="1"></steps>'),  # oracle removed
                 ("System.Description", fields["System.Description"].replace("<h3>", '<h3 style="display:none">', 1)))
        for name, value in cases:
            self.assertNotEqual(fields[name], value, name)
            original = dict(fields)
            self.azure.edit(self.work_item, **{name: value})
            operation = self.ops(self.prepare(rebase_unmanaged=True))[self.key]
            self.assertEqual(("CONFLICT", [name]), (operation["action"], operation["diagnosis"]["remote_changed_managed"]), name)
            self.azure.edit(self.work_item, **original)

    def test_without_a_matching_structure_base_the_raw_hash_decides(self) -> None:
        """Mappings written before this change (or by another normalization) stay conservative."""
        recorded = self.mapping()["test_cases"][self.key]["structure_hashes"]
        self._reserialize_steps()
        for name, base in (("no structure base", None), ("another version", {**recorded, "version": "another"})):
            self._rewrite_state(lambda entry: entry.update(structure_hashes=base) if base else entry.pop("structure_hashes", None))
            operation = self.ops(self.prepare(rebase_unmanaged=True))[self.key]
            self.assertEqual(("CONFLICT", ["Microsoft.VSTS.TCM.Steps"]),
                             (operation["action"], operation["diagnosis"]["remote_changed_managed"]), name)

    def test_a_manual_tag_survives_an_update(self) -> None:
        tags = self.azure.items[self.work_item]["fields"]["System.Tags"]
        self.azure.edit(self.work_item, **{"System.Tags": tags + "; regression-q4"})
        self.assertEqual("UNCHANGED", self.ops(self.prepare(rebase_unmanaged=True))[self.key]["action"])
        pub.apply(self.plan_path, self.azure, approved=True)
        state_path = self.run.run_dir / "integration-state" / "azure-devops.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["test_cases"][self.key]["content_hash"] = "changed-locally"  # FTD has a new definition
        state_path.write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual("UPDATE", self.ops(self.prepare())[self.key]["action"])
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertIn("regression-q4", self.azure.items[self.work_item]["fields"]["System.Tags"])
        self.assertIn(f"ftd-key:{self.key}", self.azure.items[self.work_item]["fields"]["System.Tags"])


class OptInTests(Base):
    def test_tests_links_are_added_once_to_mapped_requirements(self) -> None:
        package = json.loads((self.run.artifacts / "output" / "azure" / "azure-export-package.json").read_text(encoding="utf-8"))
        identifier = next(r["identifier"] for r in package["requirements"] if r["identifier"])
        az.convert_run(self.run.run_dir, requirement_mapping={identifier: {"external_id": "777"}})
        self.assertEqual([], self.prepare()["operations"]["links"])  # off by default
        plan = self.prepare(link_requirements=True)
        self.assertTrue(plan["operations"]["links"])
        self.assertEqual({777}, {link["requirement_id"] for link in plan["operations"]["links"]})
        self.assertIn("ADD Tests links", pub.prepare(self.run.run_dir, TARGET, self.azure, link_requirements=True)["preview"])
        pub.apply(self.plan_path, self.azure, approved=True)
        linked = [i for i, rels in self.azure.relations.items() if any(r["target_id"] == 777 for r in rels)]
        self.assertEqual(len(plan["operations"]["links"]), len(linked))
        again = self.prepare(link_requirements=True)
        self.assertEqual(([], 0, 0), (again["operations"]["links"], again["summary"]["conflicts"],
                                      again["summary"]["create_test_cases"]))

    def test_a_test_plan_is_created_only_when_asked(self) -> None:
        with self.assertRaises(ado.PublicationError):
            self.prepare(target={**TARGET, "plan": "Release 2"})
        plan = self.prepare(target={**TARGET, "plan": "Release 2", "create_plan": True})
        self.assertTrue(plan["target"]["plan"]["create"])
        self.assertEqual([], self.azure.writes())
        result = pub.apply(self.plan_path, self.azure, approved=True)
        self.assertEqual("APPLIED", result["status"])
        self.assertEqual(1, self.azure.writes().count("create_test_plan"))
        again = self.prepare(target={**TARGET, "plan": "Release 2", "create_plan": True})
        self.assertFalse(again["target"]["plan"].get("create"))
        self.assertEqual((0, 0), (again["summary"]["create_test_cases"], again["summary"]["create_suites"]))

    def test_a_renamed_group_keeps_its_suite(self) -> None:
        self.publish()
        package_path = self.run.artifacts / "output" / "azure" / "azure-export-package.json"
        package = json.loads(package_path.read_text(encoding="utf-8"))
        suite = next(s for s in package["suites"] if s.get("group"))
        old_name, suite["suite_name"] = suite["suite_name"], suite["suite_name"] + " (renamed)"
        package_path.write_text(json.dumps(package), encoding="utf-8")
        plan = self.prepare()
        entry = next(s for s in plan["operations"]["suites"] if s["identity"] == ado.suite_identity(suite))
        self.assertEqual(("REUSE", old_name), (entry["action"], entry["remote_name"]))
        self.assertEqual(0, plan["summary"]["create_suites"])
        renamed = next(s for s in self.prepare(rename_suites=True)["operations"]["suites"]
                       if s["identity"] == ado.suite_identity(suite))
        self.assertEqual("RENAME", renamed["action"])
        pub.apply(self.plan_path, self.azure, approved=True)
        self.assertIn(suite["suite_name"], [s["name"] for s in self.azure.suites[10]])
        self.assertNotIn(old_name, [s["name"] for s in self.azure.suites[10]])


class VerifiedConvergenceTests(Base):
    """PM-31 / PM-30: an applied write is not a verified one; a read-back failure is not hidden
    by an equal local hash, and FTD-owned stale tags converge while manual ones survive."""

    def setUp(self) -> None:
        super().setUp()
        self.assertEqual("APPLIED", self.publish()["status"])
        self.key = next(iter(self.mapping()["test_cases"]))
        self.work_item = int(self.mapping()["test_cases"][self.key]["external_id"])

    def transform_without_revision(self, **fields) -> None:
        """What a provider may do at write time: the stored value differs, the revision does not move."""
        item = self.azure.items[self.work_item]
        item["fields"] = {**item["fields"], **fields}

    def tags(self) -> list[str]:
        return ado.split_tags(self.azure.items[self.work_item]["fields"]["System.Tags"])

    def test_a_failed_read_back_is_repaired_not_reported_unchanged(self) -> None:
        stale = self.azure.items[self.work_item]["fields"]["System.Tags"] + "; FTD_STATUS:NEEDS_REVIEW; regression-q4"
        self.transform_without_revision(**{"System.Tags": stale})
        report = pub.verify(self.plan_path, self.azure)
        self.assertEqual("MISMATCH", report["status"])
        self.assertEqual("MISMATCH", self.mapping()["test_cases"][self.key]["verification"]["status"])
        plan = self.prepare()
        operation = self.ops(plan)[self.key]
        self.assertEqual(("UPDATE", "VERIFY_MISMATCH_REPAIR"), (operation["action"], operation["reason"]))
        self.assertIn("REPAIR failed read-back", ado.publication_preview(plan))
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertNotIn("FTD_STATUS:NEEDS_REVIEW", self.tags())  # FTD's own stale tag removed
        self.assertIn("regression-q4", self.tags())  # a person's tag kept
        self.assertEqual("VERIFIED", pub.verify(self.plan_path, self.azure)["status"])
        again = self.ops(self.prepare())[self.key]
        self.assertEqual("UNCHANGED", again["action"])

    def test_lookalike_tags_are_never_treated_as_owned(self) -> None:
        for tag in ("FTD_STATUS_NOTE", "ftd-managed-by-qa", "ftd-keys", "FTD_STATUS"):
            self.assertFalse(ado.ftd_owned_tag(tag), tag)
        fields = {"System.Tags": "ftd-managed; FTD_STATUS:READY"}
        merged = ado.merge_manual_tags(fields, "ftd-managed; FTD_STATUS:BLOCKED; FTD_STATUS_NOTE; ftd-managed-by-qa",
                                       ["ftd-managed", "FTD_STATUS:READY"])
        self.assertEqual(["ftd-managed", "FTD_STATUS:READY", "FTD_STATUS_NOTE", "ftd-managed-by-qa"],
                         ado.split_tags(merged["System.Tags"]))

    def test_a_human_edit_after_a_failed_read_back_stays_a_conflict(self) -> None:
        self.transform_without_revision(**{"System.Title": "transformed by the provider"})
        self.assertEqual("MISMATCH", pub.verify(self.plan_path, self.azure)["status"])
        self.azure.edit(self.work_item, **{"System.Description": "<p>edited by a tester</p>"})
        operation = self.ops(self.prepare())[self.key]
        self.assertEqual(("CONFLICT", "REMOTE_CHANGED_SINCE_LAST_SYNC"), (operation["action"], operation["reason"]))
        self.assertEqual("CONFLICTS", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual("<p>edited by a tester</p>", self.azure.items[self.work_item]["fields"]["System.Description"])

    def test_a_second_holder_of_the_key_is_a_conflict_not_a_repair_loop(self) -> None:
        tags = self.azure.items[self.work_item]["fields"]["System.Tags"]
        other = self.azure.create_test_case("p1", {"System.Title": "copied by someone", "System.Tags": tags})
        self.assertEqual("MISMATCH", pub.verify(self.plan_path, self.azure)["status"])
        self.assertEqual("DUPLICATED", self.mapping()["test_cases"][self.key]["verification"]["status"])
        operation = self.ops(self.prepare())[self.key]
        self.assertEqual(("CONFLICT", "VERIFIED_DUPLICATE_KEY"), (operation["action"], operation["reason"]))
        self.assertIn(int(other["id"]), self.azure.items)  # nothing removed

    def test_verifying_an_outdated_plan_records_nothing(self) -> None:
        plan = json.loads(self.plan_path.read_text(encoding="utf-8"))
        for op in plan["operations"]["test_cases"]:
            op["content_hash"] = "an-older-definition"
        old_plan = self.plan_path.with_name("old-plan.json")
        old_plan.write_text(json.dumps(ado.seal_plan(plan)), encoding="utf-8")  # a genuine older plan, sealed by its prepare
        self.transform_without_revision(**{"System.Title": "transformed"})
        pub.verify(old_plan, self.azure)
        self.assertNotIn("verification", self.mapping()["test_cases"][self.key])

    def test_a_verified_publication_prepares_as_a_no_op(self) -> None:
        self.assertEqual("VERIFIED", pub.verify(self.plan_path, self.azure)["status"])
        self.assertEqual("VERIFIED", self.mapping()["test_cases"][self.key]["verification"]["status"])
        writes = len(self.azure.writes())
        summary = self.prepare()["summary"]
        self.assertEqual((0, 0, 0), (summary["create_test_cases"], summary["update_test_cases"], summary["conflicts"]))
        self.assertEqual(writes, len(self.azure.writes()))


def _steps(*pairs: tuple[str, str], step_text: str = "html") -> str:
    payload = {"title": "t", "steps": [{"action": a, "expected_result": e} for a, e in pairs]}
    return ado.work_item_fields(payload, "k", step_text=step_text)["Microsoft.VSTS.TCM.Steps"]


class RepresentationAwareComparisonTests(unittest.TestCase):
    """PM-29 / F01, A05, A06: only known-safe serialization changes are representation."""

    base = _steps(('Type "500" & save', "Total is 500"), ("Open the list", "Only A and B are listed"))

    def verdict(self, actual: str) -> str:
        return ado.compare_field("Microsoft.VSTS.TCM.Steps", self.base, actual)

    def test_provider_reserialization_is_representation_only(self) -> None:
        self.assertEqual("EQUAL", self.verdict(self.base))
        wrapped = self.base.replace('isformatted="true">', 'isformatted="true">&lt;P&gt;') \
            .replace("</parameterizedString>", "&lt;/P&gt;</parameterizedString>")
        for name, actual in (("re-escaped quotes", self.base.replace("&quot;", "&amp;quot;")),
                             ("closing-tag padding", self.base.replace("</parameterizedString>", " </parameterizedString>")),
                             ("paragraph wrapper", wrapped)):
            self.assertEqual("REPRESENTATION_ONLY", self.verdict(actual), name)

    def test_material_changes_are_never_excused(self) -> None:
        for name, actual in (
                ("number", self.base.replace("Total is 500", "Total is 50")),
                ("order", _steps(("Open the list", "Only A and B are listed"), ('Type "500" & save', "Total is 500"))),
                ("swapped pair", _steps(("Total is 500", 'Type "500" & save'), ("Open the list", "Only A and B are listed"))),
                ("lost exclusion", self.base.replace("Only A and B", "A and B")),
                ("inner whitespace", self.base.replace("Open the list", "Open the  list")),
                ("step type", self.base.replace("ValidateStep", "ActionStep", 1)),
                ("lost step", _steps(('Type "500" & save', "Total is 500")))):
            self.assertEqual("MATERIAL_MISMATCH", self.verdict(actual), name)

    def test_unreadable_or_hostile_input_is_unverifiable(self) -> None:
        for name, actual in (("malformed", self.base[:-5]), ("doctype", "<!DOCTYPE steps>" + self.base),
                             ("entity", '<!ENTITY x "y">' + self.base), ("not steps", "<p>hello</p>"),
                             ("oversized", self.base + " " * ado.MAX_STRUCTURED_FIELD)):
            self.assertEqual("UNVERIFIABLE", self.verdict(actual), name)

    def test_description_compares_rendered_text(self) -> None:
        description = "<h3>Preconditions</h3><ul><li>Limit &quot;500&quot;</li></ul>"
        compare = ado.compare_field
        self.assertEqual("REPRESENTATION_ONLY", compare("System.Description", description,
                                                        description.replace("&quot;", "&#34;").replace("<li>", "<li> ")))
        self.assertEqual("MATERIAL_MISMATCH", compare("System.Description", description, description.replace("500", "50")))
        self.assertEqual("MATERIAL_MISMATCH", compare("System.Tags", "a", "b"))  # other fields stay exact

    def test_same_text_with_another_structure_is_never_equivalent(self) -> None:
        """Addendum section 1: a visible-text comparison loses link targets, attributes, table and
        list structure, <pre> whitespace and unaccounted XML; none of that may verify."""
        compare = ado.compare_field
        for name, expected, actual in (
                ("link target", '<p>See <a href="https://a.example/spec">spec</a></p>',
                 '<p>See <a href="https://b.example/other">spec</a></p>'),
                ("image added", "<p>Open the form</p>", '<p>Open the form<img src="https://x.example/i.png"></p>'),
                ("text hidden", "<p>Do X</p><p>Then Y</p>", '<p>Do X</p><p style="display:none">Then Y</p>'),
                ("cells merged", "<table><tr><td>a</td><td>b</td></tr></table>", "<table><tr><td>ab</td></tr></table>"),
                ("list flattened", "<ul><li>one</li><li>two</li></ul>", "<p>one</p><p>two</p>"),
                ("pre indentation", "<pre>a\n    b</pre>", "<pre>a\nb</pre>")):
            self.assertEqual("UNVERIFIABLE", compare("System.Description", expected, actual), name)
        plain = 'isformatted="true">Open the list'  # a step text without &, < or >
        flag = self.base.replace(plain, plain.replace("true", "false"))
        child = self.base.replace("<description/></step>", "<description>x</description></step>", 1)
        for name, actual in (("isformatted flipped", flag), ("extra step child", child)):
            self.assertNotEqual(self.base, actual, name)
            self.assertEqual("UNVERIFIABLE", self.verdict(actual), name)
        # with "&" in the text the flag changes what a runner shows: a material change
        self.assertEqual("MATERIAL_MISMATCH", self.verdict(self.base.replace('isformatted="true"', 'isformatted="false"', 1)))

    def test_text_a_parser_would_drop_still_counts(self) -> None:
        """Step text is rendered as HTML (ledger S.4). The fixed writer escapes it for HTML, so text
        that looks like markup is plain text and a change in it is material. Content in the earlier
        single-escaped form still contains markup a parser may drop (an unterminated "<word"): a
        change inside it must not read as representation."""
        compare = ado.compare_field
        self.assertEqual("MATERIAL_MISMATCH", compare("Microsoft.VSTS.TCM.Steps", _steps(("if n<limit go", "ok")),
                                                      _steps(("if n<lomit go", "ok"))))
        for before, after in (("if n<limit go", "if n<lomit go"), ("type <b> key", "type <i> key")):
            legacy = [_steps((text, "ok"), step_text="legacy") for text in (before, after)]
            self.assertEqual("UNVERIFIABLE", compare("Microsoft.VSTS.TCM.Steps", *legacy), before)

    def test_equal_bytes_do_not_certify_an_unreadable_steps_document(self) -> None:
        self.assertEqual("UNVERIFIABLE", ado.compare_field("Microsoft.VSTS.TCM.Steps", "<steps><step", "<steps><step"))
        inner = self.base.replace('isformatted="true">', 'isformatted="true"><b>x</b>', 1)
        self.assertEqual("UNVERIFIABLE", self.verdict(inner))  # an element inside a step text

    def test_benign_reserialization_stays_representation(self) -> None:
        compare = ado.compare_field
        for name, expected, actual in (
                ("wrapper", "Hello", "<P>Hello </P>"),
                ("attribute order, quoting and case", '<p><a href="u" title="t">x</a></p>', "<P><A title='t' HREF=\"u\">x</A></P>"),
                ("void tag and comment", "a<br>b", "a<br/><!-- c -->b")):
            self.assertEqual("REPRESENTATION_ONLY", compare("System.Description", expected, actual), name)
        renumbered = self.base.replace('<step id="2"', '<step id="9"')
        self.assertNotEqual(self.base, renumbered)
        self.assertEqual("REPRESENTATION_ONLY", self.verdict(renumbered))  # step numbering is representation
        self.assertEqual("MATERIAL_MISMATCH", compare("System.Description", "<p>a b</p>", "<p>a  b</p>"))


class StepTextEscapingTests(Base):
    """Ledger S.4: the runner renders step text as HTML; it must show the source text literally."""

    def test_markup_and_entities_in_step_text_render_as_written(self) -> None:
        for text in ("Type <b> in the field", "Show &amp; literally", "a < b & c > d", 'Quote "x" and \'y\''):
            steps = ado.parse_steps(_steps((text, "ok")))
            self.assertIsNotNone(steps, text)
            self.assertEqual(text, steps[0][0][1], text)  # rendered action == source text

    def test_text_without_ampersand_or_angle_brackets_is_byte_identical(self) -> None:
        for text in ('Type "500" and save', "Open the list", "Don't skip"):
            self.assertEqual(_steps((text, "ok"), step_text="legacy"), _steps((text, "ok")), text)

    def test_a_case_published_by_the_earlier_writer_gets_one_explained_update(self) -> None:
        legacy_fields = ado.work_item_fields
        payload_with_markup = lambda payload: {**payload, "steps": [{**payload["steps"][0],
                                               "action": payload["steps"][0]["action"] + " <b>"}] + payload["steps"][1:]}
        with mock.patch.object(ado, "map_test_case", side_effect=lambda case, real=ado.map_test_case: payload_with_markup(real(case))):
            with mock.patch.object(ado, "work_item_fields", side_effect=lambda p, k, step_text="html": legacy_fields(p, k, step_text="legacy")):
                self.publish()
            plan = self.prepare()
        escaping = [op for op in plan["operations"]["test_cases"] if op.get("reason") == "STEP_TEXT_ESCAPING"]
        self.assertEqual(len(plan["operations"]["test_cases"]), len(escaping))
        self.assertEqual(sorted(op["export_key"] for op in escaping), sorted(plan["reconciliation"]["step_text_escaping"]))
        self.assertIn("UPDATE step-text escaping", plan["preview"] if isinstance(plan.get("preview"), str) else ado.publication_preview(plan))


class UpdateChangesTests(Base):
    """PM-03: an UPDATE is approved by its content: the preview names the fields and steps it rewrites."""

    def changed(self, payload: dict) -> dict:
        steps = [dict(step) for step in payload["steps"]]
        steps[0]["expected_result"] = steps[0]["expected_result"] + " (revised)"
        steps.append({**steps[-1], "action": "Repeat the last check", "expected_result": "The same result"})
        return {**payload, "steps": steps}

    def test_the_preview_names_each_changed_field_and_step(self) -> None:
        self.assertEqual("APPLIED", self.publish()["status"])
        key = next(iter(self.mapping()["test_cases"]))
        self.assertTrue(self.mapping()["test_cases"][key]["step_hashes"])
        count = len(json.loads(self.plan_path.read_text(encoding="utf-8"))["operations"]["test_cases"][0]["payload"]["steps"])
        with mock.patch.object(ado, "map_test_case", side_effect=lambda case, real=ado.map_test_case: self.changed(real(case))):
            plan = self.prepare()
        op = self.ops(plan)[key]
        self.assertEqual("UPDATE", op["action"])
        self.assertIn("Microsoft.VSTS.TCM.Steps", op["changes"]["fields"])
        self.assertEqual([{"step": 1, "change": "CHANGED"}, {"step": count + 1, "change": "ADDED"}],
                         [{k: s[k] for k in ("step", "change")} for s in op["changes"]["steps"]])
        self.assertTrue(op["changes"]["steps"][0]["expected"].endswith("(revised)"))
        preview = ado.publication_preview(plan)
        self.assertIn(f"  {key} (#{op['work_item_id']}): ", preview)
        self.assertIn(f"Steps [1 changed, {count + 1} added]", preview)

    def test_a_mapping_without_field_hashes_says_the_change_is_unknown(self) -> None:
        self.assertEqual("APPLIED", self.publish()["status"])
        state_path = self.run.run_dir / "integration-state" / "azure-devops.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        for entry in state["test_cases"].values():
            entry.pop("field_hashes", None)
            entry["content_hash"] = "an-older-definition"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        plan = self.prepare()
        self.assertTrue(all(op["changes"] is None for op in plan["operations"]["test_cases"] if op["action"] == "UPDATE"))
        self.assertIn("changed fields unknown", ado.publication_preview(plan))


class RepresentationAwareVerifyTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual("APPLIED", self.publish()["status"])
        self.key = next(iter(self.mapping()["test_cases"]))
        self.work_item = int(self.mapping()["test_cases"][self.key]["external_id"])
        self.fields = self.azure.items[self.work_item]["fields"]

    def test_a_reserialized_case_verifies_and_says_so(self) -> None:
        steps = self.fields["Microsoft.VSTS.TCM.Steps"].replace("</parameterizedString>", " </parameterizedString>")
        self.fields["Microsoft.VSTS.TCM.Steps"] = steps
        report = pub.verify(self.plan_path, self.azure)
        case = next(c for c in report["test_cases"] if c["export_key"] == self.key)
        self.assertEqual(("VERIFIED", ["Microsoft.VSTS.TCM.Steps"]), (case["status"], case["representation_only"]))
        self.assertEqual("UNCHANGED", self.ops(self.prepare())[self.key]["action"])  # no needless rewrite

    def test_a_changed_oracle_still_fails_read_back(self) -> None:
        self.fields["Microsoft.VSTS.TCM.Steps"] = "<steps id=\"0\" last=\"1\"></steps>"
        report = pub.verify(self.plan_path, self.azure)
        case = next(c for c in report["test_cases"] if c["export_key"] == self.key)
        self.assertEqual(("MISMATCH", "MATERIAL_MISMATCH"), (case["status"], case["differences"][0]["class"]))
        self.assertEqual("VERIFY_MISMATCH_REPAIR", self.ops(self.prepare())[self.key]["reason"])

    def test_an_unreadable_field_is_unverifiable_never_verified(self) -> None:
        self.fields["Microsoft.VSTS.TCM.Steps"] = "<steps><step"
        report = pub.verify(self.plan_path, self.azure)
        case = next(c for c in report["test_cases"] if c["export_key"] == self.key)
        self.assertEqual("UNVERIFIABLE", case["status"])
        self.assertEqual(("MISMATCH", 1), (report["status"], report["summary"]["unverifiable"]))
        self.assertEqual(64, len(case["differences"][0]["evidence"]["actual_sha256"]))  # raw evidence kept

    def test_an_unverifiable_read_back_never_authorizes_a_rewrite(self) -> None:
        self.fields["Microsoft.VSTS.TCM.Steps"] = "<steps><step"
        pub.verify(self.plan_path, self.azure)
        operation = self.ops(self.prepare())[self.key]
        self.assertEqual(("CONFLICT", "VERIFY_UNVERIFIABLE"), (operation["action"], operation["reason"]))


class RecoveryTests(Base):
    """PM-39/40, H02/H03/H06/H07: a journaled remote write is recorded only when proven complete;
    recovery never writes remotely and one writer holds the integration state at a time."""

    def state_path(self) -> Path:
        return self.run.run_dir / "integration-state" / "azure-devops.json"

    def fail_persistence_after(self, saves: int):
        real, calls = pub.persist_integration_state, {"n": 0}

        def flaky(run_dir, value):
            calls["n"] += 1
            if calls["n"] > saves:
                raise PermissionError(13, "synthetic: state file held by another process")
            return real(run_dir, value)
        return mock.patch.object(pub, "persist_integration_state", side_effect=flaky)

    def force_update(self) -> tuple[str, int]:
        self.publish()
        key, entry = next(iter(json.loads(self.state_path().read_text(encoding="utf-8"))["test_cases"].items()))
        state = json.loads(self.state_path().read_text(encoding="utf-8"))
        state["test_cases"][key]["content_hash"] = "changed-locally"
        self.state_path().write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual("UPDATE", self.ops(self.prepare())[key]["action"])
        return key, int(entry["external_id"])

    def test_an_interrupted_v280_publication_is_recovered_without_repeating_any_remote_write(self) -> None:
        """A v2.8.0 plan has no seal and wrote step text with the earlier single escaping. Its
        journal proves it was applied, so verify and recover accept it; apply does not."""
        legacy_fields = ado.work_item_fields
        markup = lambda payload: {**payload, "steps": [{**payload["steps"][0], "action": payload["steps"][0]["action"] + " <b>"}]
                                  + payload["steps"][1:]}
        with mock.patch.object(ado, "map_test_case", side_effect=lambda case, real=ado.map_test_case: markup(real(case))):
            with mock.patch.object(ado, "work_item_fields",
                                   side_effect=lambda p, k, step_text="html": legacy_fields(p, k, step_text="legacy")):
                self.prepare()
                plan = json.loads(self.plan_path.read_text(encoding="utf-8"))
                plan.pop("plan_digest")  # as v2.8.0 wrote it
                self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
                with self.fail_persistence_after(1), self.assertRaises(ado.PublicationError):
                    pub._apply_canonical(self.plan_path, plan, self.azure, confirmation=None, approved=True)  # v2.8.0 apply
            total, done = len(plan["operations"]["test_cases"]), len(self.azure.items)
            writes = len(self.azure.writes())
            with self.assertRaises(ado.PublicationError) as refused:
                pub.apply(self.plan_path, self.azure, approved=True)
            self.assertEqual("PLAN_UNBOUND", refused.exception.code)
            preview = pub.recover(self.plan_path, self.azure)
            self.assertEqual("LEGACY_JOURNALED", preview["plan_seal"])
            self.assertNotIn("CONFLICT", preview["summary"])  # compared with what v2.8.0 wrote, not today's writer
            self.assertEqual("RECOVERED", pub.recover(self.plan_path, self.azure, approved=True)["status"])
            report = pub.verify(self.plan_path, self.azure)
            self.assertTrue(all(c["status"] in {"VERIFIED", "MISSING", "NOT_PUBLISHED"} for c in report["test_cases"]), report)
            self.assertEqual(writes, len(self.azure.writes()))  # nothing written remotely by recover or verify
            plan = self.prepare()
        summary = plan["summary"]
        self.assertEqual(total - done, summary["create_test_cases"])  # nothing created twice
        recovered = [op for op in plan["operations"]["test_cases"] if op["action"] == "UPDATE"]
        self.assertTrue(all(op.get("reason") == "STEP_TEXT_ESCAPING" for op in recovered))  # the one explained update

    def test_an_unsealed_plan_nothing_proves_was_applied_is_refused(self) -> None:
        self.prepare()
        plan = json.loads(self.plan_path.read_text(encoding="utf-8"))
        plan.pop("plan_digest")
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        for phase in (lambda: pub.recover(self.plan_path, self.azure), lambda: pub.verify(self.plan_path, self.azure)):
            with self.assertRaises(ado.PublicationError) as caught:
                phase()
            self.assertEqual("PLAN_UNBOUND", caught.exception.code)

    def test_an_acknowledged_create_whose_state_was_not_saved_is_recovered_not_repeated(self) -> None:
        self.prepare()
        with self.fail_persistence_after(1):
            with self.assertRaises(ado.PublicationError) as raised:
                pub.apply(self.plan_path, self.azure, approved=True)
        self.assertEqual("STATE_PERSIST_FAILED", raised.exception.code)
        created = len(self.azure.items)
        preview = pub.recover(self.plan_path, self.azure)
        self.assertEqual(("PREVIEW", {"CONVERGED": 1, "RECOVERABLE": 1}), (preview["status"], preview["summary"]))
        self.assertEqual(1, len(json.loads(self.state_path().read_text(encoding="utf-8"))["test_cases"]))  # preview wrote nothing
        writes = len(self.azure.writes())
        self.assertEqual("RECOVERED", pub.recover(self.plan_path, self.azure, approved=True)["status"])
        self.assertEqual(writes, len(self.azure.writes()))  # recovery never writes remotely
        self.assertEqual(created, len(self.azure.items))
        self.assertEqual([], pub.uncertain_creates(self.run.run_dir))
        plan = self.prepare()  # the remaining operations, under a new plan and approval
        self.assertEqual("APPLIED", pub.apply(self.plan_path, self.azure, approved=True)["status"])
        cases = len(plan["operations"]["test_cases"])
        self.assertEqual(cases, len(self.azure.items))  # nothing created twice
        self.assertEqual("VERIFIED", pub.verify(self.plan_path, self.azure)["status"])
        self.assertEqual("NOTHING_TO_RECOVER", pub.recover(self.plan_path, self.azure)["status"])

    def test_a_person_editing_after_the_write_blocks_recovery(self) -> None:
        self.prepare()
        with self.fail_persistence_after(1):
            with self.assertRaises(ado.PublicationError):
                pub.apply(self.plan_path, self.azure, approved=True)
        lost = next(c for c in pub.recover(self.plan_path, self.azure)["cases"] if c["outcome"] == "RECOVERABLE")
        self.azure.edit(int(lost["work_item_id"]), **{"System.Description": "<p>edited by a tester</p>"})
        result = pub.recover(self.plan_path, self.azure, approved=True)
        case = next(c for c in result["cases"] if c["export_key"] == lost["export_key"])
        self.assertEqual(("NOTHING_TO_RECOVER", "CONFLICT", "REMOTE_CHANGED_AFTER_WRITE"),
                         (result["status"], case["outcome"], case["reason"]))
        self.assertNotIn(lost["export_key"], json.loads(self.state_path().read_text(encoding="utf-8"))["test_cases"])
        self.assertEqual(pub.EXIT_NEEDS_DECISION, pub.outcome_exit_code("recover", result))

    def test_an_update_whose_response_was_lost_is_proven_by_revision_and_content(self) -> None:
        for performed, outcome in ((True, "RECOVERABLE"), (False, "NOT_APPLIED")):
            with self.subTest(performed=performed):
                self.setUp()
                key, work_item = self.force_update()
                original = self.azure.update_test_case

                def lost(project_id, work_item_id, fields, expected_rev):
                    if performed:
                        original(project_id, work_item_id, fields, expected_rev)
                    raise LostResponse("connection reset")
                with mock.patch.object(self.azure, "update_test_case", side_effect=lost):
                    with self.assertRaises(LostResponse):
                        pub.apply(self.plan_path, self.azure, approved=True)
                case = next(c for c in pub.recover(self.plan_path, self.azure)["cases"] if c["export_key"] == key)
                self.assertEqual(outcome, case["outcome"])

    def test_receipts_of_another_plan_are_ignored(self) -> None:
        self.prepare()
        with self.fail_persistence_after(1):
            with self.assertRaises(ado.PublicationError):
                pub.apply(self.plan_path, self.azure, approved=True)
        self.plan_path.write_text(self.plan_path.read_text(encoding="utf-8") + " ", encoding="utf-8")  # another digest
        self.assertEqual("NOTHING_TO_RECOVER", pub.recover(self.plan_path, self.azure)["status"])

    def test_one_writer_at_a_time_and_a_held_lock_is_never_taken_over(self) -> None:
        self.prepare()
        lock = self.run.run_dir / "integration-state" / pub.LOCK_FILE
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text('{"pid": 1, "purpose": "apply"}', encoding="utf-8")
        for call in (lambda: pub.apply(self.plan_path, self.azure, approved=True),
                     lambda: pub.verify(self.plan_path, self.azure), lambda: pub.recover(self.plan_path, self.azure)):
            with self.assertRaises(ado.PublicationError) as raised:
                call()
            self.assertEqual("STATE_LOCKED", raised.exception.code)
        self.assertTrue(lock.exists())
        self.assertEqual([], [w for w in self.azure.writes() if w != "list_plan_test_cases"])
        lock.unlink()
        with self.fail_persistence_after(0), self.assertRaises(ado.PublicationError):
            pub.apply(self.plan_path, self.azure, approved=True)
        self.assertFalse(lock.exists())  # released after a failure too


class StrictExitCodeTests(unittest.TestCase):
    """PM-31: --strict gives every outcome its own exit status; the legacy default stays 0."""

    def test_the_outcome_matrix(self) -> None:
        cases = [("prepare", {"summary": {"conflicts": 0, "review_required": 0}}, 0),
                 ("prepare", {"summary": {"conflicts": 1}}, 3), ("prepare", {"summary": {"review_required": 2}}, 3),
                 ("apply", {"status": "APPLIED"}, 0), ("apply", {"status": "CONFLICTS"}, 3),
                 ("apply", {"status": "APPROVAL_REQUIRED"}, 4), ("apply", {"status": "NOT_APPLIED"}, 4),
                 ("verify", {"status": "VERIFIED"}, 0), ("verify", {"status": "MISMATCH"}, 5),
                 ("verify", {"status": "INCOMPLETE"}, 6), ("verify", {"status": "SOMETHING_NEW"}, 5)]
        for phase, result, code in cases:
            self.assertEqual(code, pub.outcome_exit_code(phase, result), (phase, result))

    def test_strict_only_changes_the_exit_status(self) -> None:
        import contextlib
        import io
        from unittest import mock
        conflict = {"status": "CONFLICTS", "writes": 0, "reason": "remote changed"}
        for strict, expected in ((False, 0), (True, 3)):
            out = io.StringIO()
            with mock.patch.object(pub, "read_json", return_value={"target": {"organization": {"url": "u"}}}), \
                    mock.patch.object(pub, "remote_for", return_value=object()), \
                    mock.patch.object(pub, "publication_preview", return_value=""), \
                    mock.patch.object(pub, "apply", return_value=conflict), contextlib.redirect_stdout(out):
                code = pub.main(["--apply", "plan.json", "--approved", *(["--strict"] if strict else [])])
            self.assertEqual(expected, code)
            self.assertIn('"strict_exit_code": 3', out.getvalue())  # machine-readable either way


class RestWireTests(unittest.TestCase):
    """The new REST calls, as sent on the wire (scripted opener; no network)."""

    def remote(self, responses):
        sent = []

        class Response:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(self.body).encode()

        class Token:
            def authorization_header(self):
                return "Bearer test"

        def opener(request):
            sent.append((request.get_method(), request.full_url, json.loads(request.data) if request.data else None))
            return Response(responses.pop(0))
        return ado.RestAzureRemote("https://dev.azure.example/org", Token(), opener=opener), sent

    def test_key_lookup_is_a_wiql_read(self) -> None:
        remote, sent = self.remote([{"workItems": [{"id": 5}]},
                                    {"value": [{"id": 5, "rev": 3, "fields": {"System.Title": "t",
                                                                              "System.Tags": "ftd-managed; ftd-key:canonical:TC-001"}}]}])
        self.assertEqual({"canonical:TC-001": [{"id": 5, "rev": 3}]}, remote.find_test_cases_by_key("p", ["canonical:TC-001"]))
        method, url, body = sent[0]
        self.assertEqual("POST", method)
        self.assertIn("/p/_apis/wit/wiql?api-version=7.1", url)
        self.assertIn("[System.Tags] CONTAINS 'ftd-managed'", body["query"])

    def test_tests_link_plan_and_rename_requests(self) -> None:
        remote, sent = self.remote([{"id": 5, "rev": 4}, {"id": 30, "rootSuite": {"id": 31}}, None])
        self.assertEqual({"id": 5, "rev": 4}, remote.add_requirement_link("p", 5, 777))
        self.assertEqual({"id": 30, "root_suite_id": 31}, remote.create_test_plan("p", "Release 2"))
        remote.rename_suite("p", 30, 32, "Invitations")
        (m1, u1, b1), (m2, u2, b2), (m3, u3, b3) = sent
        self.assertEqual(("PATCH", "add", "/relations/-", "Microsoft.VSTS.Common.TestedBy-Reverse"),
                         (m1, b1[0]["op"], b1[0]["path"], b1[0]["value"]["rel"]))
        self.assertTrue(b1[0]["value"]["url"].endswith("/_apis/wit/workItems/777"))
        self.assertEqual(("POST", {"name": "Release 2"}), (m2, b2))
        self.assertIn("/_apis/testplan/plans", u2)
        self.assertEqual(("PATCH", {"name": "Invitations"}), (m3, b3))
        self.assertIn("/Plans/30/suites/32", u3)

    def test_detail_reads_relations_and_fields(self) -> None:
        remote, _ = self.remote([{"id": 5, "rev": 2, "fields": {"System.State": "Design"},
                                  "relations": [{"rel": ado.TESTS_LINK, "url": "https://x/_apis/wit/workItems/777"}]}])
        detail = remote.get_work_item_detail("p", 5)
        self.assertEqual([{"rel": ado.TESTS_LINK, "target_id": 777}], detail["relations"])
        self.assertEqual("Design", detail["fields"]["System.State"])


if __name__ == "__main__":
    unittest.main()
