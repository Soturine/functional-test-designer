"""Non-regression against v2.6.0 for what the v2.4.2 firewall does not cover: ADR maintenance over three
consecutive rounds and native-first reading records (see regression_snapshot_v260.py).

Every difference from the baseline the v2.6.0 implementation wrote must match one INTENDED change,
and every INTENDED change must still occur — so the list can neither hide a new regression nor
outlive the change it documents. Adding an entry is a deliberate act that needs the reason here and
in docs/v2.7.0/qualification.md; rewriting the fixture to make a difference disappear is not allowed.
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import regression_snapshot_v260 as snap  # noqa: E402
from test_regression_firewall import differences  # noqa: E402

ROUNDS = r"/adr/adr-00[123]"
INTENDED = {
    # ADR defect C: a requirement only related to a decision is context, not coverage, so an updated case
    # no longer gains REQ-002 / FR-02, and its coverage points and Azure tags follow.
    rf"^{ROUNDS}/(cases|requirement_refs|source_identifiers)/TC-0(02|13)$": "defect C",
    rf"^{ROUNDS}/coverage_points$": "defect C",
    rf"^{ROUNDS}/delta/emitted/(canonical:TC-002|adr:TC-013)/(tags|v1/requirement_refs)$": "defect C",
    # ADR defect D: an unclear meeting note is a Question, never a minted requirement (REQ-006); the
    # Question now points at the requirement it concerns.
    rf"^{ROUNDS}/questions$": "defect D",
    # additive: executor lineage in FTD_METADATA_V1 for rounds finalized by v2.7.0
    rf"^{ROUNDS}/delta/emitted/[^/]+/v1/maintenance$": "FTE lineage (additive)",
    # additive counters of the typed maintenance intents
    rf"^{ROUNDS}/metrics/(corrected_cases|retraced_cases|consolidated_cases|stale_claim_exercises_removed)$": "new metrics",
    rf"^{ROUNDS}/delta/diagnostics/consolidation_proposals$": "new diagnostic",
    # v2.8.0 DF-10 (additive): whole-suite totals labelled apart from the round's own counts
    rf"^{ROUNDS}/metrics/effective_(active|retired|review|blocked)_cases$": "effective-suite totals",
    rf"^{ROUNDS}/metrics/effective_uncovered_points$": "effective-suite totals",
    # v2.9.0 PM-15 (additive): coverage points whose witnesses still describe a superseded decision
    rf"^{ROUNDS}/metrics/effective_unmigrated_points$": "PM-15 effective-suite total",
}


class V260RegressionTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.expected = json.loads(snap.FIXTURE.read_text(encoding="utf-8"))
        cls.found = differences(cls.expected, json.loads(json.dumps(snap.snapshot(), sort_keys=True)))

    def test_every_difference_from_v260_is_an_intended_change(self) -> None:
        unexplained = [d for d in self.found if not any(re.match(p, d.split(": ", 1)[0]) for p in INTENDED)]
        self.assertEqual([], unexplained, "behavior changed since v2.6.0 without a documented reason:\n" + "\n".join(unexplained))

    def test_every_intended_change_still_occurs(self) -> None:
        unused = [p for p in INTENDED if not any(re.match(p, d.split(": ", 1)[0]) for d in self.found)]
        self.assertEqual([], unused, "an INTENDED entry no longer matches any difference; remove it")

    def test_native_first_reading_is_unchanged(self) -> None:
        self.assertEqual([], [d for d in self.found if d.startswith("/reading")])

    def test_the_baseline_covers_three_rounds_and_every_pack(self) -> None:
        self.assertEqual({"adr-001", "adr-002", "adr-003"}, set(self.expected["adr"]))
        self.assertEqual(6, len(self.expected["reading"]))
        self.assertEqual("SUPERSEDED", self.expected["adr"]["adr-003"]["states"]["TC-005"]["state"])


if __name__ == "__main__":
    unittest.main()
