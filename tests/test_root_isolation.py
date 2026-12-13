"""v2.8.0 H01 (DF-01, DF-02, DF-19): an artifact root writes only into itself.

A run persists the absolute artifact root it was created in (run.json) and the current-run
pointer records an absolute run_dir. A byte copy of the whole root keeps those strings, so every
writer must derive its destination from where the run *is*. Each scenario takes a full inventory
(paths and SHA-256) of the original root, drives the copy through render, ADR start / rejected
submission / finalize, handoff and the local Azure export, and proves the original did not change
by a single byte or file. Synthetic `saas-accounts` pack only."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import azure_export  # noqa: E402
import handoff  # noqa: E402
import pipeline  # noqa: E402
from adr_support import AdrRun, analysis, procedures, write_corpus  # noqa: E402
from common import StageError, file_digest  # noqa: E402


def inventory(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): file_digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def hard_link_tree(source: Path, destination: Path) -> None:
    """`cp -al`: directories are new, every file is another name for the original inode."""
    for path in sorted(source.rglob("*")):
        target = destination / path.relative_to(source)
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(path, target)


def link_directory(link: Path, target: Path) -> bool:
    """A directory symlink, or a junction on Windows without symlink privilege."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        try:
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
            return True
        except (OSError, AttributeError):
            return False
    return False


class RootIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = AdrRun()
        write_corpus(self.run.corpus)
        self.original = self.run.artifacts
        self._temp = tempfile.TemporaryDirectory()
        self.elsewhere = Path(self._temp.name)

    def tearDown(self) -> None:
        self.run.close()
        self._temp.cleanup()

    def drive(self, artifacts: Path) -> Path:
        """Every writer, resolved the way the CLI resolves it (pointer under the given root)."""
        run_dir = pipeline.resolve_run(None, artifacts)
        self.assertEqual(artifacts.resolve() / ".ftd" / "runs" / self.run.run_dir.name, run_dir)
        pipeline.render_run(run_dir, ["HTML", "JSON", "MARKDOWN"])
        rejected = adr.start_adr(run_dir, self.run.corpus)["adr_run_id"]
        with self.assertRaises(StageError):
            adr.submit_analysis(run_dir, rejected, {"sources": []})
        started = adr.start_adr(run_dir, self.run.corpus)["adr_run_id"]
        adr.submit_analysis(run_dir, started, analysis())
        adr.submit_procedures(run_dir, started, procedures())
        adr.finalize_adr(run_dir, started)
        self.assertEqual(started, adr.current_adr(run_dir))
        handoff.write_handoff(run_dir)
        azure_export.convert_run(run_dir)
        return run_dir

    def test_a_byte_copy_writes_only_into_itself(self) -> None:
        before = inventory(self.original)
        copy = self.elsewhere / "copy"
        shutil.copytree(self.original, copy)
        run_dir = self.drive(copy)
        self.assertEqual(before, inventory(self.original), "the original root changed")
        self.assertTrue((copy / "output" / "adr").is_dir())
        self.assertTrue((copy / ".ftd" / "current-adr.json").is_file())
        self.assertFalse((self.original / ".ftd" / "current-adr.json").exists())
        pipeline.verify_manifest(run_dir / "run-manifest.json")  # the copy proves its own outputs

    def test_a_hard_linked_copy_never_writes_through_a_shared_file(self) -> None:
        before = inventory(self.original)
        copy = self.elsewhere / "linked"
        try:
            hard_link_tree(self.original, copy)
        except OSError as exc:  # pragma: no cover - filesystem without hard links
            self.skipTest(f"hard links unavailable: {exc}")
        self.drive(copy)
        self.assertEqual(before, inventory(self.original), "a write went through a hard link")

    def test_a_moved_root_keeps_working_without_rewriting_history(self) -> None:
        run_json = (self.run.run_dir / "run.json").read_bytes()
        moved = self.elsewhere / "moved"
        shutil.move(str(self.original), str(moved))
        run_dir = self.drive(moved)
        self.assertEqual(run_json, (run_dir / "run.json").read_bytes(), "finalized metadata was rewritten")
        self.assertFalse(self.original.exists())

    def test_a_link_inside_the_root_that_leads_out_is_refused_before_any_write(self) -> None:
        copy = self.elsewhere / "outer"
        copy.mkdir()
        if not link_directory(copy / ".ftd", self.original / ".ftd"):
            self.skipTest("this platform cannot create a directory link")
        shutil.copytree(self.original / "output", copy / "output")
        before = inventory(self.original)
        with self.assertRaisesRegex(pipeline.IntegrityError, "outside its artifact root|link"):
            pipeline.resolve_run(None, copy)
        with self.assertRaisesRegex(pipeline.IntegrityError, "outside its artifact root|link"):
            pipeline.resolve_run(str(copy / ".ftd" / "runs" / self.run.run_dir.name))
        self.assertEqual(before, inventory(self.original))

    def test_an_output_folder_linked_out_of_the_root_is_refused(self) -> None:
        copy = self.elsewhere / "output-linked"
        shutil.copytree(self.original, copy, ignore=shutil.ignore_patterns("output"))
        if not link_directory(copy / "output", self.original / "output"):
            self.skipTest("this platform cannot create a directory link")
        before = inventory(self.original)
        with self.assertRaisesRegex(pipeline.IntegrityError, "link"):
            pipeline.resolve_run(None, copy)
        self.assertEqual(before, inventory(self.original))

    def test_a_stale_pointer_from_another_root_is_resolved_by_id_in_this_root(self) -> None:
        copy = self.elsewhere / "stale"
        shutil.copytree(self.original, copy)
        pointer = (copy / ".ftd" / "current-run.json").read_text(encoding="utf-8")
        self.assertIn(str(self.original.resolve()).replace("\\", "\\\\"), pointer)  # the old absolute path
        self.assertEqual(copy.resolve() / ".ftd" / "runs" / self.run.run_dir.name, pipeline.resolve_run(None, copy))

    def test_a_run_outside_the_standard_layout_is_refused(self) -> None:
        loose = self.elsewhere / "loose-run"
        shutil.copytree(self.run.run_dir, loose)
        with self.assertRaisesRegex(pipeline.IntegrityError, "not a run directory inside"):
            pipeline.resolve_run(str(loose))


if __name__ == "__main__":
    unittest.main()
