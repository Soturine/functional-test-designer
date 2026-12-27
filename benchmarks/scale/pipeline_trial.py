#!/usr/bin/env python3
"""The whole synthetic portfolio through Design and Expansion, packet by packet, without a model.

The payloads are mechanical: one requirement, claim and test per obligation, worded from the source,
and an expansion that evaluates every dimension and finds nothing. They exist to load the runtime
as a real 300-spec run would: every packet preflighted, merged and accepted through every gate. It
measures context size and runtime seconds. It says nothing about the quality of a real design.

    python benchmarks/scale/pipeline_trial.py --out <dir> [--features 300] [--seed 7]
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "scripts"))

import expansion  # noqa: E402
import pipeline  # noqa: E402
import run as measure  # noqa: E402
import speckit_corpus  # noqa: E402
import stage_packet  # noqa: E402


def design_fragment(packet: dict[str, Any]) -> dict[str, Any]:
    name = packet["packet"]
    out: dict[str, Any] = {"domain_model": {"actors": ["Operator"], "entities": ["record"], "operations": ["change a record"]},
                           "requirements": [], "claims": [], "tests": []}
    for number, entry in enumerate(packet["scope"]["obligations"], 1):
        identifier, key = entry["identifier"], f"{name}-{number:03d}"
        statement = re.sub(r"^[-*\s]*\**[A-Z]{2}-\d+\**:?\s*", "", entry["excerpt"].splitlines()[0]).strip()
        statement = re.split(r"; | and ", statement)[0].rstrip(".") + "."  # one outcome, as the gates ask
        rng = random.Random(identifier)  # the gates refuse a template with values swapped: vary the wording
        words = ["".join(rng.choice("bcdfglmnprst") + rng.choice("aeiou") for _ in range(3)) for _ in range(12)]
        a, b, c, d = (" ".join(words[i:i + 3]) for i in (0, 3, 6, 9))
        feature = entry["source"].split("/")[1].replace("-", " ")
        out["requirements"].append({"key": f"{key}-R", "source_identifier": identifier, "source_statement": statement})
        out["claims"].append({"key": f"{key}-C", "requirement": f"{key}-R", "text": statement})
        out["tests"].append({
            "key": f"{key}-T", "claims": [f"{key}-C"], "title": f"{statement.rstrip('.')} {a}",
            "objective": f"Verify {b}: {statement}", "family": feature, "actor": "Operator",
            "state": f"{c} prepared", "trigger": f"the operator starts {d}",
            "expected": statement, "failure_domain": f"{a} {c}", "primary_type": "FUNCTIONAL",
            "priority": "MEDIUM", "priority_reason": f"Stated by {identifier}."})
    return out


def expansion_fragment(_: dict[str, Any]) -> dict[str, Any]:
    dimensions = [{"dimension": d, "summary": "Mechanical evaluation for a runtime measurement.", "candidates": []}
                  for d in expansion.DIMENSIONS]
    for dimension, key, catalog in (("OPERATOR_ERROR", "patterns_reviewed", expansion.OPERATOR_PATTERNS),
                                    ("CHAOS", "surfaces_reviewed", expansion.FAILURE_SURFACES)):
        next(d for d in dimensions if d["dimension"] == dimension)[key] = [
            {"items": list(catalog), "status": "NOT_APPLICABLE", "reason": "mechanical run without test design"}]
    return {"dimensions": dimensions}


def timed(rows: dict[str, Any], name: str, action):
    started = time.perf_counter()
    result = action()
    rows[name] = round(time.perf_counter() - started, 1)
    return result


def stage(run_dir: Path, name: str, fragment, states, merge) -> dict[str, Any]:
    seconds: dict[str, float] = {}
    packets = states()
    sizes = [stage_packet.build(run_dir, packet=p["packet"])["size_chars"] for p in packets]
    order = (run_dir / "work-order.json").stat().st_size

    def preflight() -> None:
        for packet in packets:
            pipeline.submit_stage(run_dir, name, fragment(packet), check=True, batch=[packet["packet"]])
    timed(seconds, "preflight_all_packets", preflight)
    out = run_dir.parent / f"{name}.json"
    merged = timed(seconds, "merge", lambda: merge(run_dir, out))
    payload = json.loads(out.read_text(encoding="utf-8"))
    timed(seconds, "submit_whole", lambda: pipeline.submit_stage(run_dir, name, payload))
    return {"packets": len(packets), "merged": len(merged["merged"]), "central_work_order_bytes": order,
            "largest_packet_chars": max(sizes), "seconds": seconds}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--features", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    speckit_corpus.build(out / "corpus", args.features, args.seed)
    result = pipeline.start_run(workspace=out / "corpus", sources_selected=measure.SELECTED, artifact_root=out / "ftd",
                                run_id="trial", reading={"strategy": "SEQUENTIAL"})
    run_dir = Path(result["run_dir"])
    run, state = pipeline._load(run_dir)
    report: dict[str, Any] = {
        "schema": "ftd-scale-pipeline/1", "features": args.features, "obligations": len(state["authority_index"]),
        "note": "mechanical payloads: runtime and context size only, not test design quality"}
    report["design"] = stage(run_dir, "design", design_fragment, lambda: pipeline.design_packet_states(run_dir),
                             pipeline.merge_design_packets)
    design = pipeline._result(run_dir, "design")
    whole = {"frozen_tests": [pipeline._expansion_test(t) for t in design["tests"]],
             "claims": [pipeline._expansion_claim(c) for c in design["claims"]]}
    report["tests_designed"] = len(design["tests"])
    report["expansion"] = stage(run_dir, "expansion", expansion_fragment,
                                lambda: pipeline.expansion_packet_states(run_dir, run, state, design),
                                pipeline.merge_expansion_packets)
    report["expansion"]["one_context_would_hold_bytes"] = len(json.dumps(whole, ensure_ascii=False).encode())
    order = json.loads((run_dir / "work-order.json").read_text(encoding="utf-8"))
    families = [b["family"] for b in order["batches"]]
    largest = max(order["batches"], key=lambda b: len(b["tests"]))["family"]
    report["procedures"] = {
        "central_work_order_bytes": (run_dir / "work-order.json").stat().st_size, "families": len(families),
        "largest_family_packet_chars": stage_packet.build(run_dir, packet=largest)["size_chars"],
        "one_context_would_hold_bytes": len(json.dumps(pipeline.procedure_tests(
            run_dir, state, pipeline._all_tests(run_dir)), ensure_ascii=False).encode())}
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
