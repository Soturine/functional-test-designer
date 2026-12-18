#!/usr/bin/env python3
"""PM-20: read-only comparison of two ADR maintenance lineages of one run (local and remote), from
their common ancestor (base).

Two rounds started on the same base (`start --base-adr`) can each improve the suite. This module
reports, per Test Case, what each side changed against the base, and proposes a reconciliation only
where it is mechanical: one side changed it, or both made the same change. Two different changes to
one case, the same id created twice, contradictory decisions, and a Question that only one side
resolved are listed for a person, and the Question stays open. Nothing is merged, written or
sealed: a reconciliation is a new ADR round that a person approves.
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
import pipeline  # noqa: E402


def common_ancestor(local: list[str], remote: list[str]) -> str | None:
    """The last round both lineages share, or None for the canonical suite."""
    shared = None
    for left, right in zip(local, remote):
        if left != right:
            break
        shared = left
    return shared


def _cases(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in document["cases"]}


def _changed_fields(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[str]:
    before, after = before or {}, after or {}
    return sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))


def _version(document: dict[str, Any], case_id: str) -> tuple[str | None, str | None]:
    case = _cases(document).get(case_id)
    state = (document["case_states"].get(case_id) or {}).get("state")
    return (adr.case_digest(case) if case else None), state


def compare(run_dir: Path, local_id: str, remote_id: str) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    if local_id == remote_id:
        raise adr.AdrError("compare two different ADR rounds")
    local, remote = adr.load_effective(run_dir, local_id), adr.load_effective(run_dir, remote_id)
    base_id = common_ancestor(local["lineage"], remote["lineage"])
    base = adr.load_effective(run_dir, base_id) if base_id else adr.canonical_effective(run_dir)
    cases, conflicts = [], []
    proposal: dict[str, str] = {}
    ids = sorted(set(_cases(base)) | set(_cases(local)) | set(_cases(remote)))
    for cid in ids:
        b, l_, r = _version(base, cid), _version(local, cid), _version(remote, cid)
        if l_ == r == b:
            continue
        entry = {"case": cid, "base": b[1], "local": l_[1], "remote": r[1],
                 "local_fields": _changed_fields(_cases(base).get(cid), _cases(local).get(cid)) if l_ != b else [],
                 "remote_fields": _changed_fields(_cases(base).get(cid), _cases(remote).get(cid)) if r != b else []}
        if l_ == r:
            entry["kind"], proposal[cid] = "SAME_CHANGE", "EITHER"
        elif r == b:
            entry["kind"], proposal[cid] = "LOCAL_ONLY", "LOCAL"
        elif l_ == b:
            entry["kind"], proposal[cid] = "REMOTE_ONLY", "REMOTE"
        else:
            entry["kind"] = "ID_COLLISION" if b == (None, None) else "DIVERGED"
            conflicts.append(cid)
        cases.append(entry)
    decisions = _decisions(base, local, remote)
    questions = _questions(base, local, remote)
    return {
        "run_id": run_dir.name, "local": local_id, "remote": remote_id, "base": base_id or "canonical",
        "digests": {"base": base["effective_digest"], "local": local["effective_digest"],
                    "remote": remote["effective_digest"]},
        "cases": cases, "decisions": decisions, "questions": questions,
        "proposal": {"take": proposal, "needs_person": conflicts
                     + [f"decision {d['official_id']}" for d in decisions if d["kind"] == "CONTRADICTORY"]
                     + [f"question {q['question']}" for q in questions]},
        "merged": False, "writes": 0,
    }


def _new_decisions(base: dict[str, Any], document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    known = {d["id"] for d in base["decisions"]}
    return {str(d.get("official_id") or d["id"]): d for d in document["decisions"] if d["id"] not in known}


def _decisions(base: dict[str, Any], local: dict[str, Any], remote: dict[str, Any]) -> list[dict[str, Any]]:
    """The same decision recorded on both sides: a duplicate when it says the same thing, a
    contradiction when it does not."""
    left, right = _new_decisions(base, local), _new_decisions(base, remote)
    found = []
    for official in sorted(set(left) & set(right)):
        same = (left[official]["statement"], left[official]["relationship"]) == \
               (right[official]["statement"], right[official]["relationship"])
        found.append({"official_id": official, "kind": "DUPLICATE" if same else "CONTRADICTORY",
                      "local": left[official]["statement"], "remote": right[official]["statement"]})
    return found


def _last(document: dict[str, Any], question: str) -> str | None:
    items = document["question_dispositions"].get(question) or []
    return items[-1]["disposition"] if items else None


def _questions(base: dict[str, Any], local: dict[str, Any], remote: dict[str, Any]) -> list[dict[str, Any]]:
    """A Question resolved on one side only stays open in the proposal: one branch's answer is not
    the other branch's approval."""
    ids = {q["id"] for q in base["questions"]}
    found = []
    for qid in sorted(ids):
        left, right, before = _last(local, qid), _last(remote, qid), _last(base, qid)
        resolved = {side for side, value in (("local", left), ("remote", right)) if value == "RESOLVED_BY_ADR"}
        if len(resolved) == 1 and before != "RESOLVED_BY_ADR":
            found.append({"question": qid, "resolved_by": resolved.pop(), "local": left, "remote": right,
                          "proposal": "KEEP_OPEN"})
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only comparison of two ADR lineages (PM-20); never merges")
    parser.add_argument("--run", help="canonical run (default: the current validated run of --output-dir)")
    parser.add_argument("--output-dir", help="artifact root holding .ftd/current-run.json (default ./ftd-output)")
    parser.add_argument("--local", required=True, help="one finalized ADR round")
    parser.add_argument("--remote", required=True, help="the other finalized ADR round")
    args = parser.parse_args(argv)
    try:
        run_dir = pipeline.resolve_run(args.run, args.output_dir)
        report = compare(run_dir, args.local, args.remote)
    except (adr.AdrError, pipeline.IntegrityError, OSError, ValueError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
