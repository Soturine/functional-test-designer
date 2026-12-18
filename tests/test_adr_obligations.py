"""PM-15: an approved decision that changes or supersedes an earlier decision versions the coverage
points that decision created. The old statement is kept as evidence, the point states the current
rule, and a point whose witnesses still describe the old rule is not credited as current coverage."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adr_support as fx  # noqa: E402
import adr  # noqa: E402


def document(*cases: str) -> dict:
    return {"case_states": {c: {"state": "ACTIVE"} for c in cases},
            "cases": [{"id": c, "coverage_point_refs": ["CP-1"], "test_basis": "ACCEPTANCE"} for c in cases],
            "coverage_points": [{"id": "CP-1", "statement": "old rule", "target_refs": list(cases),
                                 "adr_decision": "ADR-1"}]}


def analysis(decision: str = "ADR-2", replaces: str = "ADR-1", relationship: str = "CHANGES",
             status: str = "APPROVED", updated: tuple[str, ...] = ()) -> dict:
    return {"decisions": [{"id": decision, "status": status, "relationship": relationship,
                           "previous_authority": {"decisions": [replaces], "requirements": []},
                           "statement": f"rule of {decision}"}],
            "test_cases": [{"id": c, "action": "UPDATE", "decisions": [decision]} for c in updated]}


class ObligationVersionTests(unittest.TestCase):
    def test_a_changed_decision_versions_its_point_without_rewriting_history(self) -> None:
        fixture = fx.AdrRun()
        self.addCleanup(fixture.close)
        fx.write_corpus(fixture.corpus)
        first = fixture.round()["adr_run_id"]
        old = next(p for p in adr.load_effective(fixture.run_dir, first)["coverage_points"] if p["id"] == "CP-009")
        (fixture.corpus / fx.ROUND2_FILE).write_text(fx.ROUND2_TEXT, encoding="utf-8")
        result = fixture.round(fx.round2_analysis(), fx.round2_procedures())
        effective = adr.load_effective(fixture.run_dir, result["adr_run_id"])
        point = next(p for p in effective["coverage_points"] if p["id"] == "CP-009")
        decision = next(d for d in effective["decisions"] if d["id"] == "ADR-008")
        self.assertEqual(old["statement"], point["statement"])  # historic evidence is immutable
        self.assertEqual(decision["statement"], point["effective_statement"])
        version = point["statement_versions"][-1]
        self.assertEqual(("ADR-008", "ADR-007", "MIGRATED", ["TC-013"], []),
                         (version["decision"], version["replaces"], version["migration"],
                          version["migrated_witnesses"], version["pending_witnesses"]))
        self.assertEqual(0, result["metrics"]["effective_unmigrated_points"])
        self.assertFalse([w for w in result["warnings"] if w.startswith("OBLIGATION_NOT_MIGRATED")])

    def test_witnesses_left_on_the_old_rule_are_not_current_coverage(self) -> None:
        doc = document("TC-1", "TC-2")
        adr.supersede_obligations(doc, analysis(updated=("TC-1",)), "adr-002")
        version = doc["coverage_points"][0]["statement_versions"][-1]
        self.assertEqual(("PARTIAL", ["TC-1"], ["TC-2"]),
                         (version["migration"], version["migrated_witnesses"], version["pending_witnesses"]))
        self.assertEqual(["CP-1"], adr.unmigrated_points(doc))
        warning = adr.obligation_warnings(doc, "adr-002")[0]
        self.assertIn("OBLIGATION_NOT_MIGRATED: CP-1", warning)
        self.assertIn("TC-2", warning)
        unmigrated = document("TC-1")
        adr.supersede_obligations(unmigrated, analysis(), "adr-002")
        self.assertEqual("NOT_MIGRATED", unmigrated["coverage_points"][0]["statement_versions"][-1]["migration"])

    def test_a_chain_follows_the_current_decision(self) -> None:
        doc = document("TC-1")
        adr.supersede_obligations(doc, analysis(updated=("TC-1",)), "adr-002")
        adr.supersede_obligations(doc, analysis("ADR-3", "ADR-2", "SUPERSEDES", updated=("TC-1",)), "adr-003")
        point = doc["coverage_points"][0]
        self.assertEqual(["ADR-1", "ADR-2"], [v["replaces"] for v in point["statement_versions"]])
        self.assertEqual(("old rule", "rule of ADR-3", "ADR-3"),
                         (point["statement"], point["effective_statement"], point["effective_decision"]))
        self.assertEqual([], adr.obligation_warnings(doc, "adr-003"))

    def test_other_decisions_leave_points_alone(self) -> None:
        for decision in (analysis(status="DRAFT"), analysis(relationship="ADDS_BEHAVIOR"),
                         analysis(replaces="ADR-9")):
            with self.subTest(decision["decisions"][0]):
                doc = document("TC-1")
                before = copy.deepcopy(doc)
                adr.supersede_obligations(doc, decision, "adr-002")
                self.assertEqual(before, doc)


if __name__ == "__main__":
    unittest.main()
