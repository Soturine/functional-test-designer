#!/usr/bin/env python3
"""Deterministic scale measurement of FTD's runtime on synthetic Spec-Kit-shaped portfolios.

For each size it builds the corpus (speckit_corpus.py), starts a run through the runtime (no
model, no host, no network) and records only what the runtime itself determines:

- wall seconds of the start (scope, snapshots, inventory, identifier index, work order);
- files in scope and distinct reads planned (identical content is read once);
- authority identifiers indexed against the corpus manifest (missing / unexpected), and how many
  are source-qualified;
- the reading agent plan: units, shards, agents, waves;
- the design packets, in path order and as the run groups them: how many references and
  dependencies cross from one packet to another;
- the size of the work order and of the design packet a central design agent would load.

It does not measure model tokens, cost or quality: those need a real host (benchmarks/host).

    python benchmarks/scale/run.py --out <dir> [--sizes 10,60,300] [--seed 7]
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "scripts"))

import agent_plan  # noqa: E402
import design_packets  # noqa: E402
import pipeline  # noqa: E402
import speckit_corpus  # noqa: E402

SELECTED = [
    {"path": "specs/*/spec.md", "role": "FUNCTIONAL_AUTHORITY"},
    {"path": ".specify/memory/constitution.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "specs/*/plan.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "specs/*/data-model.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "specs/*/contracts/api.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "specs/*/tasks.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "specs/*/checklists/requirements.md", "role": "TECHNICAL_CONTEXT"},
    {"path": "src/**/*.py", "role": "IMPLEMENTATION_EVIDENCE"},
]


def packet_cost(packets: list[dict[str, Any]], state: dict[str, Any], texts: dict[str, str]) -> dict[str, Any]:
    """How much of what a packet needs sits in another packet."""
    needs = design_packets.relations(state["authority_index"], texts)[1]
    home = {s: p["packet"] for p in packets for s in p["sources"]}
    pairs = [(a, b) for a, named in needs.items() for b in named if a in home and b in home]
    return {"packets": len(packets), "largest": max((p["obligations"] for p in packets), default=0),
            "cited_from_other_packets": sum(len(design_packets.scope(p["sources"], state["authority_index"], texts,
                                                                     state["records"])["references"]) for p in packets),
            "dependencies": len(pairs), "dependencies_cut": sum(home[a] != home[b] for a, b in pairs)}


def measure(out: Path, features: int, seed: int) -> dict[str, Any]:
    workspace = out / f"corpus-{features}"
    manifest = speckit_corpus.build(workspace, features, seed)
    started = time.perf_counter()
    result = pipeline.start_run(workspace=workspace, sources_selected=SELECTED,
                                artifact_root=out / f"ftd-{features}", run_id=f"scale-{features}")
    seconds = time.perf_counter() - started
    run_dir = Path(result["run_dir"])
    state = json.loads((run_dir / "sources.json").read_text(encoding="utf-8"))
    index = {e["identifier"]: e for e in state["authority_index"]}
    expected = ({f"{f['slug']}/{i}" for f in manifest["features"] for i in f["identifiers"]}
                | {r["id"] for r in manifest["shared_rules"]})
    tasks = json.loads((run_dir / "reading" / "task-plan.json").read_text(encoding="utf-8"))["tasks"]
    plan = agent_plan.plan(run_dir)
    work_order = run_dir / "work-order.json"
    texts = pipeline._authority_texts(run_dir, state["records"])
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    return {
        "features": features, "files": manifest["files"], "corpus_bytes": manifest["bytes"],
        "start_seconds": round(seconds, 1),
        "files_in_scope": len(tasks),
        "distinct_reads": len({t["content_digest"] for t in tasks}),
        "identifiers": {"expected": len(expected), "indexed": len(index),
                        "missing": len(expected - set(index)), "unexpected": len(set(index) - expected),
                        "source_qualified": sum(1 for e in index.values() if e.get("local_identifier"))},
        "reading_plan": {"units": len(plan["units"]), "shards": sum(1 for u in plan["units"] if u.get("shard")),
                         "agents": plan["agents"], "waves": plan["waves"],
                         "largest_unit_lines": max((u.get("lines", 0) for u in plan["units"]), default=0)},
        "design_packets": {"path_order": packet_cost(design_packets.plan(state["authority_index"]), state, texts),
                           "this_run": packet_cost(pipeline.run_packets(run_dir, run, state, texts), state, texts)},
        "work_order_bytes": work_order.stat().st_size,
        "authority_index_bytes": len(json.dumps(state["authority_index"])),
        "corpus_cases": {k: len(manifest[k]) for k in ("duplicates", "divergences", "revisions", "hostile")},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic FTD runtime scale measurement")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--sizes", default="10,60,300")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rows = [measure(args.out.resolve(), int(size), args.seed) for size in args.sizes.split(",")]
    report = {"schema": "ftd-scale-measure/1", "python": platform.python_version(), "platform": platform.system(),
              "note": "runtime only; no model tokens, cost or quality are measured here", "sizes": rows}
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
