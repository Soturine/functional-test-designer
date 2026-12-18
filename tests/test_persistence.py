"""PM-40 / H05: local state is replaced atomically and durably; only transient Windows contention is
retried, a bounded number of times, and a failure never loses the previous file."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import common  # noqa: E402


def _denied(winerror: int | None) -> PermissionError:
    error = PermissionError(13, "denied")
    error.winerror = winerror  # set on every platform so the rule is exercised everywhere
    return error


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "state.json"
        self.path.write_text("previous", encoding="utf-8")
        self.real_replace = os.replace
        self.delay = mock.patch.object(common, "REPLACE_DELAY", 0)
        self.delay.start()
        self.addCleanup(self.delay.stop)

    def leftovers(self) -> list[str]:
        return sorted(p.name for p in self.dir.iterdir() if p.name != "state.json")

    def test_a_transient_sharing_violation_is_retried_then_written(self) -> None:
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] < 3:
                raise _denied(32)
            return self.real_replace(src, dst)
        with mock.patch.object(common.os, "replace", side_effect=flaky):
            common.write_text_atomic(self.path, "new")
        self.assertEqual(("new", 3, []), (self.path.read_text(encoding="utf-8"), calls["n"], self.leftovers()))

    def test_retries_are_bounded_and_the_previous_file_survives(self) -> None:
        with mock.patch.object(common.os, "replace", side_effect=_denied(32)) as replace:
            with self.assertRaises(PermissionError):
                common.write_text_atomic(self.path, "new")
        self.assertEqual(common.REPLACE_ATTEMPTS, replace.call_count)
        self.assertEqual(("previous", []), (self.path.read_text(encoding="utf-8"), self.leftovers()))

    def test_a_permanent_failure_is_not_retried(self) -> None:
        for error in (_denied(None), OSError(28, "No space left on device")):
            with mock.patch.object(common.os, "replace", side_effect=error) as replace:
                with self.assertRaises(OSError):
                    common.write_text_atomic(self.path, "new")
            self.assertEqual(1, replace.call_count, error)
            self.assertEqual(("previous", []), (self.path.read_text(encoding="utf-8"), self.leftovers()))

    def test_a_failed_content_write_leaves_no_temporary_file(self) -> None:
        with mock.patch.object(common.os, "fsync", side_effect=OSError(5, "I/O error")):
            with self.assertRaises(OSError):
                common.write_text_atomic(self.path, "new")
        self.assertEqual(("previous", []), (self.path.read_text(encoding="utf-8"), self.leftovers()))

    def test_concurrent_writers_never_share_a_temporary_file(self) -> None:
        names = {common._temporary_for(self.path).name for _ in range(50)}
        self.assertEqual(50, len(names))

    def test_copy_atomic_follows_the_same_rule(self) -> None:
        source = self.dir / "source.bin"
        source.write_bytes(b"copy")
        with mock.patch.object(common.os, "replace", side_effect=_denied(None)):
            with self.assertRaises(PermissionError):
                common.copy_atomic(source, self.path)
        self.assertEqual(("previous", ["source.bin"]), (self.path.read_text(encoding="utf-8"), self.leftovers()))


if __name__ == "__main__":
    unittest.main()
