#!/usr/bin/env python3
"""Execution selection (front T): which approved Test Cases to execute now, as a view over the
handoff. It never filters, rewrites or re-derives the canonical suite: every case keeps its
identity, oracle and trace, and every case left out is listed with the reason it was left out.

Python applies explicit rules only, never a semantic judgment:
- `full`: every active case;
- `critical`: the cases whose agent-authored priority is CRITICAL;
- `impacted`: the cases a finalized ADR round changed (its own case history), when one is given;
- `smoke`: the membership the agent declares, one rationale per case.
A declaration (`{"execution_selection": <mode>, "cases": [{"id", "rationale"}]}`) is how the agent
names the members of `smoke`, the members of `impacted` without an ADR round, or adds a case to
`critical`/`impacted` beyond the rule; Python only checks that it is well formed.
The name differs from the publisher's `--selection` (delta|effective), which selects ADR
definitions to publish, not executions.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from common import read_json, stable_digest

MODES = ("full", "critical", "smoke", "impacted")
MIN_RATIONALE_WORDS = 5


class SelectionError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def load_declaration(path: Path | str | None) -> dict[str, Any] | None:
    return read_json(Path(path)) if path else None


def _declared(declaration: dict[str, Any] | None, mode: str, known: dict[str, dict[str, Any]]) -> dict[str, str]:
    if declaration is None:
        return {}
    if not isinstance(declaration, dict) or declaration.get("execution_selection") != mode:
        raise SelectionError("DECLARATION_MODE", f"the declaration must state \"execution_selection\": \"{mode}\"")
    entries = declaration.get("cases")
    if not isinstance(entries, list) or not entries:
        raise SelectionError("DECLARATION_EMPTY", "the declaration names no case")
    members: dict[str, str] = {}
    for entry in entries:
        cid = entry.get("id") if isinstance(entry, dict) else None
        rationale = str(entry.get("rationale") or "").strip() if isinstance(entry, dict) else ""
        if cid not in known:
            raise SelectionError("DECLARATION_UNKNOWN_CASE", f"{cid!r} is not a case of this suite")
        if cid in members:
            raise SelectionError("DECLARATION_DUPLICATE", f"{cid} is declared twice")
        if known[cid]["lineage"]["state"] != "ACTIVE":
            raise SelectionError("DECLARATION_RETIRED_CASE", f"{cid} is retired and is never executed")
        if len(rationale.split()) < MIN_RATIONALE_WORDS:
            raise SelectionError("DECLARATION_RATIONALE", f"{cid}: say in at least {MIN_RATIONALE_WORDS} words "
                                 "why it belongs to this selection")
        members[cid] = rationale
    return members


def select(package: dict[str, Any], document: dict[str, Any], mode: str,
           declaration: dict[str, Any] | None = None, adr_id: str | None = None) -> dict[str, Any]:
    """The handoff restricted to one execution selection, with the inventory of what it left out."""
    if mode not in MODES:
        raise SelectionError("SELECTION_UNKNOWN", f"{mode!r}; use one of {', '.join(MODES)}")
    known = {case["case_id"]: case for case in package["test_cases"]}
    declared = _declared(declaration, mode, known)
    if mode == "smoke" and not declared:
        raise SelectionError("DECLARATION_REQUIRED", "smoke membership is declared by the agent (--declaration)")
    if mode == "impacted" and not adr_id and not declared:
        raise SelectionError("DECLARATION_REQUIRED", "impacted needs a finalized ADR round (--adr) or a declaration")
    history = document.get("case_history", {})
    included, excluded = [], []
    for cid, case in known.items():
        if case["lineage"]["state"] != "ACTIVE":
            excluded.append({"case_id": cid, "reason": "RETIRED"})
            continue
        if mode == "full":
            reason = "FULL"
        elif cid in declared:
            reason = "DECLARED"
        elif mode == "critical" and case.get("priority") == "CRITICAL":
            reason = "PRIORITY_CRITICAL"
        elif mode == "impacted" and adr_id and any(e.get("adr_run_id") == adr_id for e in history.get(cid, [])):
            reason = "CHANGED_BY_ADR"
        else:
            excluded.append({"case_id": cid, "reason": {"critical": f"PRIORITY_{case.get('priority')}",
                                                        "impacted": "NOT_CHANGED_BY_ADR" if adr_id else "NOT_DECLARED",
                                                        "smoke": "NOT_DECLARED"}[mode]})
            continue
        included.append({"case_id": cid, "reason": reason,
                         **({"rationale": declared[cid]} if cid in declared else {})})
    if not included:
        raise SelectionError("SELECTION_EMPTY", f"no active case belongs to the {mode} selection")
    chosen = {item["case_id"] for item in included}
    selected = {k: v for k, v in package.items() if k not in {"test_cases", "package_digest", "producer"}}
    selected["execution_selection"] = {
        "mode": mode, "adr_run_id": adr_id, "full_package_digest": package["package_digest"],
        "included": included, "excluded": excluded,
        "counts": {"included": len(included), "excluded": len(excluded), "total": len(known)}}
    selected["test_cases"] = [case for case in package["test_cases"] if case["case_id"] in chosen]
    selected["package_digest"] = stable_digest(selected)
    return {"producer": package["producer"], **selected}
