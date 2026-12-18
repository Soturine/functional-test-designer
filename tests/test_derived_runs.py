"""T09: a profile change redoes only what it affects. A run derived from a VALIDATED run of the same
selection resubmits that run's payloads for the stages before the first affected one (through the
same gates), keeps the ids those stages produce, and records its lineage. The source run is never
modified, and anything other than a profile change is refused."""
from __future__ import annotations

import json
import unittest

from unittest import mock

from support import PackRun
from common import StageError, file_digest
import pipeline
import profiles


class FirstAffectedStageTests(unittest.TestCase):
    def test_each_axis_reaches_its_own_stage(self) -> None:
        self.assertEqual(("procedures", ["modality"]), profiles.first_affected_stage(None, {"modality": "MANUAL"}))
        self.assertEqual(("expansion", ["design_scope"]),
                         profiles.first_affected_stage(None, {"design_scope": "RISK_FOCUSED"}))
        self.assertEqual(("design", ["granularity"]), profiles.first_affected_stage(None, {"granularity": "BALANCED"}))
        self.assertEqual("expansion", profiles.first_affected_stage(
            None, {"design_scope": "RISK_FOCUSED", "modality": "MANUAL"})[0])
        self.assertEqual((None, []), profiles.first_affected_stage({"preset": "legacy"}, None))

    def test_the_hybrid_rule_reaches_design(self) -> None:
        balanced = {"granularity": "BALANCED", "modality": "MANUAL"}
        self.assertEqual("design", profiles.first_affected_stage(balanced, {**balanced, "modality": "MIXED"})[0])
        self.assertEqual("procedures", profiles.first_affected_stage(
            {"modality": "MANUAL"}, {"modality": "MIXED"})[0])


class DerivedRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = PackRun("logistics-storage")
        self.addCleanup(self.base.close)
        self.base.finalize(("JSON",))
        self.source = self.base.run_dir
        self.digests = {p.name: file_digest(p) for p in (self.source / "stages").iterdir()}

    def derive(self, profile: dict, run_id: str = "derived", **extra) -> dict:
        options = {"locale": self.base.pack.get("locale"), "request_text": self.base.pack.get("request", ""),
                   "reading": {"strategy": "SEQUENTIAL"}, **extra}
        return pipeline.start_run(
            workspace=self.base.workspace, artifact_root=self.base.artifacts, run_id=run_id,
            sources_selected=[{"path": p, "role": i["role"]} for p, i in self.base.pack["sources"].items()],
            profile=profile, derive_from=self.source.name, **options)

    def test_a_modality_change_reuses_design_and_expansion_with_the_same_ids(self) -> None:
        result = self.derive({"modality": "MANUAL"})
        self.assertEqual((["design", "expansion"], "procedures"), (result["carried_stages"], result["next_stage"]))
        derived = self.source.parent / "derived"
        lineage = json.loads((derived / "run.json").read_text(encoding="utf-8"))["derived_from"]
        self.assertEqual((self.source.name, ["modality"], "procedures", ["design", "expansion"]),
                         (lineage["run_id"], lineage["changed_axes"], lineage["first_affected_stage"],
                          lineage["reused_stages"]))
        self.assertEqual(file_digest(self.source / "canonical-suite.json"), lineage["canonical_digest"])
        for stage in ("design", "expansion"):
            old = json.loads((self.source / "stages" / f"{stage}.result.json").read_text(encoding="utf-8"))
            new = json.loads((derived / "stages" / f"{stage}.result.json").read_text(encoding="utf-8"))
            self.assertEqual([t.get("id") for t in old.get("tests", [])], [t.get("id") for t in new.get("tests", [])])
        self.assertFalse((derived / "stages" / "procedures.result.json").exists())
        # the source run is evidence: untouched
        self.assertEqual(self.digests, {p.name: file_digest(p) for p in (self.source / "stages").iterdir()})

    def test_a_reused_stage_the_new_profile_refuses_stops_the_carry(self) -> None:
        real = pipeline.submit_stage

        def refuse_expansion(run_dir, stage, payload, *args, **kwargs):
            if stage == "expansion":
                raise StageError("expansion", ["a disposition the new profile refuses"])
            return real(run_dir, stage, payload, *args, **kwargs)
        with mock.patch.object(pipeline, "submit_stage", side_effect=refuse_expansion):
            result = self.derive({"modality": "MANUAL"})
        self.assertEqual((["design"], "expansion"), (result["carried_stages"], result["next_stage"]))
        self.assertEqual({"stage": "expansion", "errors": ["a disposition the new profile refuses"]},
                         result["carry_stopped"])

    def test_a_granularity_change_reuses_nothing(self) -> None:
        result = self.derive({"granularity": "BALANCED"})
        self.assertEqual(([], "design"), (result["carried_stages"], result["next_stage"]))

    def test_only_a_profile_change_on_a_validated_run_can_be_derived(self) -> None:
        with self.assertRaisesRegex(pipeline.IntegrityError, "already has this profile"):
            self.derive(None)
        with self.assertRaisesRegex(pipeline.IntegrityError, "changes only the profile"):
            self.derive({"modality": "MANUAL"}, locale="en")
        pending = PackRun("logistics-storage")
        self.addCleanup(pending.close)
        pending.artifacts, pending.workspace = self.base.artifacts, self.base.workspace
        pending.pack = dict(self.base.pack, name="pending")
        pending.start()
        with self.assertRaisesRegex(pipeline.IntegrityError, "needs a VALIDATED run"):
            pipeline.start_run(
                workspace=self.base.workspace, artifact_root=self.base.artifacts, run_id="from-pending",
                sources_selected=[{"path": p, "role": i["role"]} for p, i in self.base.pack["sources"].items()],
                locale=self.base.pack.get("locale"), reading={"strategy": "SEQUENTIAL"},
                profile={"modality": "MANUAL"}, derive_from="pending")


if __name__ == "__main__":
    unittest.main()
