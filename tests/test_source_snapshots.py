"""FTD-I02: optional private source snapshots let an old run be re-verified and its original sources
recovered after the working files change. Opt-in, local, never overwrites a source, never copies
secret-like files. Synthetic packs only."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import source_snapshots as snapshots  # noqa: E402
from common import file_digest, read_json, write_json  # noqa: E402
from support import PackRun  # noqa: E402


class SourceSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.run.start()
        self.records = read_json(self.run.run_dir / "sources.json")["records"]
        self.first = self.records[0]["path"]

    def tearDown(self) -> None:
        self.run.close()

    def test_nothing_is_copied_unless_asked(self) -> None:
        self.assertFalse((self.run.run_dir / snapshots.FOLDER).exists())
        report = snapshots.verify(self.run.run_dir)
        self.assertEqual({"NO_SNAPSHOT"}, {s["recovery"] for s in report["sources"]})
        self.assertEqual(0, report["changed"])

    def test_a_changed_source_is_detected_and_recovered_byte_exact(self) -> None:
        original = (self.run.workspace / self.first).read_bytes()
        result = snapshots.capture(self.run.run_dir, retention_days=30)
        self.assertEqual(len(self.records), result["captured"])
        index = snapshots.load_index(self.run.run_dir)
        self.assertTrue(index["private"])
        self.assertFalse(index["uploaded"])
        (self.run.workspace / self.first).write_text("edited after the run", encoding="utf-8")
        report = snapshots.verify(self.run.run_dir)
        changed = next(s for s in report["sources"] if s["path"] == self.first)
        self.assertEqual(("CHANGED", "RECOVERABLE"), (changed["current"], changed["recovery"]))
        self.assertEqual([], report["unrecoverable_changes"])
        with tempfile.TemporaryDirectory() as out:
            restored = snapshots.restore(self.run.run_dir, self.first, Path(out) / "original.txt")
            self.assertEqual(original, restored.read_bytes())

    def test_restore_never_overwrites(self) -> None:
        snapshots.capture(self.run.run_dir)
        with self.assertRaises(ValueError):
            snapshots.restore(self.run.run_dir, self.first, self.run.workspace / self.first)
        with self.assertRaises(ValueError):
            snapshots.restore(self.run.run_dir, "not-a-source.md", self.run.root / "x.md")

    def test_content_that_already_changed_is_refused(self) -> None:
        (self.run.workspace / self.first).write_text("drifted before capture", encoding="utf-8")
        result = snapshots.capture(self.run.run_dir)
        refused = {e["path"]: e["status"] for e in result["refused"]}
        self.assertEqual("CHANGED_BEFORE_CAPTURE", refused[self.first])
        self.assertFalse((self.run.run_dir / snapshots.FOLDER / "objects" / self.records[0]["content_digest"]).exists())

    def test_secret_like_files_are_never_copied(self) -> None:
        secret = self.run.workspace / "config" / ".env"
        secret.parent.mkdir(parents=True)
        secret.write_text("TOKEN=synthetic", encoding="utf-8")
        sources = read_json(self.run.run_dir / "sources.json")
        sources["records"].append({"path": "config/.env", "content_digest": file_digest(secret)})
        write_json(self.run.run_dir / "sources.json", sources)
        result = snapshots.capture(self.run.run_dir)
        self.assertIn({"path": "config/.env", "digest": file_digest(secret), "status": "EXCLUDED_SECRET_PATTERN"},
                      result["refused"])
        self.assertFalse((self.run.run_dir / snapshots.FOLDER / "objects" / file_digest(secret)).exists())
        for name in ("keys/server.pem", "id_rsa", "credentials.json", "a/secrets.yaml", "x.pfx"):
            self.assertTrue(snapshots.SECRET_NAMES.search(name), name)
        for name in ("docs/requirements.md", "env-setup.md", "keyboard.png"):
            self.assertFalse(snapshots.SECRET_NAMES.search(name), name)

    def test_a_tampered_snapshot_is_not_trusted(self) -> None:
        snapshots.capture(self.run.run_dir)
        stored = self.run.run_dir / snapshots.FOLDER / "objects" / self.records[0]["content_digest"]
        stored.write_bytes(b"tampered")
        report = snapshots.verify(self.run.run_dir)
        self.assertEqual("SNAPSHOT_CORRUPT", next(s for s in report["sources"] if s["path"] == self.first)["recovery"])
        with tempfile.TemporaryDirectory() as out, self.assertRaises(ValueError):
            snapshots.restore(self.run.run_dir, self.first, Path(out) / "o.txt")

    def test_prune_respects_retention(self) -> None:
        self.assertEqual(0, snapshots.prune(self.run.run_dir)["pruned"])
        snapshots.capture(self.run.run_dir, retention_days=7)
        self.assertEqual(0, snapshots.prune(self.run.run_dir)["pruned"])
        later = datetime.now(timezone.utc) + timedelta(days=8)
        self.assertEqual(len(self.records), snapshots.prune(self.run.run_dir, now=later)["pruned"])
        self.assertEqual({"EXPIRED"}, {s["recovery"] for s in snapshots.verify(self.run.run_dir)["sources"]})


if __name__ == "__main__":
    unittest.main()
