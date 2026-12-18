"""DGF-07 / DGF-10: a model requested per stage reaches the work order, and the model the host
reports actually ran is recorded next to it. Default runs record nothing (byte-identical)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import execution_policy as policy  # noqa: E402
import instructions  # noqa: E402
import pipeline  # noqa: E402
from support import PackRun  # noqa: E402


class PolicyContractTests(unittest.TestCase):
    def test_pairs_parse_and_bad_ones_are_refused(self) -> None:
        self.assertEqual({"design": "opus", "procedures": "qwen2.5:14b"},
                         policy.parse_pairs(["design=opus", "procedures=qwen2.5:14b"]))
        for bad in (["design"], ["reading=haiku"], ["design=two words"], ["design="]):
            with self.subTest(bad), self.assertRaises(ValueError):
                policy.parse_pairs(bad)

    def test_inherit_records_nothing(self) -> None:
        self.assertEqual({}, policy.effective({"design": "inherit"}))
        self.assertIsNone(policy.guidance({}, "design"))

    def test_an_execution_report_names_a_real_model(self) -> None:
        self.assertEqual({"model": "haiku", "agents": 3}, policy.check_execution({"model": "haiku", "agents": 3}))
        self.assertEqual({"model": "opus", "usage": {"input_tokens": 1200, "output_tokens": 0, "source": "HOST_REPORTED"}},
                         policy.check_execution({"model": "opus", "input_tokens": 1200, "output_tokens": 0}))
        for bad in ({"model": "inherit"}, {"model": ""}, {"model": "opus", "agents": 0}, {"model": "opus", "agents": True},
                    {"model": "opus", "input_tokens": -1}, {"model": "opus", "output_tokens": "many"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                policy.check_execution(bad)

    def test_the_instructions_file_and_an_explicit_request_layer_per_stage(self) -> None:
        effective = instructions.effective_request(
            {"stage_models": {"design": "opus", "expansion": "sonnet"}}, {"stage_models": {"design": "haiku"}},
            default_output_dir=Path("out"))
        self.assertEqual({"design": "haiku", "expansion": "sonnet"}, effective["stage_models"])
        self.assertEqual(("EXPLICIT", "INSTRUCTIONS"), (effective["provenance"]["stage_models.design"],
                                                         effective["provenance"]["stage_models.expansion"]))
        self.assertNotIn("stage_models", instructions.effective_request({}, {}, default_output_dir=Path("out")))
        errors = instructions.validate_request({"stage_models": {"chaos": "opus"}}, None)
        self.assertTrue(any(e.startswith("stage_models: unknown stage 'chaos'") for e in errors), errors)
        with self.assertRaises(ValueError):
            instructions.effective_request({}, {"stage_models": {"design": "two words"}}, default_output_dir=Path("out"))


class RunAttributionTests(unittest.TestCase):
    def test_requested_and_executed_models_are_recorded_and_the_default_records_nothing(self) -> None:
        run = PackRun("saas-accounts", mutate=lambda pack: pack.update(stage_models={"design": "opus", "expansion": "inherit"}))
        self.addCleanup(run.close)
        run.start()
        self.assertEqual({"design": "opus"}, json.loads((run.run_dir / "run.json").read_text(encoding="utf-8"))["stage_models"])
        order = json.loads((run.run_dir / "work-order.json").read_text(encoding="utf-8"))
        self.assertEqual("opus", order["model_policy"]["requested_model"])
        pipeline.submit_stage(run.run_dir, "design", run.pack["stages"]["design"], execution={"model": "sonnet", "agents": 2})
        order = json.loads((run.run_dir / "work-order.json").read_text(encoding="utf-8"))
        self.assertNotIn("model_policy", order)  # expansion inherits the main model
        run.submit("expansion")
        run.submit("procedures")
        pipeline.finalize_run(run.run_dir, ["JSON"])
        metrics = json.loads((run.run_dir / "run-metrics.json").read_text(encoding="utf-8"))
        self.assertEqual({"design": "opus"}, metrics["stage_models_requested"])
        self.assertEqual({"design": {"model": "sonnet", "agents": 2, "requested": "opus"}}, metrics["stage_execution"])

        plain = PackRun("saas-accounts")
        self.addCleanup(plain.close)
        plain.finalize(("JSON",))
        self.assertNotIn("stage_models", json.loads((plain.run_dir / "run.json").read_text(encoding="utf-8")))
        metrics = json.loads((plain.run_dir / "run-metrics.json").read_text(encoding="utf-8"))
        self.assertFalse({"stage_models_requested", "stage_execution"} & set(metrics))

    def test_a_bad_execution_report_is_refused_before_anything_is_recorded(self) -> None:
        run = PackRun("saas-accounts")
        self.addCleanup(run.close)
        run.start()
        with self.assertRaises(ValueError):
            pipeline.submit_stage(run.run_dir, "design", run.pack["stages"]["design"], execution={"model": "inherit"})
        self.assertFalse((run.run_dir / "stages" / "design.result.json").exists())


if __name__ == "__main__":
    unittest.main()
