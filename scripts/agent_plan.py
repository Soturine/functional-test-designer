#!/usr/bin/env python3
"""Adaptive plan for the agents that GENERATE a run (O/P/Q; DGF-06, DGF-08). Not to be confused
with the execution plan of the Test Cases (PM-33), which tells an executor in which order to run
the tests: this file only decides how many host agents may work on one FTD stage at once, on
which units, and with which requested model.

It is host-neutral and agent-led. The runtime never spawns an agent, never picks or downgrades a
model and never contacts a provider. It reads the stage's work order and turns the declared
limits into a bounded, explained plan; the host runs it and reports what actually ran
(`submit --executed-by/--agents`).

Per stage:
- reading: one reader per declared selector (the existing reader assignments), in waves; a
  selector above MAX_READER_LINES snapshot lines becomes several shard units, never one reader per file;
- design and expansion: CENTRAL. One agent reconciles every authority and dimension, because
  splitting would let independent agents write conflicting official decisions. A large portfolio
  has design and expansion packets: each packet still to draft is one unit, preflighted by its worker
  (`submit --check --batch <P>`), and one central agent merges, reconciles and submits the stage whole;
- procedures: PARALLEL proposals, one unit per Scenario Family batch of the work order. Each
  worker preflights only its batch (`submit --check --batch`), and one central agent merges the
  batch files and submits the stage whole, through every gate.

Concurrency is the smallest of: the units available, the host's declared agent limit (unknown
means a conservative default), the user's cap, the workload (at most one agent per
`MIN_ITEMS_PER_AGENT` items, because on a hosted model every worker reloads the shared context:
splitting small work adds that cost and coordination time without a gain), the allowance mode (`limited` keeps one agent so
an interrupted session loses the least work), and, for a local model, the parallel slots its
memory estimate admits (weights counted once per shared instance, KV per slot). Every bound that
applied is listed with its reason. A local model that does not fit makes the plan BLOCKED: there
is no silent cloud fallback.

    python scripts/agent_plan.py --run <run> [--host-max-agents N] [--max-agents N]
        [--allowance normal|limited] [--min-items-per-agent N] [--max-reader-lines N] [--area-model FAMILY=MODEL] [--local-model-params-b 7 --local-bits 4]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import read_json, write_json  # noqa: E402
import execution_policy  # noqa: E402
import host_resources  # noqa: E402

SCHEMA = "ftd-agent-plan/1"
CENTRAL_STAGES = {"design": "one agent reconciles every authority obligation, conflict and shared state; "
                            "parallel writers could record conflicting official decisions",
                  "expansion": "one agent reviews every dimension against the frozen design and removes duplicates "
                               "across dimensions"}
UNKNOWN_HOST_LIMIT = 4      # host did not declare its limit: stay conservative
# Real-host trial (S.38): 20 Test Cases in 6 families, 4 procedure workers against 1 sequential agent:
# 1.3x the wall time and 2x the host-reported usage, because each worker reloaded the context. One
# observation, so this is a conservative default, not a fitted constant; override per run.
MIN_ITEMS_PER_AGENT = 25
# A reader holds every file of its unit in context. A selector above this many snapshot lines is
# cut into shards (same selector_id, a `shard` label; `reading-reconcile` joins them), so a
# 300-spec portfolio is not one reader's context. A conservative default, not a measured
# limit: override with --max-reader-lines for the host's real context.
MAX_READER_LINES = 6000
LIMITED_ALLOWANCE = 1       # limited usage allowance: sequential work loses least on interruption
ALLOWANCES = ("normal", "limited")


def local_slots(resources: dict[str, Any], params_b: float, bits: int, context: int) -> dict[str, Any]:
    """Parallel requests one shared local model instance could serve: the weights once, plus one
    KV cache per slot, inside the admitted memory. An ESTIMATE; the inference server decides."""
    single = host_resources.admission(resources, params_b, bits, context)
    if single["verdict"] in {"DOES_NOT_FIT", "UNKNOWN"}:
        return {"slots": 0, "verdict": single["verdict"], "basis": "ESTIMATE", "admission": single}
    weights = params_b * bits / 8 * host_resources.RUNTIME_OVERHEAD
    kv = single["estimated_need_gb"] - weights
    capacity = {"FITS_GPU": single["gpu_free_gb"],
                "PARTIAL_OFFLOAD": (single["gpu_free_gb"] or 0) + (single["ram_budget_gb"] or 0),
                "FITS_CPU_RAM": single["ram_budget_gb"]}[single["verdict"]]
    slots = max(1, math.floor((capacity - weights) / kv)) if kv > 0 else 1
    return {"slots": slots, "verdict": single["verdict"], "basis": "ESTIMATE",
            "weights_gb": round(weights, 1), "kv_per_slot_gb": round(kv, 2), "capacity_gb": capacity,
            "note": "one shared instance: weights counted once, KV per concurrent request"}


def concurrency(units: int, *, host_max_agents: int | None, max_agents: int | None, allowance: str,
                slots: int | None, items: int | None = None,
                min_items_per_agent: int = MIN_ITEMS_PER_AGENT) -> tuple[int, list[dict[str, Any]]]:
    bounds = [{"bound": "units", "value": units, "reason": "independent units of work in this stage"}]
    if items is not None:
        bounds.append({"bound": "workload", "value": max(1, items // min_items_per_agent),
                       "reason": f"{items} items, at most one agent per {min_items_per_agent}: each extra worker "
                                 "reloads the shared context, which small work does not repay"})
    if host_max_agents is None:
        bounds.append({"bound": "host_limit", "value": UNKNOWN_HOST_LIMIT,
                       "reason": "the host did not declare how many agents it can run; conservative default"})
    else:
        bounds.append({"bound": "host_limit", "value": host_max_agents, "reason": "declared host agent limit"})
    if max_agents is not None:
        bounds.append({"bound": "user_cap", "value": max_agents, "reason": "the user's cap"})
    if allowance == "limited":
        bounds.append({"bound": "allowance", "value": LIMITED_ALLOWANCE,
                       "reason": "limited usage allowance: sequential work keeps the most finished output if the "
                                 "session stops, and does not multiply context"})
    if slots is not None:
        bounds.append({"bound": "local_slots", "value": slots,
                       "reason": "parallel requests the local model's memory estimate admits"})
    value = min(b["value"] for b in bounds)
    for bound in bounds:
        bound["binding"] = bound["value"] == value
    return max(value, 0), bounds


def _shards(files: list[dict[str, Any]], max_lines: int) -> list[list[dict[str, Any]]]:
    """Consecutive groups of at most `max_lines` snapshot lines (a file larger than that stays whole),
    evened out so the last shard is not a remnant."""
    total = sum(int(f.get("line_count") or 1) for f in files)
    if total <= max_lines:
        return [files]
    count = math.ceil(total / max_lines)
    target = total / count
    groups: list[list[dict[str, Any]]] = [[]]
    lines = 0
    for item in files:
        if groups[-1] and lines >= target and len(groups) < count:
            groups.append([])
            lines = 0
        groups[-1].append(item)
        lines += int(item.get("line_count") or 1)
    return groups


def _units(order: dict[str, Any], max_reader_lines: int = MAX_READER_LINES) -> list[dict[str, Any]]:
    stage = order["next_stage"]
    if stage == "reading":
        units = []
        for a in order.get("reader_assignments", []):
            groups = _shards(a.get("files_pending") or [], max_reader_lines) if a.get("files_pending") else []
            for number, group in enumerate(groups, 1):
                shard = {"shard": f"{number}/{len(groups)}"} if len(groups) > 1 else {}
                units.append({"unit": a["selector_id"] + (f"#{number}" if shard else ""), "area": a["selector_path"],
                              "selector_id": a["selector_id"], **shard, "items": [f["path"] for f in group],
                              "lines": sum(int(f.get("line_count") or 1) for f in group)})
        return units
    if stage == "procedures":
        return [{"unit": batch["family"], "area": batch["family"], "items": list(batch["tests"])}
                for batch in order.get("batches", [])]
    if order.get(f"{stage}_packets"):  # obligations to design, or frozen Test Cases to challenge
        return [{"unit": p["packet"], "area": p["packet"], "items": list(p["sources"]),
                 "workload": p.get("obligations") or p.get("tests") or 1}
                for p in order[f"{stage}_packets"]["packets"] if p["fragment"] != "VALID"]
    return [{"unit": stage, "area": None, "items": []}]


def plan(run_dir: Path, *, host_max_agents: int | None = None, max_agents: int | None = None,
         allowance: str = "normal", min_items_per_agent: int = MIN_ITEMS_PER_AGENT,
         max_reader_lines: int = MAX_READER_LINES, area_models: dict[str, str] | None = None,
         local_model: dict[str, Any] | None = None, resources: dict[str, Any] | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    if allowance not in ALLOWANCES:
        raise ValueError(f"allowance must be one of {ALLOWANCES}")
    for name, value in (("host_max_agents", host_max_agents), ("max_agents", max_agents),
                        ("min_items_per_agent", min_items_per_agent), ("max_reader_lines", max_reader_lines)):
        if value is not None and int(value) < 1:
            raise ValueError(f"{name} must be a positive integer")
    order = read_json(run_dir / "work-order.json")
    stage = order.get("next_stage")
    if stage not in {"reading", *execution_policy.STAGES}:
        return {"schema": SCHEMA, "run_id": run_dir.name, "stage": stage, "mode": "NONE",
                "reason": "no model stage is pending"}
    stage_model = (order.get("model_policy") or {}).get("requested_model")
    area_models = dict(area_models or {})
    bad = sorted(area for area, model in area_models.items()
                 if not isinstance(model, str) or not execution_policy._MODEL.match(model))
    if bad:
        raise ValueError(f"area model for {', '.join(bad)}: a model name (letters, digits, . _ : / @ + -)")
    units = _units(order, max_reader_lines)
    slots_info = None
    if local_model:
        snapshot = resources if resources is not None else host_resources.observe(run_dir)
        slots_info = local_slots(snapshot, float(local_model["params_b"]), int(local_model.get("bits", 4)),
                                 int(local_model.get("context", 8192)))
        if slots_info["slots"] == 0:
            return {"schema": SCHEMA, "run_id": run_dir.name, "stage": stage, "mode": "BLOCKED",
                    "reason": f"the local model does not fit or cannot be assessed ({slots_info['verdict']}); "
                              "choose a smaller model or quantization, or run with the host's own model. "
                              "There is no automatic cloud fallback.",
                    "local_model": slots_info}
    packets = bool(order.get(f"{stage}_packets"))
    if stage in CENTRAL_STAGES and not (packets and units):
        mode, agents, bounds = "CENTRAL", 1, [{"bound": "stage", "value": 1, "reason": CENTRAL_STAGES[stage],
                                               "binding": True}]
    else:
        agents, bounds = concurrency(len(units), host_max_agents=host_max_agents, max_agents=max_agents,
                                     allowance=allowance, slots=slots_info["slots"] if slots_info else None,
                                     items=sum(u.get("workload") or len(u["items"]) for u in units),
                                     min_items_per_agent=min_items_per_agent)
        mode = "PARALLEL" if agents > 1 else "SEQUENTIAL"
    unused = sorted(set(area_models) - {u["area"] for u in units})
    assignments = [{**u, "wave": index // max(agents, 1) + 1,
                    "requested_model": area_models.get(u["area"] or "", stage_model) if stage != "reading"
                    else (order.get("reading") or {}).get("worker_model")} for index, u in enumerate(units)]
    result = {
        "schema": SCHEMA, "run_id": run_dir.name, "stage": stage, "mode": mode, "agents": agents,
        "bounds": bounds, "units": assignments, "waves": max((a["wave"] for a in assignments), default=0),
        "allowance": allowance,
        "reconciliation": ("each reader returns its catalog (a shard unit submits with its selector_id and `shard` "
                           "label); `reading-reconcile` accepts them centrally"
                           if stage == "reading" else
                           "workers preflight their batch with `submit --check --batch <family>`; one central agent "
                           "merges the batch files (`submit --file a --file b ...`) and submits the stage whole"
                           if stage == "procedures" else
                           "workers draft and preflight one packet each with `submit --check --batch <P>`; then one "
                           f"central agent runs `{stage}-merge`, resolves what spans packets and submits the stage whole"
                           if packets else "the central agent submits the stage"),
        "rules": ["these are generation agents, not the execution order of Test Cases",
                  "never exceed the stated agents; a host that cannot run agents runs the units one by one",
                  "report the model that actually ran with --executed-by and --agents; never claim a model that did "
                  "not run", "a worker never submits the official stage; only the central agent does"],
        **({"local_model": slots_info} if slots_info else {}),
        **({"unused_area_models": unused} if unused else {}),
    }
    write_json(run_dir / "agent-plan.json", result)
    return result


def _pairs(values: list[str]) -> dict[str, str]:
    out = {}
    for value in values:
        area, sep, model = value.rpartition("=")
        if not sep or not area or not model:
            raise ValueError(f"--area-model expects AREA=MODEL, got {value!r}")
        out[area] = model
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan the generation agents of the pending stage (spawns nothing)")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--host-max-agents", type=int, help="how many agents this host can run at once")
    parser.add_argument("--max-agents", type=int, help="the user's cap")
    parser.add_argument("--allowance", choices=ALLOWANCES, default="normal")
    parser.add_argument("--min-items-per-agent", type=int, default=MIN_ITEMS_PER_AGENT,
                        help="workload per extra agent (Test Cases or files); lower it when workers are cheap")
    parser.add_argument("--max-reader-lines", type=int, default=MAX_READER_LINES,
                        help="cut a reading selector into shards above this many snapshot lines")
    parser.add_argument("--area-model", action="append", default=[], metavar="AREA=MODEL",
                        help="requested model for one area (a Scenario Family, or a reading selector); repeatable")
    parser.add_argument("--local-model-params-b", type=float, help="plan for a local model of this size (billions)")
    parser.add_argument("--local-bits", type=int, default=4)
    parser.add_argument("--local-context", type=int, default=8192)
    args = parser.parse_args(argv)
    try:
        local = ({"params_b": args.local_model_params_b, "bits": args.local_bits, "context": args.local_context}
                 if args.local_model_params_b else None)
        result = plan(args.run, host_max_agents=args.host_max_agents, max_agents=args.max_agents,
                      allowance=args.allowance, min_items_per_agent=args.min_items_per_agent,
                      max_reader_lines=args.max_reader_lines, area_models=_pairs(args.area_model), local_model=local)
    except (OSError, ValueError, KeyError) as error:
        print(f"agent_plan: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["mode"] != "BLOCKED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
