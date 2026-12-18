"""PM-35: an opt-in reason at the end of a flagged Azure title, from what canonical state records.
The prefix grammar, the FTD id, the base title and identity (`ftd-key:`) are unchanged; nothing is
invented; READY stays undecorated; off by default."""
from __future__ import annotations

import json
import unittest

from test_azure_publish import TARGET, PublisherTestCase  # first: it puts scripts/ on the path
from integrations import azure_devops as ado
import azure_publish as pub

BASE = {"ftd_id": "TC-007", "title": "Convite expirado é recusado", "status": "NEEDS_REVIEW", "title_reason": True}


class TitleReasonTests(unittest.TestCase):
    def test_the_reason_comes_from_blocking_questions_then_declared_gaps_then_related_questions(self) -> None:
        self.assertEqual("[REVIEW] TC-007 — Convite expirado é recusado (waits for Q-002, Q-004)",
                         ado.azure_title({**BASE, "blocking_question_refs": ["Q-002", "Q-004"], "question_refs": ["Q-1"]}))
        gaps = [{"kind": "MISSING_ORACLE", "affects": "EXECUTION"}, {"kind": "UNKNOWN_SETUP_PATH", "affects": "EXECUTION"},
                {"kind": "MISSING_LOCATOR", "affects": "AUTOMATION_ONLY"}]
        self.assertTrue(ado.azure_title({**BASE, "readiness_reasons": gaps}).endswith("(needs oracle, unknown setup path)"))
        self.assertTrue(ado.azure_title({**BASE, "question_refs": ["Q-003"]}).endswith("(see Q-003)"))

    def test_nothing_known_nothing_shown_and_ready_or_default_stay_as_before(self) -> None:
        plain = "[REVIEW] TC-007 — Convite expirado é recusado"
        self.assertEqual(plain, ado.azure_title(BASE))
        self.assertEqual(plain, ado.azure_title({**BASE, "title_reason": False, "question_refs": ["Q-003"]}))
        self.assertEqual("TC-007 — Convite expirado é recusado",
                         ado.azure_title({**BASE, "status": "READY", "question_refs": ["Q-003"]}))

    def test_a_long_title_keeps_its_reason_within_the_azure_limit(self) -> None:
        title = ado.azure_title({**BASE, "title": "x" * 400, "blocking_question_refs": ["Q-002"]})
        self.assertEqual(ado.AZURE_TITLE_LIMIT, len(title))
        self.assertTrue(title.startswith("[REVIEW] TC-007 — x") and title.endswith("… (waits for Q-002)"))
        many = ado.title_reason({**BASE, "blocking_question_refs": [f"Q-{n:03d}" for n in range(40)]})
        self.assertEqual(ado.TITLE_REASON_LIMIT, len(many))


class TitleReasonPublicationTests(PublisherTestCase):
    def test_it_is_opt_in_at_prepare_and_switching_it_on_is_a_visible_update(self) -> None:
        self.prepare()
        pub.apply(self.plan_path(), self.azure, approved=True)
        pub.prepare(self.run.run_dir, TARGET, self.azure, title_reason=True)
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        flagged = [o for o in plan["operations"]["test_cases"] if o["payload"].get("status") != "READY"
                   and ado.title_reason(o["payload"])]
        self.assertTrue(flagged)
        self.assertGreater(plan["summary"]["update_test_cases"], 0)
        ready = [o for o in plan["operations"]["test_cases"] if o["payload"].get("status") == "READY"]
        self.assertTrue(all(not ado.title_reason(o["payload"]) for o in ready))


if __name__ == "__main__":
    unittest.main()
