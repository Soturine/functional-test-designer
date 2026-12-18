"""T07: a person runs a case without knowing the system. Fixture names stay the contract automation
and the FTE use; when people execute, each fixture also says what it is, what makes it usable, how to
find or prepare it and how it differs from its siblings. The runtime checks structure only."""
from __future__ import annotations

import json
import unittest

from support import PackRun
from common import StageError
import handoff
import pipeline
from integrations.azure_devops import setup_step_of

HOW = "Na tela de cadastro, filtrar pelos registros descritos e escolher o primeiro disponível"


def manual(details: bool = True, extra=None):
    """The logistics pack run by people; optionally every fixture says how to obtain it."""
    def mutate(pack: dict) -> None:
        pack["profile"] = {"modality": "MANUAL"}
        if details:
            for procedure in pack["stages"]["procedures"]["procedures"]:
                for row in procedure["test_data"]:
                    row["how_to_obtain"] = HOW
        if extra:
            extra(pack)
    return mutate


def first(pack: dict) -> dict:
    return pack["stages"]["procedures"]["procedures"][0]


class HumanFixtureTests(unittest.TestCase):
    def run_through(self, mutate) -> PackRun:
        run = PackRun("logistics-storage", mutate)
        self.addCleanup(run.close)
        run.start()
        run.submit("design")
        run.submit("expansion")
        return run

    def refused(self, mutate) -> str:
        run = self.run_through(mutate)
        with self.assertRaises(StageError) as raised:
            run.submit("procedures")
        return " ".join(raised.exception.errors)

    def test_people_need_to_know_how_to_find_or_prepare_every_fixture(self) -> None:
        errors = self.refused(manual(details=False))
        self.assertIn("'OPERADOR_A': people run this suite (MANUAL)", errors)
        self.assertIn("how_to_obtain", errors)

    def test_details_reach_the_reports_the_handoff_and_the_runner(self) -> None:
        def entity(pack: dict) -> None:
            row = first(pack)["test_data"][0]
            row.update({"entity": "usuário operador", "eligibility": ["perfil de operador ativo", "sem bloqueio"]})
        run = self.run_through(manual(extra=entity))
        run.submit("procedures")
        pipeline.finalize_run(run.run_dir, ["JSON"])
        pipeline.render_run(run.run_dir, ["MARKDOWN", "HTML"])
        output = run.artifacts / "output"
        markdown = "\n".join(p.read_text(encoding="utf-8") for p in (output / "test-cases-md").glob("*.md"))
        self.assertIn(f"  - Como localizar ou preparar: {HOW}", markdown)
        self.assertIn("  - Deve atender: perfil de operador ativo; sem bloqueio", markdown)
        self.assertIn("Como localizar ou preparar", (output / "report.html").read_text(encoding="utf-8"))
        rows = [row for case in handoff.build_handoff(run.run_dir)["test_cases"] for row in case["test_data"]]
        operator = next(r for r in rows if r.get("entity"))
        self.assertEqual(("OPERADOR_A", ["perfil de operador ativo", "sem bloqueio"]),
                         (operator["name"], operator["eligibility"]))
        step = setup_step_of({"setup_step": True, "preconditions": [], "test_data": [operator]})
        self.assertIn(f"How to find or prepare it: {HOW}", step["action"])

    def test_a_fixture_no_source_describes_is_declared_not_invented(self) -> None:
        def missing(pack: dict) -> None:
            procedure = first(pack)
            procedure["test_data"][0].pop("how_to_obtain")
            procedure.setdefault("unknowns", []).append(
                {"kind": "MISSING_FIXTURE", "detail": "nenhuma fonte diz como obter OPERADOR_A neste ambiente"})
        run = self.run_through(manual(extra=missing))
        run.submit("procedures")  # accepted: the gap is explicit and the case is not READY

    def test_an_entity_needs_eligibility_and_siblings_need_their_difference(self) -> None:
        def twins(pack: dict) -> None:
            rows = first(pack)["test_data"]
            rows[0]["entity"] = "registro"
            rows[1]["entity"] = "registro"
        errors = self.refused(manual(extra=twins))
        self.assertIn("state what it must satisfy to be usable (eligibility)", errors)
        self.assertIn("say how they differ (differs_from)", errors)

    def test_a_difference_names_another_fixture_of_the_case_whoever_runs_it(self) -> None:
        def stray(pack: dict) -> None:
            first(pack)["test_data"][0]["differs_from"] = [{"name": "LOTE_INEXISTENTE_A", "difference": "outro lote"}]
        run = self.run_through(stray)
        with self.assertRaises(StageError) as raised:
            run.submit("procedures")
        self.assertIn("differs_from names 'LOTE_INEXISTENTE_A'", " ".join(raised.exception.errors))

    def test_without_details_a_default_run_renders_test_data_as_before(self) -> None:
        run = self.run_through(None)
        run.submit("procedures")
        pipeline.finalize_run(run.run_dir, ["JSON"])
        cases = [json.loads(p.read_text(encoding="utf-8")) for p in (run.artifacts / "output" / "test-cases").glob("*.json")]
        self.assertTrue(cases)
        self.assertTrue(all(set(row) == {"name", "description"} for case in cases for row in case["test_data"]))


if __name__ == "__main__":
    unittest.main()
