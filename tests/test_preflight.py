"""Section R.3: the mechanical preflight inventories a selection before reading, forecasts cache
reuse and duplicate content, and never reads, judges or records anything."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import preflight  # noqa: E402
import reading  # noqa: E402


class PreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name) / "ws"
        (self.ws / "docs" / "area").mkdir(parents=True)
        (self.ws / "docs" / "spec.md").write_text("# Spec\nThe user can log in.\n", encoding="utf-8")
        (self.ws / "docs" / "area" / "copy.md").write_text("# Spec\nThe user can log in.\n", encoding="utf-8")
        (self.ws / "docs" / "area" / "flow.png").write_bytes(b"\x89PNG\r\n")
        (self.ws / "docs" / "area" / "tool.bin").write_bytes(b"\x00\x01")

    def test_inventory_overlaps_duplicates_and_unsupported(self) -> None:
        result = preflight.preflight(self.ws, [{"path": "docs", "role": "FUNCTIONAL_AUTHORITY"},
                                               {"path": "docs/area", "role": "TECHNICAL_CONTEXT"}])
        self.assertEqual(4, result["totals"]["files"])
        self.assertEqual({"text", "image", "other"}, set(result["totals"]["by_format"]))
        overlap = {o["path"]: o["owned_by"] for o in result["overlaps"]}
        self.assertEqual("docs/area", overlap["docs/area/copy.md"])  # the deepest selector owns it, read once
        self.assertEqual([["docs/area/copy.md", "docs/spec.md"]], [sorted(d["paths"]) for d in result["duplicate_content"]])
        self.assertEqual(["docs/area/tool.bin"], result["unsupported"])
        self.assertEqual("ESTIMATE", result["estimate"]["basis"].split(":")[0])

    def test_a_matching_cached_catalog_is_forecast_and_a_changed_file_is_not(self) -> None:
        root = Path(self.tmp.name) / "artifacts"
        selection = [{"path": "docs/spec.md", "role": "FUNCTIONAL_AUTHORITY"}]
        digest = preflight.preflight(self.ws, selection)["files"][0]["content_digest"]
        cache = reading._cache_path(root, reading.source_key("docs/spec.md"))
        cache.parent.mkdir(parents=True)
        cache.write_text(json.dumps({"content_digest": digest, "role": "FUNCTIONAL_AUTHORITY", "status": "CATALOGED",
                                     "reading_policy": reading.READING_POLICY}), encoding="utf-8")
        self.assertEqual(["docs/spec.md"], preflight.preflight(self.ws, selection, root)["cache_candidates"])
        (self.ws / "docs" / "spec.md").write_text("# Spec\nChanged.\n", encoding="utf-8")
        self.assertEqual([], preflight.preflight(self.ws, selection, root)["cache_candidates"])

    def test_nothing_is_written(self) -> None:
        before = sorted(p.as_posix() for p in Path(self.tmp.name).rglob("*"))
        preflight.main(["--workspace", str(self.ws), "--source", "docs=FUNCTIONAL_AUTHORITY"])
        self.assertEqual(before, sorted(p.as_posix() for p in Path(self.tmp.name).rglob("*")))


if __name__ == "__main__":
    unittest.main()
