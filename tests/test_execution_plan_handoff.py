"""PM-33: the semantic execution plan reaches the FTE handoff. Phase order stays a recommended
sequence and a declared dependency a mandatory predecessor. After an ADR round the plan is not
re-declared: a created case is listed as unplanned, and a retired predecessor is named apart."""
from __future__ import annotations

import unittest
from copy import deepcopy

from test_azure_publish import FakeAzure  # noqa: F401  first: it puts scripts/ on the path
from support import PackRun
import adr
import adr_support as fx
import handoff
import pipeline


def with_plan(run: PackRun) -> None:
    run.through("expansion")
    payload = deepcopy(run.pack["stages"]["procedures"])
    payload["execution_plan"] = {
        "phases": [
            {"name": "Independent starting states", "parallel": True,
             "cases": [item["test"] for item in payload["procedures"] if item["test"] not in ("T3", "T1")]},
            {"name": "Invitation lifecycle checks", "cases": ["T3", "TC-001"]},
        ],
        "dependencies": [{"before": "T3", "after": "T1",
                          "reason": "The available seat must be restored before reusing the account.",
                          "evidence": {"source": "docs/requirements.md", "reference": "BR-01"}}],
    }
    pipeline.submit_stage(run.run_dir, "procedures", payload)
    pipeline.finalize_run(run.run_dir, ["HTML", "JSON", "MARKDOWN"])


class ExecutionPlanHandoffTests(unittest.TestCase):
    def test_canonical_and_adr_handoffs_carry_the_plan_without_inventing_positions(self) -> None:
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        with_plan(run)

        package = handoff.build_handoff(run.run_dir)
        self.assertEqual([], package["execution_plan"]["unplanned"])
        self.assertTrue(any("mandatory predecessor" in rule for rule in package["rules"]))
        by_id = {c["case_id"]: c for c in package["test_cases"]}
        self.assertEqual({"phase": "Invitation lifecycle checks", "phase_number": 2, "parallel": False,
                          "mandatory_predecessors": ["TC-003"]}, by_id["TC-001"]["execution_order"])
        self.assertEqual([], by_id["TC-003"]["execution_order"]["mandatory_predecessors"])
        self.assertTrue(by_id["TC-002"]["execution_order"]["parallel"])

        corpus = run.root / "docs" / "adr"
        fx.write_corpus(corpus)
        adr_id = adr.start_adr(run.run_dir, corpus)["adr_run_id"]
        adr.submit_analysis(run.run_dir, adr_id, fx.analysis())
        adr.submit_procedures(run.run_dir, adr_id, fx.procedures())
        adr.finalize_adr(run.run_dir, adr_id)
        effective = handoff.build_handoff(run.run_dir, adr_id)
        self.assertEqual(["TC-013"], effective["execution_plan"]["unplanned"])
        by_id = {c["case_id"]: c for c in effective["test_cases"]}
        self.assertNotIn("execution_order", by_id["TC-013"])  # created by the round: no invented position
        self.assertEqual(["TC-003"], by_id["TC-001"]["execution_order"]["mandatory_predecessors"])

    def test_a_retired_predecessor_is_named_apart(self) -> None:
        plan = {"phases": [{"name": "A", "cases": ["TC-001"], "parallel": False},
                           {"name": "B", "cases": ["TC-002"], "parallel": False}],
                "dependencies": [{"before": "TC-001", "after": "TC-002", "reason": "r", "evidence": {}}]}
        states = {"TC-001": {"state": "SUPERSEDED"}, "TC-002": {"state": "ACTIVE"}}
        summary, order = handoff.execution_order(plan, states)
        self.assertEqual([], order["TC-002"]["mandatory_predecessors"])
        self.assertEqual(["TC-001"], order["TC-002"]["retired_predecessors"])
        self.assertEqual(["TC-001"], summary["retired_in_plan"])

    def test_a_run_without_a_plan_keeps_its_handoff(self) -> None:
        self.assertEqual(({}, {}), handoff.execution_order(None, {}))
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        run.finalize(("JSON",))
        package = handoff.build_handoff(run.run_dir)
        self.assertNotIn("execution_plan", package)
        self.assertFalse(any("execution_order" in c for c in package["test_cases"]))


if __name__ == "__main__":
    unittest.main()
