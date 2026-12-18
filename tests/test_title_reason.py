"""PM-35: an opt-in reason at the end of a flagged Azure title, from what canonical state records.
The prefix grammar, the FTD id, the base title and identity (`ftd-key:`) are unchanged; nothing is
invented; READY stays undecorated; off by default."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from test_azure_publish import FakeAzure, TARGET, PublisherTestCase  # first: it puts scripts/ on the path
from support import PackRun
from integrations import azure_devops as ado
import azure_export as az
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

    def test_localized_reasons_keep_the_status_prefix_and_canonical_id(self) -> None:
        for locale, waiting, gap in (("pt-BR", "aguarda", "requer oráculo"),
                                     ("es", "pendiente de", "requiere oráculo")):
            with self.subTest(locale=locale):
                base = {**BASE, "title_reason_locale": locale}
                self.assertEqual(f"[REVIEW] TC-007 — {BASE['title']} ({waiting} Q-002)",
                                 ado.azure_title({**base, "blocking_question_refs": ["Q-002"]}))
                self.assertTrue(ado.azure_title({
                    **base, "readiness_reasons": [{"kind": "MISSING_ORACLE", "affects": "EXECUTION"}],
                }).endswith(f"({gap})"))
                self.assertTrue(ado.azure_title({**base, "question_refs": ["Q-002"]}).endswith("(consulte Q-002)"))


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

    def test_publication_uses_the_frozen_run_locale(self) -> None:
        def flag_procedure(pack):
            pack["stages"]["procedures"]["procedures"][0]["unknowns"] = [
                {"kind": "AMBIGUOUS_POLICY", "detail": "La política requiere una aclaración."},
            ]

        run = PackRun("erp-sales-orders", flag_procedure)
        self.addCleanup(run.close)
        run.finalize(("JSON",))
        az.convert_run(run.run_dir, case_context=True, question_details=True)
        azure = FakeAzure()
        result = pub.prepare(run.run_dir, TARGET, azure, title_reason=True)
        plan_path = Path(result["plan"])
        self.assertEqual("APPLIED", pub.apply(plan_path, azure, approved=True)["status"])
        self.assertEqual("VERIFIED", pub.verify(plan_path, azure)["status"])
        titles = [item["fields"]["System.Title"] for item in azure.items.values()]
        self.assertTrue(any(title.startswith(("[REVIEW]", "[BLOCKED]", "[EXPLORATORY]"))
                            and any(f" ({suffix} " in title for suffix in ("pendiente de", "requiere", "consulte"))
                            for title in titles))


if __name__ == "__main__":
    unittest.main()
