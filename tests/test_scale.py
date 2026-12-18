"""Large portfolios (SCALE-C03/C04, directive context-scale-resume §5): a Spec-Kit-shaped project
restarts its numbering in every feature, so FR-001 is defined hundreds of times. Each definition
stays its own source-qualified requirement, a bare repeated identifier is refused as ambiguous,
the `- **FR-001**:` form is a definition, and a large selector is read in shards, not by one
reader holding the whole portfolio nor by one reader per file."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "benchmarks" / "scale"))

import agent_plan  # noqa: E402
import design  # noqa: E402
import pipeline  # noqa: E402
import sources  # noqa: E402
import speckit_corpus  # noqa: E402
from sources import ScopeError  # noqa: E402


class SpecKitIdentifierTests(unittest.TestCase):
    def test_emphasized_identifiers_are_definitions(self) -> None:
        text = ("- **FR-001**: System MUST let an Owner cancel an order.\n"
                "- **SC-002:** Users finish checkout in under a minute.\n"
                "**BR-3** - Refunds need a reason\n"
                "The flow is covered by FR-001 above.\n")
        found = {e["identifier"]: e["title"] for e in sources.extract_identifiers(text, "spec.md")}
        self.assertEqual({"FR-001", "SC-002", "BR-3"}, set(found))
        self.assertTrue(found["FR-001"].startswith("System MUST let an Owner"))

    def test_repeated_identifiers_are_qualified_by_source_and_unique_ones_stay_plain(self) -> None:
        texts = {"specs/001-checkout/spec.md": "- **FR-001**: System MUST take payment.\n",
                 "specs/002-refunds/spec.md": "- **FR-001**: System MUST refund within 7 days.\n"
                                              "- **FR-002**: System MUST log the refund reason.\n"}
        records = [{"path": p, "role": "FUNCTIONAL_AUTHORITY"} for p in texts]
        index = {e["identifier"]: e for e in sources.index_authority(records, texts)}
        self.assertEqual({"001-checkout/FR-001", "002-refunds/FR-001", "FR-002"}, set(index))
        self.assertEqual("FR-001", index["002-refunds/FR-001"]["local_identifier"])
        self.assertEqual("specs/002-refunds/spec.md", index["002-refunds/FR-001"]["source"])
        self.assertNotIn("local_identifier", index["FR-002"])

    def test_qualifiers_never_merge_two_sources(self) -> None:
        self.assertEqual({"a/spec.md": "a", "b/spec.md": "b"}, sources.source_qualifiers(["a/spec.md", "b/spec.md"]))
        same_tail = sources.source_qualifiers(["x/y/req.md", "z/y/req.md", "x/w/req.md"])
        self.assertEqual(3, len(set(same_tail.values())))

    def test_a_bare_repeated_identifier_is_ambiguous_and_names_the_qualified_forms(self) -> None:
        index = [{"identifier": f"{n:03d}-f/FR-001", "local_identifier": "FR-001"} for n in range(1, 8)]
        message = design.repeated_identifiers(index)["FR001"]
        self.assertIn("defined in 7 authority sources", message)
        self.assertIn("001-f/FR-001", message)
        self.assertIn(", ...", message)


class ReaderShardTests(unittest.TestCase):
    def order(self, lines: list[int]) -> dict:
        files = [{"path": f"specs/{n:03d}/spec.md", "line_count": count} for n, count in enumerate(lines)]
        return {"next_stage": "reading", "reader_assignments": [
            {"selector_id": "S1", "selector_path": "specs/*/spec.md", "files_pending": files},
            {"selector_id": "S2", "selector_path": "README.md", "files_pending": [{"path": "README.md", "line_count": 9}]}]}

    def test_a_large_selector_becomes_balanced_shards_of_the_same_selector(self) -> None:
        units = agent_plan._units(self.order([40] * 300), max_reader_lines=5000)
        shards = [u for u in units if u["selector_id"] == "S1"]
        self.assertEqual(["1/3", "2/3", "3/3"], [u["shard"] for u in shards])
        self.assertEqual(300, sum(len(u["items"]) for u in shards))
        self.assertEqual(300, len({p for u in shards for p in u["items"]}))  # no file in two shards
        self.assertLessEqual(max(u["lines"] for u in shards) - min(u["lines"] for u in shards), 40)
        small = [u for u in units if u["selector_id"] == "S2"]
        self.assertEqual(("S2", None), (small[0]["unit"], small[0].get("shard")))

    def test_a_selector_under_the_bound_stays_one_reader(self) -> None:
        units = agent_plan._units(self.order([10] * 20), max_reader_lines=5000)
        self.assertEqual(2, len(units))

    def test_a_single_oversized_file_stays_whole(self) -> None:
        units = agent_plan._units(self.order([9000, 10]), max_reader_lines=5000)
        self.assertEqual([[0], [1]], [[int(p.split("/")[1]) for p in u["items"]] for u in units if u["selector_id"] == "S1"])


class PortfolioStartTests(unittest.TestCase):
    """End to end through the runtime start: the synthetic portfolio's every identifier is indexed."""

    def test_every_feature_identifier_is_indexed_once_and_qualified(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "project"
            manifest = speckit_corpus.build(workspace, features=24, seed=3)
            selected = [{"path": "specs/*/spec.md", "role": "FUNCTIONAL_AUTHORITY"},
                        {"path": "specs/*/tasks.md", "role": "TECHNICAL_CONTEXT"},
                        {"path": "specs/*/checklists/requirements.md", "role": "TECHNICAL_CONTEXT"}]
            result = pipeline.start_run(workspace=workspace, sources_selected=selected,
                                        artifact_root=Path(temp) / "out", run_id="scale-1")
            state = json.loads((Path(result["run_dir"]) / "sources.json").read_text(encoding="utf-8"))
            got = {e["identifier"] for e in state["authority_index"]}
            expected = ({f"{f['slug']}/{i}" for f in manifest["features"] for i in f["identifiers"]}
                        | {r["id"] for r in manifest["shared_rules"]})
            self.assertEqual(expected, got)
            plan = json.loads((Path(result["run_dir"]) / "reading" / "task-plan.json").read_text(encoding="utf-8"))
            paths = {t["path"] for t in plan["tasks"]}
            self.assertEqual(24 * 3 + 1, len([p for p in paths if p.startswith("specs/")]))

    def test_identical_requirements_in_two_sources_no_longer_stop_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "project"
            for name in ("a", "b"):
                (workspace / name).mkdir(parents=True)
                (workspace / name / "spec.md").write_text("- **FR-001**: System MUST log in.\n", encoding="utf-8")
            try:
                result = pipeline.start_run(workspace=workspace, artifact_root=Path(temp) / "out", run_id="dup",
                                            sources_selected=[{"path": "*/spec.md", "role": "FUNCTIONAL_AUTHORITY"}])
            except ScopeError as error:  # pragma: no cover - the old behaviour
                self.fail(f"refused: {error}")
            self.assertEqual(2, result["authority_identifiers"])


if __name__ == "__main__":
    unittest.main()
