#!/usr/bin/env python3
"""Read-only resource diagnostic and model admission estimate for local inference (section P,
LOCAL-C02/C10/C12).

Non-invasive: it reads memory and disk through the operating system's own interfaces and runs one
fixed, read-only query (`nvidia-smi --query-gpu=...`) with a timeout when that tool exists. No
privileges, installs, downloads, services or secrets; anything it cannot observe is UNKNOWN, never
assumed. It does not start or choose a model: it tells whether a model the user names (parameter
count and quantization) would plausibly fit, and how, with the formula exposed.

Accounting rules: discrete GPU memory and host RAM are separate pools and are never summed as one
capacity; a partial GPU offload is reported as such. Integrated or unified graphics memory comes
from host RAM and is not counted again. Swap is not capacity.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

GPU_QUERY = ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"]
HEADROOM_FRACTION = 0.25      # of available RAM kept for the OS, the host agent and FTD itself
HEADROOM_MIN_GB = 2.0
RUNTIME_OVERHEAD = 1.2        # weights x 1.2 for runtime buffers (ESTIMATE)
KV_GB_PER_4K_CONTEXT_PER_7B = 0.5  # ESTIMATE, scales with parameters and context


def memory() -> dict[str, Any]:
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("available", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                        ("page_available", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                        ("virtual_available", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]
        status = Status()
        status.length = ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return {"total_gb": round(status.total / 2**30, 1), "available_gb": round(status.available / 2**30, 1),
                    "source": "GlobalMemoryStatusEx"}
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        values = {}
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            key, _, rest = line.partition(":")
            values[key] = int(rest.split()[0]) if rest.split() else 0
        if "MemTotal" in values and "MemAvailable" in values:
            return {"total_gb": round(values["MemTotal"] / 2**20, 1),
                    "available_gb": round(values["MemAvailable"] / 2**20, 1), "source": "/proc/meminfo"}
    return {"total_gb": None, "available_gb": None, "source": "UNKNOWN"}


def gpus(run: Any = subprocess.run) -> dict[str, Any]:
    if shutil.which(GPU_QUERY[0]) is None:
        return {"devices": [], "source": "UNKNOWN (nvidia-smi not found; other vendors are not probed)"}
    try:
        result = run(GPU_QUERY, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"devices": [], "source": f"UNKNOWN (nvidia-smi failed: {type(exc).__name__})"}
    devices = []
    for line in (result.stdout or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            devices.append({"name": parts[0], "total_gb": round(int(parts[1]) / 1024, 1),
                            "free_gb": round(int(parts[2]) / 1024, 1)})
    return {"devices": devices, "source": "nvidia-smi" if devices else "UNKNOWN (unreadable nvidia-smi output)"}


def observe(path: Path | str = ".") -> dict[str, Any]:
    disk = shutil.disk_usage(Path(path).resolve().anchor or ".")
    return {"cpu_logical": os.cpu_count(), "memory": memory(), "gpu": gpus(),
            "disk": {"path": str(Path(path).resolve()), "free_gb": round(disk.free / 2**30, 1)},
            "observed": "read-only snapshot; values change with other workloads"}


def admission(resources: dict[str, Any], params_b: float, bits: int = 4, context: int = 8192) -> dict[str, Any]:
    """Where a model of `params_b` billion parameters at `bits` per weight would plausibly run."""
    weights = params_b * bits / 8 * RUNTIME_OVERHEAD
    kv = KV_GB_PER_4K_CONTEXT_PER_7B * (params_b / 7) * (context / 4096)
    need = round(weights + kv, 1)
    available = resources["memory"].get("available_gb")
    ram_budget = None if available is None else round(max(0.0, available - max(HEADROOM_MIN_GB, available * HEADROOM_FRACTION)), 1)
    vram = max((d["free_gb"] for d in resources["gpu"]["devices"]), default=None)
    if vram is not None and need <= vram:
        verdict = "FITS_GPU"
    elif vram is not None and ram_budget is not None and need <= vram + ram_budget:
        verdict = "PARTIAL_OFFLOAD"   # layers split between GPU and CPU: two pools, slower than FITS_GPU
    elif ram_budget is not None and need <= ram_budget:
        verdict = "FITS_CPU_RAM"
    elif ram_budget is None and vram is None:
        verdict = "UNKNOWN"
    else:
        verdict = "DOES_NOT_FIT"
    return {"model": {"params_b": params_b, "bits": bits, "context": context}, "estimated_need_gb": need,
            "gpu_free_gb": vram, "ram_budget_gb": ram_budget, "verdict": verdict, "basis": "ESTIMATE",
            "formula": f"params x bits/8 x {RUNTIME_OVERHEAD} + {KV_GB_PER_4K_CONTEXT_PER_7B} GB x (params/7B) x "
                       f"(context/4096); RAM budget = available - max({HEADROOM_MIN_GB} GB, {HEADROOM_FRACTION:.0%})",
            "note": "an estimate to choose what to try, not a measurement; the runtime's own report decides"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only resource diagnostic and local model admission estimate")
    parser.add_argument("--path", default=".", help="where models or artifacts would live (disk check)")
    parser.add_argument("--model-params", type=float, action="append", default=[], metavar="BILLIONS",
                        help="estimate admission for a model of this size (repeatable), e.g. 7 or 14")
    parser.add_argument("--bits", type=int, default=4, help="quantization bits per weight (default 4)")
    parser.add_argument("--context", type=int, default=8192)
    args = parser.parse_args(argv)
    resources = observe(args.path)
    print(json.dumps({"resources": resources,
                      "admission": [admission(resources, p, args.bits, args.context) for p in args.model_params]},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
