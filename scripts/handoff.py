#!/usr/bin/env python3
"""FTD -> executor handoff (`ftd-execution-handoff/1`): a local, versioned, read-only package of the
approved Test Case definitions an executor (such as the Functional Test Executor) needs to run
them exactly as designed, without rereading the original sources.

It is an addition, not a replacement: Azure publication keeps `FTD_METADATA_V1` unchanged, and no
executor is required to use FTD or this file. Nothing here contacts any service.

Contract rules (see references/execution-handoff.md):
- identity is the stable `export_key` plus `definition_digest` (the same digest ADR lineage
  records), never the title;
- planning inclusion is not execution eligibility: every case is listed with its status, and
  `execution.eligibility` says whether it may be executed as a normative check now;
- an executor never changes an expected result; a discrepancy is reported against the digest;
- maintenance lineage (corrections, retraces, consolidations, supersessions) and retired aliases
  travel with the survivor so earlier results stay attributable.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import adr  # noqa: E402
import execution_selection  # noqa: E402
from common import artifact_root_of, provenance, read_json, stable_digest, variant_rows_by_case, write_json  # noqa: E402

HANDOFF_SCHEMA = "ftd-execution-handoff/1"
ELIGIBILITY = ("ELIGIBLE", "EXPLORATORY_ONLY", "REVIEW_REQUIRED", "BLOCKED")


def eligibility(status: str) -> str:
    """Execution eligibility from the FTD status. READY never means executed."""
    if str(status).startswith("BLOCKED"):
        return "BLOCKED"
    return {"READY": "ELIGIBLE", "EXPLORATORY": "EXPLORATORY_ONLY"}.get(status, "REVIEW_REQUIRED")


def definition_digest(case: dict[str, Any]) -> str:
    """The digest ADR lineage records as previous/effective_definition_digest."""
    return adr.case_digest(case)


def _oracle_steps(case: dict[str, Any]) -> list[int]:
    steps = sorted({n for m in case.get("claim_exercise_map", []) or [] for n in m.get("step_refs", [])})
    return steps or ([len(case.get("steps", []))] if case.get("steps") else [])


def declared_lineage(state: dict[str, Any], states: dict[str, dict[str, Any]],
                     history: list[dict[str, Any]]) -> dict[str, Any]:
    """The lineage in the vocabulary FTE's re-execution planner reads from FTD_METADATA_V1
    `maintenance` (export keys, never local ids or titles). Empty values are omitted."""
    key = lambda cid: states[cid]["export_key"] if cid in states else None  # noqa: E731
    record = {"change_kind": history[-1].get("action") if history else None,
              "supersedes": [key(state["supersedes"])] if state.get("supersedes") else [],
              "retired_aliases": [alias["export_key"] for alias in state.get("aliases", [])],
              "consolidated_into": key(state["consolidated_into"]) if state.get("consolidated_into") else None,
              "superseded_by": key(state["superseded_by"]) if state.get("superseded_by") else None}
    return {name: value for name, value in record.items() if value}


def handoff_case(case: dict[str, Any], state: dict[str, Any], questions: dict[str, dict[str, Any]],
                 history: list[dict[str, Any]], states: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    refs = list(case.get("question_refs", []))
    return {
        "export_key": state["export_key"], "case_id": case["id"], "definition_digest": definition_digest(case),
        "title": case["title"], "objective": case.get("objective"), "priority": case.get("priority"),
        "test_basis": case.get("test_basis"), "primary_type": case.get("primary_type"),
        "status": case["status"],
        "execution": {"eligibility": eligibility(case["status"]),
                      "blocking_questions": [q for q in refs if questions.get(q, {}).get("blocking")],
                      "readiness": case.get("automation_readiness"),
                      "readiness_blockers": list(case.get("readiness_blockers", [])),
                      "automation_suitability": case.get("automation_suitability"),
                      "automation_layer": case.get("automation_layer")},
        "preconditions": list(case.get("preconditions", [])), "test_data": list(case.get("test_data", [])),
        "steps": [{"step": n, "action": s.get("action"), "expected_result": s.get("expected_result")}
                  for n, s in enumerate(case.get("steps", []), 1)],
        "oracle_steps": _oracle_steps(case),
        # front T: a consolidated case is one execution judged as several checks, each on its own step
        **({"checks": [{k: c[k] for k in ("claim_id", "step_refs", "expected", "failure_domain")}
                       for c in case["consolidation"]["checks"]],
            "continue_after_failure": case["consolidation"]["continue_after_failure"]}
           if case.get("consolidation") else {}),
        "postconditions": list(case.get("postconditions", [])), "cleanup": list(case.get("cleanup", [])),
        "state_contract": case.get("state_contract"),
        **({"restoration": case["restoration"]} if case.get("restoration") else {}),
        "request_contract": case.get("request_contract"),
        "execution_variants": list(case.get("execution_variants", [])),
        # configuration applicability is not modelled by FTD yet: an executor must not fan a case
        # out to configurations FTD never stated
        "configuration_applicability": None,
        "questions": [{"id": q, "question": questions[q].get("question"), "blocking": bool(questions[q].get("blocking")),
                       "impact": questions[q].get("impact")} for q in refs if q in questions],
        "trace": {"requirement_refs": list(case.get("requirement_refs", [])),
                  "source_identifiers": list(case.get("source_identifiers", [])),
                  "source_refs": list(case.get("source_refs", []))},
        "lineage": {"origin": state.get("origin", "CANONICAL"), "state": state.get("state", "ACTIVE"),
                    "aliases": list(state.get("aliases", [])),
                    "superseded_by": state.get("superseded_by"), "consolidated_into": state.get("consolidated_into"),
                    "declared": declared_lineage(state, states or {}, history),
                    "maintenance": [{k: h.get(k) for k in ("adr_run_id", "action", "intent", "previous_definition_digest",
                                                           "effective_definition_digest")} for h in history]},
    }


def execution_order(plan: dict[str, Any] | None, states: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """PM-33: the canonical execution plan as an executor reads it. Phase order is a recommended
    sequence; a declared dependency is a mandatory predecessor with its evidence. After ADR rounds
    the plan is not re-declared: a case it does not place is listed as unplanned (no position is
    invented), and a predecessor that is no longer active is named apart, never silently dropped."""
    if not plan:
        return {}, {}
    active = {cid for cid, state in states.items() if state.get("state", "ACTIVE") == "ACTIVE"}
    placed = {cid for phase in plan["phases"] for cid in phase["cases"]}
    per_case: dict[str, Any] = {}
    for number, phase in enumerate(plan["phases"], 1):
        for cid in phase["cases"]:
            needs = [d for d in plan["dependencies"] if d["after"] == cid]
            per_case[cid] = {"phase": phase["name"], "phase_number": number, "parallel": phase["parallel"],
                             "mandatory_predecessors": [d["before"] for d in needs if d["before"] in active],
                             **({"retired_predecessors": [d["before"] for d in needs if d["before"] not in active]}
                                if any(d["before"] not in active for d in needs) else {})}
    summary = {**plan, "unplanned": sorted(active - placed), "retired_in_plan": sorted(placed - active)}
    return summary, per_case


def build_handoff(run_dir: Path, adr_id: str | None = None, selection: str | None = None,
                  declaration: dict[str, Any] | None = None) -> dict[str, Any]:
    """The handoff of a validated run: the canonical suite, or the effective suite of a finalized
    ADR round. Retired cases are listed (never executed) so their history stays attributable."""
    run_dir = Path(run_dir).resolve()
    canonical = adr.verify_canonical(run_dir)
    if adr_id:
        document = adr.load_effective(run_dir, adr_id)
    else:
        document = adr.canonical_effective(run_dir, canonical)
    matrices = canonical["index"].get("variant_matrices") or []  # T04: declared rows, never expanded
    questions = {q["id"]: q for q in document["questions"]}
    states = document["case_states"]
    cases = [handoff_case(c, states[c["id"]], questions, document["case_history"].get(c["id"], []), states)
             for c in document["cases"]]
    rows = variant_rows_by_case(matrices)
    plan, order = execution_order(canonical["index"].get("execution_plan"), states)
    for item in cases:
        if rows.get(item["case_id"]):
            item["variant_rows"] = rows[item["case_id"]]
        if order.get(item["case_id"]):
            item["execution_order"] = order[item["case_id"]]
        if item["lineage"]["state"] != "ACTIVE":
            item["execution"]["eligibility"] = "BLOCKED"
            item["execution"]["retired"] = True
    package = {
        "schema": HANDOFF_SCHEMA, "producer": provenance(),
        "source": {"run_id": run_dir.name, "canonical_digest": document["parent"]["canonical_digest"],
                   "adr_run_id": document.get("adr_run_id"), "effective_digest": document["effective_digest"]},
        "output_locale": document.get("output_locale"),
        "rules": ["identity is export_key + definition_digest, never the title",
                  "planning inclusion is not execution eligibility; READY never means executed",
                  "an executor never changes an expected result; report a discrepancy instead",
                  "a BLOCKED or retired case is not executed as a normative check",
                  "configuration_applicability null means FTD stated none; do not fan out"]
        + (["a variant matrix row is a declared, evidenced combination: run only the rows listed, each listed "
            "case keeps its own verdict, never fan out other combinations"] if matrices else [])
        + (["execution_plan phases are a recommended order; a mandatory predecessor is a declared, evidenced "
            "dependency; an unplanned case has no declared position and no assumed predecessor"] if plan else []),
        **({"variant_matrices": matrices} if matrices else {}),
        **({"execution_plan": plan} if plan else {}),
        "test_cases": cases,
    }
    package["package_digest"] = stable_digest({k: v for k, v in package.items() if k != "producer"})
    if selection:
        return execution_selection.select(package, document, selection, declaration, adr_id)
    return package


def write_handoff(run_dir: Path, adr_id: str | None = None, selection: str | None = None,
                  declaration: dict[str, Any] | None = None) -> Path:
    package = build_handoff(run_dir, adr_id, selection, declaration)
    folder = artifact_root_of(run_dir) / "output" / "handoff"
    name = "ftd-execution-handoff" + (f"-{adr_id}" if adr_id else "") + (f"-{selection}" if selection else "")
    path = folder / f"{name}.json"
    write_json(path, package)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the local FTD execution handoff (never contacts any service)")
    parser.add_argument("--run", required=True)
    parser.add_argument("--adr", help="a finalized ADR round of the run; default: the canonical suite")
    parser.add_argument("--execution-selection", choices=execution_selection.MODES,
                        help="write only the cases of this execution selection, listing what it leaves out")
    parser.add_argument("--declaration", help="the agent's membership declaration for --execution-selection")
    args = parser.parse_args(argv)
    if args.declaration and not args.execution_selection:
        parser.error("--declaration needs --execution-selection")
    try:
        path = write_handoff(Path(args.run), args.adr, args.execution_selection,
                             execution_selection.load_declaration(args.declaration))
    except (adr.AdrError, ValueError, OSError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps({"handoff": str(path), "live_calls": 0}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
