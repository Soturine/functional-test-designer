"""The report's first screen: plain words, counts that match the suite, and a closed page policy."""
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import render  # noqa: E402
import report_overview as overview  # noqa: E402


def _case(number: int, status: str) -> dict:
    return {"id": f"TC-{number:03}", "title": f"Case {number}", "status": status}


def _text(html: str, pattern: str) -> str:
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", "", re.search(pattern, html, re.S)[1])).strip()


class ReportOverviewTests(unittest.TestCase):
    def test_both_languages_have_the_same_texts(self) -> None:
        self.assertEqual(set(overview.TEXT["en"]), set(overview.TEXT["pt"]))
        self.assertEqual(set(overview.PLAIN["en"]), set(overview.PLAIN["pt"]))
        for key, text in overview.TEXT["en"].items():
            self.assertEqual("{n}" in text, "{n}" in overview.TEXT["pt"][key], key)

    def test_the_headline_never_promises_more_than_the_suite(self) -> None:
        def headline(*statuses: str) -> str:
            cases = [_case(n, s) for n, s in enumerate(statuses, 1)]
            return _text(overview.hero(cases, 2, [], [], "en"), "<h1>(.*?)</h1>")
        self.assertEqual("2 tests were designed from 2 rules of the product. All of them can be run now.",
                         headline("READY", "READY"))
        self.assertEqual("2 tests were designed from 2 rules of the product. 1 can be run now.",
                         headline("READY", "BLOCKED_TEST_DATA"))
        self.assertEqual("1 test was designed from 2 rules of the product. None of them can be run yet.",
                         headline("NEEDS_REVIEW"))
        self.assertIn("None of them can be run yet.", headline())

    def test_what_waits_for_a_person_is_counted_by_kind(self) -> None:
        cases = [_case(1, "READY"), _case(2, "NEEDS_REVIEW"), _case(3, "BLOCKED_ENVIRONMENT"), _case(4, "BLOCKED")]
        html = overview.hero(cases, 1, [{"blocking": True}, {"blocking": False}, {"blocking": True}], [{}], "pt")
        rows = re.findall(r"<b>(\d+)</b><span><strong>(.*?)</strong>", html)
        self.assertEqual([("2", "Perguntas que travam alguns testes"), ("1", "Pontos em que as fontes discordam"),
                          ("2", "Testes que ainda não podem ser executados"), ("1", "Testes para ler antes de executar"),
                          ("1", "Perguntas que podem esperar")], rows)
        self.assertIn("Nada está esperando uma decisão.", overview.hero([_case(1, "READY")], 1, [], [], "pt"))

    def test_an_unknown_language_or_code_falls_back(self) -> None:
        self.assertEqual("Can be run", overview.plain("READY", "de"))
        self.assertEqual("SOMETHING_NEW", overview.plain("SOMETHING_NEW", "pt"))

    def test_the_page_runs_only_its_own_script_and_style(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            shutil.copytree(ROOT / "examples" / "expected-output", output)
            render.render_markdown(output)
            page = render.render_report(output).read_text(encoding="utf-8")
        policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
        self.assertNotIn("unsafe", policy)
        for tag, name in (("script", "script-src"), ("style", "style-src")):
            body = re.search(rf"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            self.assertIn(f"{name} {overview.pin(body)}", policy)
        self.assertNotRegex(page, r"<[^>]+\s(?:style|on\w+)=")


if __name__ == "__main__":
    unittest.main()
