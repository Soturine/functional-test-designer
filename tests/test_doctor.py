"""DGF-01 / DGF-05: the environment check reports, never changes. It names the interpreter that
actually runs, flags a Store alias, a shared global interpreter, missing packages and stale command
wrappers, and never writes anything."""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import doctor  # noqa: E402


def codes(report: dict) -> set[str]:
    return {f["code"] for f in report["findings"]}


class DoctorTests(unittest.TestCase):
    def test_it_reports_the_interpreter_that_runs_and_changes_nothing(self) -> None:
        report = doctor.check()
        self.assertEqual(sys.executable, report["interpreter"]["executable"])
        self.assertEqual(0, report["changes_made"])
        self.assertTrue(report["required"]["jsonschema"]["importable"])
        self.assertIn("py -3.11 -m venv .venv-ftd", report["suggested_commands"]["windows_powershell"])

    def test_a_store_alias_a_global_interpreter_and_a_missing_package_are_flagged(self) -> None:
        store = r"C:\Users\someone\AppData\Local\Microsoft\WindowsApps\python.exe"
        real_find = doctor.importlib.util.find_spec
        with mock.patch.object(doctor.sys, "executable", store), \
                mock.patch.object(doctor.sys, "prefix", doctor.sys.base_prefix), \
                mock.patch.object(doctor.importlib.util, "find_spec",
                                  side_effect=lambda name: None if name == "yaml" else real_find(name)):
            report = doctor.check()
        self.assertTrue({"STORE_ALIAS", "NOT_ISOLATED", "MISSING_PACKAGE"} <= codes(report))
        self.assertEqual("ERROR", report["status"])

    def test_an_old_interpreter_is_an_error(self) -> None:
        with mock.patch.object(doctor.sys, "version_info", (3, 10, 9)):
            self.assertIn("PYTHON_TOO_OLD", codes(doctor.check()))

    def test_wrappers_missing_differing_or_matching(self) -> None:
        project = Path(tempfile.mkdtemp(prefix="ftd doctor é "))  # spaces and non-ASCII on purpose
        self.addCleanup(shutil.rmtree, project, True)
        shipped = sorted((doctor.SKILL_ROOT / ".claude" / "commands").glob("ftd-*.md"))
        (project / ".claude" / "commands").mkdir(parents=True)
        shutil.copy(shipped[0], project / ".claude" / "commands" / shipped[0].name)
        (project / ".claude" / "commands" / shipped[1].name).write_text("old copy", encoding="utf-8")
        before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*"))
        state = doctor.check(project)["wrappers"][".claude/commands"]
        self.assertEqual([shipped[0].name], state["matches"])
        self.assertEqual([shipped[1].name], state["differs"])
        self.assertEqual(len(shipped) - 2, len(state["missing"]))
        self.assertEqual(before, sorted(p.relative_to(project).as_posix() for p in project.rglob("*")))

    def test_the_command_line_exit_code_follows_the_status(self) -> None:
        with mock.patch.object(doctor, "check", return_value={"status": "ERROR"}), mock.patch("builtins.print"):
            self.assertEqual(1, doctor.main([]))
        with mock.patch.object(doctor, "check", return_value={"status": "OK"}), mock.patch("builtins.print"):
            self.assertEqual(0, doctor.main([]))


if __name__ == "__main__":
    unittest.main()
