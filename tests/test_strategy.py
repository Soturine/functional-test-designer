"""Strategy projection (sections Q.3/R.3, SCALE-C02 mechanics): what a reconciled run knows about its
selection becomes guidance for the next area without a new model analysis, and is never a reading."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import strategy  # noqa: E402
import pipeline  # noqa: E402
from common import StageError, file_digest  # noqa: E402
from support import PackRun  # noqa: E402
from test_ingestion import read_everything, reader_result, start, task_plan  # noqa: E402


class StrategyProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.addCleanup(self.run.close)
        start(self.run)

    def test_a_run_without_reconciled_reading_has_nothing_to_project(self) -> None:
        with self.assertRaises(strategy.ProjectionError):
            strategy.build(self.run.run_dir)

    def test_the_projection_accounts_for_every_file_and_authority_identifier(self) -> None:
        read_everything(self.run)
        projection = strategy.build(self.run.run_dir)
        files = {f["path"]: f for s in projection["selectors"] for f in s["files"]}
        self.assertEqual({t["path"]: t["content_digest"] for t in task_plan(self.run)["tasks"]},
                         {p: f["content_digest"] for p, f in files.items()})
        self.assertTrue(all(f["reading_status"] == "COMPLETE" for f in files.values()))
        authority = json.loads((self.run.run_dir / "sources.json").read_text("utf-8"))["authority_index"]
        self.assertTrue(authority)
        self.assertEqual(sorted(i["identifier"] for i in authority),
                         sorted(i["identifier"] for i in projection["authority_identifiers"]))
        self.assertEqual(self.run.pack["name"], projection["derived_from"]["run_id"])
        self.assertIn("not functional authority", projection["notice"])
        self.assertEqual(projection, strategy.build(self.run.run_dir))  # deterministic

    def test_writing_it_never_touches_the_run(self) -> None:
        read_everything(self.run)
        before = {p: file_digest(p) for p in self.run.run_dir.rglob("*") if p.is_file()}
        with mock.patch("sys.stdout"):
            self.assertEqual(0, strategy.main(["--run", str(self.run.run_dir)]))
        self.assertEqual(before, {p: file_digest(p) for p in self.run.run_dir.rglob("*") if p.is_file()})
        written = self.run.artifacts / ".ftd" / "strategy" / f"{self.run.pack['name']}.md"
        text = written.read_text("utf-8")
        self.assertIn("Instructions skeleton for the next run", text)
        for path in self.run.pack["sources"]:
            self.assertIn(f"`{path}`", text)

    def test_the_next_area_started_from_it_needs_no_reader_work(self) -> None:
        read_everything(self.run)
        projection = strategy.build(self.run.run_dir)
        roles = {s["path"]: s["role"] for s in projection["selectors"]}
        second = start(self.run, run_id="next-area", roles=roles)
        self.assertEqual(len(roles), second["reading_states"]["REUSED"])
        self.assertEqual("design", second["next_stage"])

    def test_a_stale_projection_never_stands_in_for_a_reading(self) -> None:
        read_everything(self.run)
        strategy.build(self.run.run_dir)
        changed = next(iter(self.run.pack["sources"]))
        (self.run.workspace / changed).write_text("changed after the projection was written\n", encoding="utf-8")
        start(self.run, run_id="next-area")
        states = {t["path"]: t["state"] for t in task_plan(self.run)["tasks"]}
        self.assertEqual("PLANNED", states[changed])


class PortfolioProjectionTests(unittest.TestCase):
    def test_partial_reading_and_overlapping_areas_preserve_the_source_boundaries(self) -> None:
        sources = {}
        authority = {}
        for area in range(1, 7):
            root = f"specs/area-{area}"
            ids = [f"FR-{number:03}" for number in range(area * 20 - 19, area * 20 + 1)]
            authority.update({identifier: f"{root}/spec.md" for identifier in ids})
            sources[f"{root}/spec.md"] = {
                "role": "FUNCTIONAL_AUTHORITY",
                "text": "# Requirements\n\n" + "\n".join(
                    f"## {identifier} - Validate field {identifier}\nThe stored value is visible after confirmation.\n"
                    for identifier in ids),
            }
            sources[f"{root}/tasks.md"] = {
                "role": "IMPLEMENTATION_EVIDENCE",
                "text": "# Implementation tasks\n\n" + "\n".join(
                    f"- [x] T{index:03} Implement the form for {identifier}"
                    for index, identifier in enumerate(ids, 1)) + "\n",
            }
            sources[f"{root}/acceptance.md"] = {
                "role": "TEST_ASSET",
                "text": "# Acceptance checklist\n\n" + "\n".join(
                    f"- AC{index:03} Compare the confirmation field for {identifier}"
                    for index, identifier in enumerate(ids, 1)) + "\n",
            }
        run = PackRun("saas-accounts", lambda pack: pack.update(sources=sources))
        self.addCleanup(run.close)
        start(run, run_id="portfolio")
        tasks = task_plan(run)["tasks"]
        self.assertEqual(set(sources), {task["path"] for task in tasks})
        results = []
        for task in tasks:
            directory, name = task["path"].rsplit("/", 1)
            if name == "spec.md":
                results.append(reader_result(task))
                continue
            identifiers = [{"identifier": identifier} for identifier, path in authority.items()
                           if path == f"{directory}/spec.md"]
            results.append(reader_result(task, catalog={"identifiers": identifiers,
                                                        "references": [{"target": f"{directory}/spec.md"}]}))
        pipeline.submit_reading(run.run_dir, results[:9])
        with self.assertRaises(StageError):
            pipeline.reconcile_reading(run.run_dir)
        with self.assertRaises(strategy.ProjectionError):
            strategy.build(run.run_dir)
        pipeline.submit_reading(run.run_dir, results[9:])
        pipeline.reconcile_reading(run.run_dir)

        projection = strategy.build(run.run_dir)
        self.assertEqual(authority, {item["identifier"]: item["defined_in"]
                                     for item in projection["authority_identifiers"]})
        for item in projection["authority_identifiers"]:
            area, _, _ = item["defined_in"].rpartition("/")
            self.assertEqual([f"{area}/acceptance.md", f"{area}/tasks.md"], item["referenced_by"])

        overlap = {path: record for path, record in sources.items()
                   if path.startswith(("specs/area-2/", "specs/area-3/", "specs/area-4/"))}
        changed = "specs/area-3/spec.md"
        with (run.workspace / changed).open("a", encoding="utf-8") as stream:
            stream.write("\nConfirmation also records the review outcome.\n")
        run.pack["sources"] = overlap
        second = start(run, run_id="overlap")
        states = {task["path"]: task["state"] for task in task_plan(run)["tasks"]}
        self.assertEqual("reading", second["next_stage"])
        self.assertEqual({path: "PLANNED" if path == changed else "REUSED" for path in overlap}, states)


if __name__ == "__main__":
    unittest.main()
