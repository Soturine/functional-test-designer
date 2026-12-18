"""T04 projection: declared variant-matrix rows reach the FTE handoff and the Azure description of
each case they link to, exactly as declared. No combination is generated, each listed case keeps its
own verdict, and a run without matrices keeps its handoff and Azure bytes."""
from __future__ import annotations

import unittest
from copy import deepcopy

from test_azure_publish import FakeAzure, TARGET  # first: it puts scripts/ on the path
from support import PackRun
from integrations import azure_devops as ado
import azure_export as az
import azure_publish as pub
import handoff
import pipeline

SOURCE = "docs/matrix.md"


def add_matrix_authority(pack: dict) -> None:
    pack["sources"][SOURCE] = {"role": "TECHNICAL_CONTEXT", "text": (
        "# Entry point and dropdown selection\n"
        "- On the member page, New starts an invitation by email.\n"
        "- An invitation link supports Existing and Expired. An expired link is refused.\n")}


class VariantMatrixProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts", add_matrix_authority)
        self.addCleanup(self.run.close)
        self.run.through("expansion")
        payload = deepcopy(self.run.pack["stages"]["procedures"])
        payload["variant_matrices"] = [{
            "name": "Invitation configurations", "axes": ["Input channel", "Dropdown selection"],
            "rows": [{"values": ["Member page", "New"], "cases": ["T1", "T3"],
                      "evidence": {"source": SOURCE, "reference": "member page"}},
                     {"values": ["Invitation link", "Expired"], "cases": ["TC-004"],
                      "evidence": {"source": SOURCE, "reference": "expired link"}}]}]
        pipeline.submit_stage(self.run.run_dir, "procedures", payload)
        pipeline.finalize_run(self.run.run_dir, ["JSON"])

    def test_the_handoff_carries_declared_rows_per_case(self) -> None:
        package = handoff.build_handoff(self.run.run_dir)
        self.assertEqual(1, len(package["variant_matrices"]))
        self.assertTrue(any("never fan out" in rule for rule in package["rules"]))
        by_id = {c["case_id"]: c for c in package["test_cases"]}
        first = by_id["TC-001"]["variant_rows"]
        self.assertEqual([("Invitation configurations", ["Member page", "New"], ["TC-003"])],
                         [(r["matrix"], r["values"], r["judged_with"]) for r in first])
        self.assertEqual(["TC-001"], by_id["TC-003"]["variant_rows"][0]["judged_with"])
        self.assertEqual([], by_id["TC-004"]["variant_rows"][0]["judged_with"])
        self.assertNotIn("variant_rows", by_id["TC-002"])
        rows = sum(len(c.get("variant_rows", [])) for c in package["test_cases"])
        self.assertEqual(3, rows)  # one per (row, case) declared: nothing generated

    def test_the_azure_description_lists_the_rows_a_case_judges(self) -> None:
        az.convert_run(self.run.run_dir)
        azure = FakeAzure()
        result = pub.prepare(self.run.run_dir, TARGET, azure)
        self.assertEqual("APPLIED", pub.apply(result["plan"], azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(result["plan"], azure)["status"])
        state = ado.load_integration_state(self.run.run_dir)["test_cases"]
        description = azure.items[int(state["canonical:TC-001"]["external_id"])]["fields"]["System.Description"]
        self.assertIn("<h3>Variant matrix rows</h3>", description)
        self.assertIn("Invitation configurations: Input channel=Member page, Dropdown selection=New "
                      "(also judged by TC-003)", description)
        other = azure.items[int(state["canonical:TC-002"]["external_id"])]["fields"]["System.Description"]
        self.assertNotIn("Variant matrix rows", other)


class AdrProjectionTests(unittest.TestCase):
    """After an ADR round the Azure packages keep the declared rows: an untouched case and a case
    the round updated (TC-002 in round 1) both still describe the rows they judge."""

    def test_rounds_keep_the_rows_in_delta_and_effective_packages(self) -> None:
        import adr
        import adr_azure
        import adr_support as fx
        run = PackRun("saas-accounts", add_matrix_authority)
        self.addCleanup(run.close)
        run.through("expansion")
        payload = deepcopy(run.pack["stages"]["procedures"])
        payload["variant_matrices"] = [{
            "name": "Invitation configurations", "axes": ["Input channel", "Dropdown selection"],
            "rows": [{"values": ["Member page", "New"], "cases": ["T1", "T2"],
                      "evidence": {"source": SOURCE, "reference": "member page"}}]}]
        pipeline.submit_stage(run.run_dir, "procedures", payload)
        pipeline.finalize_run(run.run_dir, ["HTML", "JSON", "MARKDOWN"])
        corpus = run.root / "docs" / "adr"
        fx.write_corpus(corpus)
        adr_id = adr.start_adr(run.run_dir, corpus)["adr_run_id"]
        adr.submit_analysis(run.run_dir, adr_id, fx.analysis())
        adr.submit_procedures(run.run_dir, adr_id, fx.procedures())
        adr.finalize_adr(run.run_dir, adr_id)

        expected = {c["case_id"]: c["variant_rows"] for c in handoff.build_handoff(run.run_dir, adr_id)["test_cases"]
                    if c.get("variant_rows")}
        self.assertEqual({"TC-001", "TC-002"}, set(expected))
        _, effective, _, _ = adr_azure._selected(run.run_dir, adr_id, "effective")
        by_id = {r["local_id"]: r for r in effective["test_cases"]}
        self.assertNotIn("adr", by_id["TC-001"])  # untouched: still the canonical record, rows included
        self.assertEqual(expected["TC-001"], by_id["TC-001"]["variant_rows"])
        self.assertEqual(expected["TC-002"], by_id["TC-002"]["variant_rows"])
        self.assertFalse(any("variant_rows" in r for cid, r in by_id.items() if cid not in expected))
        _, delta, _, _ = adr_azure._selected(run.run_dir, adr_id, "delta")
        updated = {r["local_id"]: r for r in delta["test_cases"]}
        self.assertEqual("UPDATE", updated["TC-002"]["adr"]["action"])
        self.assertEqual(["TC-001"], updated["TC-002"]["variant_rows"][0]["judged_with"])
        self.assertNotIn("variant_rows", updated["TC-013"])


class NoMatrixTests(unittest.TestCase):
    def test_a_run_without_matrices_has_no_new_keys(self) -> None:
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        run.finalize(("JSON",))
        package = handoff.build_handoff(run.run_dir)
        self.assertNotIn("variant_matrices", package)
        self.assertFalse(any("variant_rows" in c for c in package["test_cases"]))
        self.assertFalse(any("never fan out" in rule for rule in package["rules"]))


if __name__ == "__main__":
    unittest.main()
