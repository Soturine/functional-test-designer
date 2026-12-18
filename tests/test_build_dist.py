"""DGF-05 / DGF-09: optional runtime-only archive and optional Claude Code plugin. Both are built
from the tracked tree, reproducibly, and must work on their own: the installed copy runs the six
domain packs and the environment check without the repository around it. The full distribution
and the traditional install stay as they are."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_dist  # noqa: E402

LINK = re.compile(r"\]\((?!https?:|#|mailto:)([^)#\s]+)")


def tracked() -> set[str] | None:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None  # an exported tree without git: the folder walk is all there is
    return set(out.splitlines())


class RuntimeDistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name)
        cls.result = build_dist.build_runtime(cls.out / "a")
        cls.archive = Path(cls.result["archive"])
        with zipfile.ZipFile(cls.archive) as archive:
            archive.extractall(cls.out / "installed")
        cls.skill = cls.out / "installed" / build_dist.NAME

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_the_build_is_reproducible(self) -> None:
        again = build_dist.build_runtime(self.out / "b")
        self.assertEqual(self.result["sha256"], again["sha256"])

    def test_only_tracked_runtime_files_and_no_development_folders(self) -> None:
        files = build_dist.runtime_files()
        known = tracked()
        if known is not None:
            self.assertEqual([], sorted(set(files) - known))
        self.assertFalse([f for f in files if f.startswith(("tests/", "examples/", "docs/history/"))])
        self.assertIn("docs/instructions.md", files)
        self.assertIn("SKILL.md", files)
        self.assertTrue(any(f.startswith("benchmarks/domains/") for f in files))

    def test_the_manifest_matches_every_file(self) -> None:
        manifest = json.loads((self.skill / "DISTRIBUTION.json").read_text(encoding="utf-8"))
        self.assertEqual(build_dist.version(), manifest["version"])
        for name, entry in manifest["files"].items():
            self.assertEqual(entry["sha256"], hashlib.sha256((self.skill / name).read_bytes()).hexdigest(), name)
        on_disk = {p.relative_to(self.skill).as_posix() for p in self.skill.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts}  # written by the self-test run
        self.assertEqual(on_disk - {"DISTRIBUTION.json"}, set(manifest["files"]))

    def test_agent_documents_link_only_inside_the_distribution(self) -> None:
        for document in [self.skill / "SKILL.md", *(self.skill / "entrypoints").glob("*.md"),
                         *(self.skill / "references").glob("*.md")]:
            for target in LINK.findall(document.read_text(encoding="utf-8")):
                with self.subTest(document=document.name, target=target):
                    self.assertTrue((document.parent / target).resolve().exists())

    def test_the_installed_copy_runs_on_its_own(self) -> None:
        packs = subprocess.run([sys.executable, "-X", "utf8", "scripts/benchmark.py", "packs"], cwd=self.skill,
                               capture_output=True, text=True, timeout=900)
        self.assertEqual(0, packs.returncode, packs.stderr[-2000:])
        self.assertEqual(6, packs.stdout.count('"status": "PASS"'))
        doctor = subprocess.run([sys.executable, "-X", "utf8", "scripts/doctor.py", "--project", str(self.skill)],
                                cwd=self.skill, capture_output=True, text=True, timeout=120)
        report = json.loads(doctor.stdout)
        self.assertNotEqual("ERROR", report["status"])
        for folder in (".claude/commands", ".cursor/commands"):  # the archive carries its own wrappers
            self.assertEqual(([], []), (report["wrappers"][folder]["missing"], report["wrappers"][folder]["differs"]))


class PluginDistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        cls.result = build_dist.build_plugin(Path(cls.temp.name))
        cls.market = Path(cls.result["marketplace"])
        cls.plugin = cls.market / "plugins" / build_dist.PLUGIN

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_manifest_and_marketplace_follow_the_documented_layout(self) -> None:
        manifest = json.loads((self.plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertRegex(manifest["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertFalse(manifest["name"].startswith(("claude-", "anthropic-")))
        self.assertEqual(build_dist.version(), manifest["version"])
        self.assertEqual(["plugin.json"], [p.name for p in (self.plugin / ".claude-plugin").iterdir()])
        market = json.loads((self.market / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        entry = market["plugins"][0]
        self.assertEqual(manifest["name"], entry["name"])
        self.assertEqual(self.plugin.resolve(), (self.market / entry["source"]).resolve())
        self.assertGreaterEqual(len((self.plugin / "README.md").read_text(encoding="utf-8").split()), 40)

    def test_every_wrapper_becomes_a_namespaced_command_whose_entry_point_exists(self) -> None:
        wrappers = sorted((ROOT / ".claude" / "commands").glob("ftd-*.md"))
        commands = sorted((self.plugin / "commands").glob("*.md"))
        self.assertEqual([w.name.removeprefix("ftd-") for w in wrappers], [c.name for c in commands])
        for wrapper, command in zip(wrappers, commands):
            text = command.read_text(encoding="utf-8")
            with self.subTest(command=command.name):
                self.assertEqual(wrapper.read_text(encoding="utf-8").split("---")[1], text.split("---")[1])
                paths = re.findall(r"`\$\{CLAUDE_PLUGIN_ROOT\}/([^`]+)`", text)
                self.assertTrue(paths)
                for path in paths:
                    self.assertTrue((self.plugin / path).is_file(), path)
                self.assertNotRegex(text, r"(?<!/)`entrypoints/")

    def test_the_skill_is_byte_identical_to_the_traditional_install(self) -> None:
        skill = self.plugin / "skills" / build_dist.NAME
        for name in build_dist.runtime_files():
            if name.startswith((".claude/", ".cursor/")):
                continue
            with self.subTest(file=name):
                self.assertEqual((ROOT / name).read_bytes(), (skill / name).read_bytes())

    def test_the_plugin_build_is_reproducible_and_refuses_a_used_folder(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(self.result["sha256"], build_dist.build_plugin(Path(other))["sha256"])
        with self.assertRaises(build_dist.DistError):
            build_dist.build_plugin(Path(self.temp.name))


if __name__ == "__main__":
    unittest.main()
