"""Sections Q/P: the next model stage's input as one bounded, deterministic packet (work order,
that stage's contract only, the run's own source snapshots). Never truncated to fit."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import stage_packet  # noqa: E402
from support import PackRun  # noqa: E402


class StagePacketTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack_run = PackRun("saas-accounts")
        self.addCleanup(self.pack_run.close)
        self.pack_run.start()

    def test_each_stage_gets_only_its_contract_and_every_snapshot(self) -> None:
        for stage in stage_packet.MODEL_STAGES:
            packet = stage_packet.build(self.pack_run.run_dir)
            self.assertEqual(stage, packet["stage"])
            self.assertIn(f"## {stage}", packet["contract"])
            for other in set(stage_packet.MODEL_STAGES) - {stage}:
                self.assertNotIn(f"\n## {other}\n", packet["contract"])
            catalog = json.loads((self.pack_run.run_dir / "evidence" / "source-catalog.json").read_text(encoding="utf-8"))
            self.assertEqual([s["path"] for s in catalog["sources"]], [s["path"] for s in packet["sources"]])
            prompt = stage_packet.as_prompt(packet)
            self.assertTrue(all(s["text"] in prompt for s in packet["sources"] if s["text"]))
            self.assertEqual(packet["packet_digest"], stage_packet.build(self.pack_run.run_dir)["packet_digest"])
            self.pack_run.submit(stage)

    def test_an_oversized_packet_is_refused_with_its_parts_never_truncated(self) -> None:
        with self.assertRaises(stage_packet.PacketError) as caught:
            stage_packet.build(self.pack_run.run_dir, max_chars=1000)
        self.assertEqual("PACKET_TOO_LARGE", caught.exception.code)
        self.assertIn("contract", caught.exception.detail["sizes"])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(1, stage_packet.main(["--run", str(self.pack_run.run_dir), "--max-chars", "1000"]))
        self.assertIn("PACKET_TOO_LARGE", out.getvalue())

    def test_only_model_stages_have_a_packet(self) -> None:
        self.pack_run.finalize(("JSON",))
        with self.assertRaises(stage_packet.PacketError) as caught:
            stage_packet.build(self.pack_run.run_dir)
        self.assertEqual("NOT_A_MODEL_STAGE", caught.exception.code)


if __name__ == "__main__":
    unittest.main()
