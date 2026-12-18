"""LOCAL-C02/C10/C12 with synthetic snapshots: admission keeps GPU memory and host RAM as separate
pools, keeps headroom, says UNKNOWN when nothing is observed, and the probe is read-only."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import host_resources as hr  # noqa: E402


def snapshot(available=None, vram=None):
    return {"memory": {"available_gb": available}, "gpu": {"devices": [] if vram is None else [{"free_gb": vram}]}}


class AdmissionTests(unittest.TestCase):
    def test_verdicts_by_pool(self) -> None:
        cases = [((32, None), 7, "FITS_CPU_RAM"), ((32, 8), 7, "FITS_GPU"), ((32, 4), 7, "PARTIAL_OFFLOAD"),
                 ((3, None), 7, "DOES_NOT_FIT"), ((None, None), 7, "UNKNOWN"), ((None, 4), 70, "DOES_NOT_FIT")]
        for (available, vram), params, verdict in cases:
            with self.subTest(available=available, vram=vram, params=params):
                result = hr.admission(snapshot(available, vram), params)
                self.assertEqual(verdict, result["verdict"])
                self.assertEqual("ESTIMATE", result["basis"])

    def test_headroom_is_kept_and_pools_are_not_one_capacity(self) -> None:
        result = hr.admission(snapshot(available=8, vram=None), 7)
        self.assertEqual(6.0, result["ram_budget_gb"])  # 8 - max(2, 25%)
        self.assertEqual(5.2, result["estimated_need_gb"])
        # 4 GB GPU + 6 GB RAM is a split model, never reported as fitting the GPU
        self.assertEqual("PARTIAL_OFFLOAD", hr.admission(snapshot(available=8, vram=4), 7)["verdict"])


class ProbeTests(unittest.TestCase):
    def test_the_gpu_query_is_one_fixed_read_only_command(self) -> None:
        seen = []

        def run(command, **options):
            seen.append((command, options["timeout"]))
            return subprocess.CompletedProcess(command, 0, stdout="NVIDIA Test GPU, 4096, 3990\n")
        if hr.shutil.which("nvidia-smi") is None:
            hr_which, hr.shutil.which = hr.shutil.which, lambda name: "/fake/nvidia-smi"
            self.addCleanup(setattr, hr.shutil, "which", hr_which)
        self.assertEqual([{"name": "NVIDIA Test GPU", "total_gb": 4.0, "free_gb": 3.9}], hr.gpus(run)["devices"])
        self.assertEqual([(hr.GPU_QUERY, 5)], seen)

    def test_unreadable_or_missing_tools_are_unknown(self) -> None:
        def broken(command, **options):
            raise subprocess.TimeoutExpired(command, 5)
        hr_which, hr.shutil.which = hr.shutil.which, lambda name: "/fake/nvidia-smi"
        self.addCleanup(setattr, hr.shutil, "which", hr_which)
        self.assertTrue(hr.gpus(broken)["source"].startswith("UNKNOWN"))
        hr.shutil.which = lambda name: None
        self.assertEqual([], hr.gpus()["devices"])

    def test_the_snapshot_reads_memory_and_disk(self) -> None:
        observed = hr.observe(ROOT)
        self.assertIn("free_gb", observed["disk"])
        self.assertIn(observed["memory"]["source"], {"GlobalMemoryStatusEx", "/proc/meminfo", "UNKNOWN"})


if __name__ == "__main__":
    unittest.main()
