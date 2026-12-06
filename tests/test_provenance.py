"""FTD-I01: release, schema versions and skill commit are reported distinctly; the generator stamp
follows the VERSION file; runs stamped by the legacy hard-coded "2.3.0" generator stay verifiable."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import adr  # noqa: E402
import common  # noqa: E402
import pipeline  # noqa: E402
from common import read_json  # noqa: E402
from support import PackRun  # noqa: E402


class ProvenanceTests(unittest.TestCase):
    def test_the_generator_follows_the_version_file(self) -> None:
        release = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(release, common.VERSION)
        self.assertEqual(f"functional-test-designer/{release}", common.GENERATOR)
        self.assertNotEqual("functional-test-designer/2.3.0", common.GENERATOR)  # v2.6.0 still stamped 2.3.0

    def test_release_schema_and_commit_are_distinct(self) -> None:
        record = common.provenance()
        self.assertEqual({"release", "generator", "public_schema_version", "internal_schema_version", "skill_commit"},
                         set(record))
        self.assertEqual("2.2", record["public_schema_version"])
        commit = record["skill_commit"]
        self.assertTrue(commit is None or len(commit.split("+")[0]) == 40)

    def test_a_new_run_records_its_provenance(self) -> None:
        run = PackRun("saas-accounts")
        try:
            run.finalize()
            stamped = read_json(run.run_dir / "run.json")
            self.assertEqual(common.GENERATOR, stamped["generator"])
            self.assertEqual(common.VERSION, stamped["provenance"]["release"])
            self.assertEqual(common.GENERATOR, read_json(run.run_dir / "canonical-suite.json")["generator"])
        finally:
            run.close()

    def test_a_run_stamped_by_the_legacy_generator_still_verifies(self) -> None:
        original = pipeline.GENERATOR
        pipeline.GENERATOR = common.LEGACY_GENERATORS[0]
        run = PackRun("saas-accounts")
        try:
            run.finalize()
        finally:
            pipeline.GENERATOR = original
        try:
            self.assertEqual("functional-test-designer/2.3.0", read_json(run.run_dir / "canonical-suite.json")["generator"])
            pipeline.verify_manifest(run.run_dir / "run-manifest.json")
            adr.verify_canonical(run.run_dir)  # the current runtime accepts the legacy-stamped run
        finally:
            run.close()


if __name__ == "__main__":
    unittest.main()
