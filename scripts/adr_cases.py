#!/usr/bin/env python3
"""FTD ADR resulting Test Cases: complete executable procedures for every UPDATE / CREATE.

Procedures go through `procedures.validate_procedures` — the very gate canonical Test Cases
pass — with the ADR designs as the designed tests. ADR adds one stricter check, never a weaker
one: a URL, route, selector or quoted message in a procedure must appear in the selected evidence
(the ADR material, the parent's evidence snapshot or the case's previous definition); otherwise
the procedure declares MISSING_EXECUTION_SURFACE / UNKNOWN_SETUP_PATH and the case is not READY.
Each resulting case is assembled in the canonical shape and checked against the public Test Case
schema; an updated case also gets a field-level before/after record of its persisted definition.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from common import StageError, normalize, stable_digest
from design import unknown_keys
import procedures as procedure_stage

ROUTE = re.compile(r"https?://[^\s\"'<>)]+|(?<![\w/.])/[A-Za-z0-9_\-{}.:]+(?:/[A-Za-z0-9_\-{}.:]*)*")
SELECTOR = re.compile(r"\b(?:data-testid|data-test|aria-label|testid)\s*=\s*[\"']?[\w\-:. ]+|(?<![\w&])#[A-Za-z][\w\-]*")
QUOTED = re.compile(r"\"([^\"]{2,})\"|“([^”]{2,})”")
DEFINES = {"UPDATE", "CREATE", "CORRECT"}
PATCHABLE = ("preconditions", "test_data", "steps", "postconditions", "cleanup", "notes", "unknowns", "evidence_refs",
             "single_step_reason", "automation", "execution_variants", "request_contract", "oracle_step",
             "restoration", "oracle_alignment", "claim_steps")
TRACE_FIELDS = ("requirement_refs", "source_identifiers", "tags", "question_refs", "finding_refs", "source_refs")
DEFINITION_FIELDS = ("title", "objective", "status", "priority", "type", "requirement_refs", "preconditions",
                     "test_data", "steps", "postconditions", "cleanup", "state_contract", "restoration", "automation_suitability",
                     "automation_readiness", "readiness_blockers", "automation_layer", "automation_tool_hint",
                     "execution_variants", "request_contract", "question_refs", "finding_refs", "failure_domain",
                     "test_basis", "primary_type", "tags", "notes", "source_identifiers", "claim_exercise_map",
                     "composes", "e2e_stage_map")


def _squash(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def invented_literals(texts: list[str], corpus: str) -> list[str]:
    """Technical literals a procedure states that no selected evidence contains."""
    found = []
    for text in texts:
        literals = [m.group(0) for m in ROUTE.finditer(text)] + [m.group(0) for m in SELECTOR.finditer(text)]
        literals += [m.group(1) or m.group(2) for m in QUOTED.finditer(text)]
        found += [lit for lit in literals if _squash(lit.rstrip(".,;:")) not in corpus]
    return list(dict.fromkeys(found))


# PM-21: arrays a patch may replace only without losing an item silently. Each item has an identity;
# replacing an array must keep every earlier identity unless `remove` names it on purpose.
GUARDED = ("preconditions", "test_data", "postconditions", "cleanup", "notes", "unknowns", "evidence_refs",
           "execution_variants")
OPERATIONS = ("patch", "append", "remove")


def item_identity(field: str, item: Any) -> str:
    """What makes an item of a guarded array the same item, whatever else changed in it."""
    if not isinstance(item, dict):
        return _squash(item)
    if field == "test_data":
        return _squash(item.get("name"))
    if field == "unknowns":
        return _squash(f"{item.get('kind')}: {item.get('detail')}")
    if field == "execution_variants":
        return _squash(f"{item.get('kind')}: {item.get('description')}")
    if field == "evidence_refs":
        return _squash(f"{item.get('source')}:{item.get('line_start')}-{item.get('line_end', item.get('line_start'))}")
    return _squash(json.dumps(item, sort_keys=True, ensure_ascii=False))


def _removal_identity(field: str, value: Any) -> str:
    """`remove` names an item by the item itself or by its identity text."""
    return item_identity(field, value) if isinstance(value, dict) else _squash(value)


def _apply_operations(ref: str, prior: dict[str, Any], item: dict[str, Any],
                      errors: list[str]) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The typed patch: replace (`patch`), add (`append`) and drop on purpose (`remove`), then refuse
    any earlier item of a guarded array that disappeared without a removal intent."""
    patch = item.get("patch", {})
    append, remove = item.get("append", {}), item.get("remove", {})
    if not all(isinstance(v, dict) for v in (patch, append, remove)):
        errors.append(f"procedure for {ref} patch, append and remove must be objects")
        return None, {}
    unknown = sorted(set(patch) - set(PATCHABLE)) + sorted(set(append) - set(GUARDED)) + sorted(set(remove) - set(GUARDED))
    if unknown or set(item) - {"test", *OPERATIONS}:
        errors.append(f"procedure for {ref} patch may change only {list(PATCHABLE)}, and append/remove only "
                      f"{list(GUARDED)} (got {unknown or sorted(set(item) - {'test', *OPERATIONS})})")
        return None, {}
    result = {**copy.deepcopy(prior), **copy.deepcopy(patch), "test": ref}
    report: dict[str, Any] = {"replaced": sorted(patch), "added": {}, "removed": {}, "changed": {}}
    for field in GUARDED:
        if field not in patch and field not in append and field not in remove:
            continue
        before = {item_identity(field, value): value for value in prior.get(field) or []}
        values = [v for v in result.get(field) or []]
        if not isinstance(remove.get(field, []), list) or not isinstance(append.get(field, []), list):
            errors.append(f"procedure for {ref} append.{field} and remove.{field} must be lists")
            continue
        dropping = {_removal_identity(field, v) for v in remove.get(field, [])}
        present = {item_identity(field, v) for v in values} | set(before)
        absent = sorted(dropping - present)
        if absent:
            errors.append(f"procedure for {ref} remove.{field} names {absent}, which the case does not have")
        values = [v for v in values if item_identity(field, v) not in dropping]
        kept = {item_identity(field, v) for v in values}
        for value in append.get(field, []):
            identity = item_identity(field, value)
            if identity in kept:
                errors.append(f"procedure for {ref} append.{field} repeats {identity!r}, which the case already has")
                continue
            kept.add(identity)
            values.append(copy.deepcopy(value))
        lost = [key for key in before if key not in kept and key not in dropping]
        if lost:
            errors.append(f"procedure for {ref} patch would drop {lost} from {field} without saying so; list them in "
                          f"remove.{field} to drop them on purpose, or use append.{field} to add without replacing")
        after = {item_identity(field, v): v for v in values}
        result[field] = values
        if field not in prior and not values:
            result.pop(field)
        added = [k for k in after if k not in before]
        removed = [k for k in before if k not in after]
        changed = [k for k in after if k in before and after[k] != before[k]]
        for name, keys in (("added", added), ("removed", removed), ("changed", changed)):
            if keys:
                report[name][field] = keys
    return result, report


def _merge_patches(payload: dict[str, Any], writes: list[dict[str, Any]], context: dict[str, Any],
                   errors: list[str], reports: dict[str, Any] | None = None) -> dict[str, Any]:
    """A procedure item may carry typed operations (`patch`, `append`, `remove`) instead of every
    field: they are applied over the case's last validated procedure, and the complete result goes
    through the same gate. A complete procedure keeps the full-replacement behaviour."""
    previous = context.get("previous") or {}
    reports = {} if reports is None else reports
    merged = []
    for item in payload.get("procedures", []) or []:
        if not isinstance(item, dict) or not any(op in item for op in OPERATIONS):
            merged.append(item)
            continue
        ref = str(item.get("test") or "")
        entry = next((e for e in writes if ref in {e["id"], e["key"]}), None)
        prior = (previous.get(entry["id"]) or {}).get("procedure") if entry and entry["test"] else None
        if prior is None:
            errors.append(f"procedure for {ref or '<missing>'} patch needs an existing case with a validated "
                          "procedure and a `patch` object; give the complete procedure instead")
            continue
        result, report = _apply_operations(ref, prior, item, errors)
        if result is None:
            continue
        patch = item.get("patch", {})
        if "steps" in patch:  # statements about the old steps never describe new ones
            stale = [field for field in ("oracle_alignment", "claim_steps") if field not in patch and field in result]
            for field in stale:
                result.pop(field, None)
            report["stale_dropped"] = stale
        if "steps" in patch and "oracle_step" not in patch:
            # DF-18: an inherited oracle index is only kept when it still names the same observation.
            old_steps, new_steps = prior.get("steps", []), result.get("steps") or []
            inherited = prior.get("oracle_step") or len(old_steps)  # unset means the last step
            moved = moved_step(old_steps, new_steps, inherited)
            if moved is None:
                errors.append(f"procedure for {ref} patch replaces the steps and the previous oracle step "
                              f"{inherited} is no longer present unchanged; give `oracle_step` in the patch")
                continue
            if prior.get("oracle_step") or moved != len(new_steps):
                result["oracle_step"] = moved
            report["oracle_step"] = [inherited, moved]
        if "steps" in patch:
            report["steps"] = [len(prior.get("steps", [])), len(result.get("steps") or [])]
        reports[entry["id"]] = report
        merged.append(result)
    return {**payload, "procedures": merged}


def associated(refs: list[str], entry: dict[str, Any], kind: str) -> list[str]:
    """PM-16: a case's Question or Finding links after the entry's explicit attach / detach."""
    ops = [a for a in entry.get("associations") or [] if a["kind"] == kind]
    detached = {a["ref"] for a in ops if a["op"] == "DETACH"}
    return sorted({r for r in refs if r not in detached} | {a["ref"] for a in ops if a["op"] == "ATTACH"})


def moved_step(old_steps: list[dict[str, Any]], new_steps: list[dict[str, Any]], number: Any) -> int | None:
    """The new position of an old step that is still present word for word (action and expected
    result), when it appears exactly once; None otherwise. Objective identity, not a semantic match:
    a reworded or duplicated step needs an explicit revalidation."""
    if not isinstance(number, int) or not 1 <= number <= len(old_steps):
        return None
    wanted = (_squash(old_steps[number - 1].get("action")), _squash(old_steps[number - 1].get("expected_result")))
    hits = [i for i, step in enumerate(new_steps, 1)
            if (_squash(step.get("action")), _squash(step.get("expected_result"))) == wanted]
    return hits[0] if len(hits) == 1 else None


def build_cases(payload: dict[str, Any], analysis: dict[str, Any], base: dict[str, Any],
                context: dict[str, Any]) -> dict[str, Any]:
    errors = unknown_keys(payload, {"procedures"}, "ADR procedures")
    writes = [e for e in analysis["test_cases"] if e["action"] in DEFINES]
    reports: dict[str, Any] = {}
    payload = _merge_patches(payload, writes, context, errors, reports)
    by_id = {c["id"]: c for c in base["cases"]}
    for cid, report in reports.items():  # PM-21: end-to-end cases that compose a patched case
        report["composed_by"] = sorted(c["id"] for c in base["cases"] if cid in c.get("composes", []))
    locale = base["output_locale"]
    new_questions = analysis["questions"]
    resolved = {d["question"] for d in analysis["question_dispositions"] if d["disposition"] == "RESOLVED_BY_ADR"} |         {q for q, items in base["question_dispositions"].items() if items[-1]["disposition"] == "RESOLVED_BY_ADR"}
    question_keys = {q["id"] for q in base["questions"]} | {q["key"] for q in new_questions} | {q["id"] for q in new_questions}
    blocking = {q["id"] for q in base["questions"] if q["blocking"] and q["id"] not in resolved}
    blocking |= {q["key"] for q in new_questions if q["blocking"]} | {q["id"] for q in new_questions if q["blocking"]}
    tests, blocking_by_test = [], {}
    for entry in writes:
        design = entry["design"]
        tests.append({"key": entry["key"] or entry["id"], "id": entry["id"], "title": design["title"],
                      "trigger": design["trigger"], "objective": design["objective"], "expected": design["expected"],
                      "basis": design["basis"], "primary_type": design["primary_type"]})
        linked = {q["id"] for q in new_questions if entry["id"] in q["tests"] and q["blocking"]}
        previous = by_id.get(entry["id"], {})
        linked |= set(associated(previous.get("question_refs", []), entry, "question")) & blocking
        blocking_by_test[entry["id"]] = bool(linked)
    adr_texts, parent_texts = context["adr_texts"], context["parent_texts"]
    validated: dict[str, Any] = {}
    try:
        validated = procedure_stage.validate_procedures(payload, {
            "locale": locale, "tests": tests, "question_keys": sorted(question_keys),
            "blocking_by_test": blocking_by_test, "blocking_questions": blocking,
            "source_tokens": procedure_stage.source_vocabulary([*adr_texts.values(), *parent_texts.values()]),
        })["procedures"]
    except StageError as exc:
        errors.extend(exc.errors)
    known_sources = {**parent_texts, **adr_texts}
    corpus = _squash(" ".join(known_sources.values()))
    for item in payload.get("procedures", []) or []:
        ref = str(item.get("test") or "")
        entry = next((e for e in writes if ref in {e["id"], e["key"]}), None)
        label = f"procedure for {ref or '<missing>'}"
        refs = [r for r in item.get("evidence_refs", []) or [] if isinstance(r, dict)]
        refs.extend(ref for variant in validated.get((entry or {}).get("id"), {}).get("execution_variants", [])
                    for ref in variant["evidence_refs"])
        for evidence in refs:
            source = str(evidence.get("source", ""))
            if source not in known_sources:
                errors.append(f"{label} evidence_refs source {source!r} is neither an ADR file nor a parent source")
                continue
            start, end = evidence.get("line_start"), evidence.get("line_end", evidence.get("line_start"))
            total = len(known_sources[source].splitlines())
            if start is not None and not (isinstance(start, int) and isinstance(end, int) and 1 <= start <= end <= total):
                errors.append(f"{label} evidence_refs {source}:{start}-{end} is not a valid line range ({total} lines)")
        if entry is None:
            continue
        own = corpus + " " + _squash(json.dumps(by_id.get(entry["id"], {}), ensure_ascii=False))
        texts = [str(v) for v in item.get("preconditions", []) or []]
        texts += [f"{s.get('action', '')} {s.get('expected_result') or ''}" for s in item.get("steps", []) or []]
        contract = item.get("request_contract") if isinstance(item.get("request_contract"), dict) else {}
        texts += [str(contract.get(field) or "") for field in ("endpoint", "body")]
        invented = invented_literals(texts, own)
        if invented:
            errors.append(f"{label} states {invented}, which no selected evidence contains; never invent a route, "
                          "selector, URL or message — cite it, or keep the step's intent and declare "
                          "MISSING_EXECUTION_SURFACE / UNKNOWN_SETUP_PATH")
    cases, changes, revalidation = {}, {}, {}
    if errors:
        return {"errors": errors, "cases": cases, "changes": changes}
    for entry in writes:
        for decl in entry.get("claim_exercises", []):
            steps = validated[entry["id"]]["steps"]
            if decl["disposition"] != "STILL_EXERCISED":
                continue
            if not 1 <= decl["step"] <= len(steps):
                errors.append(f"{entry['id']} claim_exercises {decl['claim']} names step {decl['step']}, which the "
                              f"resulting procedure ({len(steps)} steps) does not have")
            elif not steps[decl["step"] - 1].get("expected_result"):
                errors.append(f"{entry['id']} claim_exercises {decl['claim']} names step {decl['step']}, "
                              "which has no expected result")
    if errors:
        return {"errors": errors, "cases": cases, "changes": changes}
    allocations = _new_structures(writes, analysis, base)
    for entry in writes:
        procedure = validated[entry["id"]]
        case, notes = assemble(entry, procedure, by_id.get(entry["id"]), analysis, base, allocations)
        _schema(case, f"resulting {entry['id']}", errors)
        cases[entry["id"]] = case
        revalidation[entry["id"]] = notes
        if entry["test"]:
            changes[entry["id"]] = change_record(by_id[entry["id"]], case)
    for entry in analysis["test_cases"]:
        if entry["action"] == "RETRACE":
            case, notes = retrace(by_id[entry["id"]], entry, analysis, base)
            _schema(case, f"retraced {entry['id']}", errors)
            cases[entry["id"]], revalidation[entry["id"]] = case, notes
            changes[entry["id"]] = change_record(by_id[entry["id"]], case)
    for survivor, retired in _consolidations(analysis).items():
        before = cases.get(survivor, by_id[survivor])
        case = absorb(before, [by_id[r] for r in retired])
        _schema(case, f"consolidation survivor {survivor}", errors)
        cases[survivor] = case
        changes[survivor] = change_record(by_id[survivor], case)
        revalidation.setdefault(survivor, {})["absorbed"] = retired
    return {"errors": errors, "cases": cases, "changes": changes, "procedures": validated,
            "traceability": revalidation, "patch_report": reports,
            "new_scenarios": allocations["scenarios"], "new_coverage_points": allocations["coverage_points"]}


def _consolidations(analysis: dict[str, Any]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for entry in analysis["test_cases"]:
        if entry["action"] == "CONSOLIDATE":
            result.setdefault(entry["survivor"], []).append(entry["id"])
    return result


def _identifier_of(base: dict[str, Any], analysis: dict[str, Any]) -> dict[str, str]:
    requirements = [*base["requirements"], *base["adr_requirements"], *analysis["new_requirements"]]
    return {r["id"]: r["source_identifier"] for r in requirements if r.get("source_identifier")}


def traceability(previous: dict[str, Any] | None, entry: dict[str, Any], analysis: dict[str, Any],
                 base: dict[str, Any]) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """Requirement refs, identifiers and tags of a resulting case. Existing granular identifiers and
    tags are kept; only an explicitly removed requirement takes its own identifier away. A case gets
    the requirements its decisions *change* (or the ones it names explicitly), never every
    requirement a decision merely relates to: those are recorded as contextual association."""
    identifier = _identifier_of(base, analysis)
    previous = previous or {}
    removed = [r["requirement"] for r in entry.get("remove_requirements", [])]
    decisions = entry.get("decisions", [])
    changes_of = analysis.get("changes_of") or {}
    if entry.get("requirements") is not None:
        added = list(entry["requirements"])
    elif previous:
        added = [r for d in decisions for r in changes_of.get(d, analysis["requirements_of"].get(d, []))]
    else:
        added = [r for d in decisions for r in changes_of.get(d, [])] or \
            [r for d in decisions for r in analysis["requirements_of"].get(d, [])]
    refs = list(dict.fromkeys([*[r for r in previous.get("requirement_refs", []) if r not in removed], *added]))
    related = [r for d in decisions for r in analysis["requirements_of"].get(d, [])]
    contextual = [r for r in dict.fromkeys(related) if r not in refs and r not in removed]
    keep = {identifier[r] for r in refs if r in identifier}
    dropped = {identifier[r] for r in removed if r in identifier} - keep
    new_ids = [identifier[r] for r in refs if r in identifier]
    identifiers = list(dict.fromkeys([*[i for i in previous.get("source_identifiers", []) if i not in dropped], *new_ids]))
    tags = list(dict.fromkeys([*[t for t in previous.get("tags", []) if t not in dropped], *new_ids]))
    notes = {"requirements_added": [r for r in refs if r not in previous.get("requirement_refs", [])],
             "requirements_removed": entry.get("remove_requirements", []),
             "contextual_requirements": contextual,
             "identifiers_preserved": [i for i in previous.get("source_identifiers", []) if i in identifiers],
             "identifiers_removed": sorted(dropped)}
    return {"requirement_refs": refs, "source_identifiers": identifiers, "tags": tags}, notes


def claim_exercises(previous: dict[str, Any] | None, entry: dict[str, Any], steps: list[dict[str, Any]],
                    restorable: dict[str, str] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Revalidate the previous claim -> step mapping against the resulting procedure. A mapping is
    kept unchanged only when its observed step still says the same thing; otherwise the model's
    explicit revalidation decides, and an unrevalidated mapping is dropped, never copied stale."""
    declared = {d["claim"]: d for d in entry.get("claim_exercises", [])}
    old_steps = (previous or {}).get("steps", [])
    kept, record = [], []
    for item in (previous or {}).get("claim_exercise_map", []) or []:
        decl = declared.get(item["claim_id"])
        if decl and decl["disposition"] == "STILL_EXERCISED":
            kept.append({**copy.deepcopy(item), "step_refs": [decl["step"]]})
            record.append({"claim": item["claim_id"], "result": "REVALIDATED", "step": decl["step"]})
        elif decl:
            record.append({"claim": item["claim_id"], "result": "NO_LONGER_EXERCISED", "reason": decl["reason"]})
        elif old_steps == steps and item.get("step_refs"):
            kept.append(copy.deepcopy(item))
            record.append({"claim": item["claim_id"], "result": "KEPT_ORACLE_UNCHANGED"})
        elif item.get("step_refs") and all(moved_step(old_steps, steps, n) for n in item["step_refs"]):
            refs = [moved_step(old_steps, steps, n) for n in item["step_refs"]]
            kept.append({**copy.deepcopy(item), "step_refs": refs})
            record.append({"claim": item["claim_id"], "result": "KEPT_STEP_MOVED", "step_refs": refs})
        else:
            record.append({"claim": item["claim_id"], "result": "STALE_REMOVED",
                           "reason": "the observed step changed and the mapping was not revalidated"})
    for claim, point in sorted((restorable or {}).items()):  # a claim given back after an earlier withdrawal
        decl = declared.get(claim)
        if decl and decl["disposition"] == "STILL_EXERCISED":
            kept.append({"claim_id": claim, "coverage_point_id": point, "test_case_id": previous["id"],
                         "step_refs": [decl["step"]], "assertion_refs": ["expected"],
                         "primary_type": previous.get("primary_type") or previous.get("type")})
            record.append({"claim": claim, "result": "RESTORED", "step": decl["step"], "coverage_point": point})
    return kept, record


def _new_structures(writes: list[dict[str, Any]], analysis: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Scenario families and coverage points a CREATE needs, continuing the project numbering."""
    from adr_contract import next_ids
    scenarios = {normalize(s.get("title")): s["id"] for s in base["scenarios"]}
    new_scenarios: list[dict[str, Any]] = []
    points = {p.get("adr_decision"): p["id"] for p in base["coverage_points"] if p.get("adr_decision")}
    new_points: list[dict[str, Any]] = []
    decisions = {d["id"]: d for d in [*base["decisions"], *analysis["decisions"]]}
    for entry in writes:
        if entry["action"] != "CREATE":
            continue
        family = normalize(entry["design"]["family"])
        if family not in scenarios:
            scenarios[family] = next_ids("SCN-", [s["id"] for s in [*base["scenarios"], *new_scenarios]], 1)[0]
            new_scenarios.append({"id": scenarios[family], "title": entry["design"]["family"], "type": "SCENARIO_FAMILY",
                                  "requirement_refs": [], "coverage_point_refs": [], "test_case_refs": []})
        for decision_id in entry["decisions"]:
            if decision_id not in points:
                points[decision_id] = next_ids("CP-", [p["id"] for p in [*base["coverage_points"], *new_points]], 1)[0]
                decision = decisions[decision_id]
                new_points.append({"id": points[decision_id],
                                   "requirement_ref": (analysis["requirements_of"].get(decision_id) or [None])[0],
                                   "statement": decision["statement"], "clause_refs": [],
                                   "source_refs": [{"source": decision["source"], "reference": decision["reference"]}],
                                   "disposition": "TEST_CASE", "target_refs": [], "adr_decision": decision_id})
    return {"scenario_of": scenarios, "scenarios": new_scenarios, "point_of": points, "coverage_points": new_points}


def assemble(entry: dict[str, Any], procedure: dict[str, Any], previous: dict[str, Any] | None,
             analysis: dict[str, Any], base: dict[str, Any], allocations: dict[str, Any]
             ) -> tuple[dict[str, Any], dict[str, Any]]:
    """The complete resulting Test Case, in the canonical shape (the same fields build_canonical writes)."""
    design = entry["design"]
    decisions = {d["id"]: d for d in [*base["decisions"], *analysis["decisions"]]}
    trace, notes = traceability(previous, entry, analysis, base)
    resolved = {d["question"] for d in analysis["question_dispositions"] if d["disposition"] == "RESOLVED_BY_ADR"}
    question_ids = {q["key"]: q["id"] for q in analysis["questions"]}
    questions = [q for q in (previous or {}).get("question_refs", []) if q not in resolved]
    questions += [q["id"] for q in analysis["questions"] if entry["id"] in q["tests"]]
    questions += [question_ids.get(u["question"], u["question"]) for u in procedure["unknowns"] if u["question"]]
    findings = list((previous or {}).get("finding_refs", [])) + [f["id"] for f in analysis["findings"] if entry["id"] in f["tests"]]
    decision_refs = [{"source": decisions[d]["source"], "reference": decisions[d]["reference"]} for d in entry["decisions"]]
    source_refs = []
    for ref in [*decision_refs, *(previous or {}).get("source_refs", []), *procedure.get("evidence_refs", [])]:
        clean = {"source": str(ref.get("source")), "reference": str(ref.get("reference") or ref.get("locator") or "")}
        if clean["reference"] and clean not in source_refs:
            source_refs.append(clean)
    if previous:
        scenario_refs, point_refs = previous["scenario_refs"], previous["coverage_point_refs"]
    else:
        scenario_refs = [allocations["scenario_of"][normalize(design["family"])]]
        point_refs = list(dict.fromkeys(allocations["point_of"][d] for d in entry["decisions"]))
    case = {
        "schema_version": "2.2", "id": entry["id"], "title": design["title"], "status": procedure["status"],
        "priority": design["priority"], "type": design["primary_type"], "objective": design["objective"],
        "requirement_refs": trace["requirement_refs"], "scenario_refs": scenario_refs, "coverage_point_refs": point_refs,
        "source_refs": source_refs, "preconditions": procedure["preconditions"], "test_data": procedure["test_data"],
        "steps": procedure["steps"], "postconditions": procedure["postconditions"], "cleanup": procedure["cleanup"],
        "state_contract": procedure_stage.state_contract(procedure["cleanup"], procedure.get("restoration")),
        **({"restoration": procedure["restoration"]} if procedure.get("restoration") else {}), "tags": trace["tags"],
        "notes": procedure["notes"] + [f"{u['kind']}: {u['detail']}" for u in procedure["unknowns"]],
        "test_basis": design["basis"], "primary_type": design["primary_type"],
        "secondary_tags": list((previous or {}).get("secondary_tags", [])), "execution_status": procedure["status"],
        "question_refs": associated(questions, entry, "question"), "finding_refs": associated(findings, entry, "finding"),
        "composes": list((previous or {}).get("composes", [])) or list(entry.get("composes", [])),
        "automation_candidate": procedure["automation_suitability"] in {"HIGH", "MEDIUM"},
        "automation_layer": procedure["automation_layer"], "automation_tool_hint": procedure["automation_tool_hint"],
        "deterministic": design["basis"] != "EXPLORATORY", "priority_reason": design["priority_reason"],
        "automation_suitability": procedure["automation_suitability"],
        "automation_readiness": procedure["automation_readiness"], "readiness_blockers": procedure["readiness_blockers"],
        "failure_domain": design["failure_domain"], "source_identifiers": trace["source_identifiers"],
    }
    from adr_contract import withdrawn_claims
    restorable = withdrawn_claims(base, previous["id"]) if previous else {}
    kept, record = claim_exercises(previous, entry, procedure["steps"], restorable)
    notes["claim_exercises"] = record
    if kept:
        case["claim_exercise_map"] = kept
    exception = (previous or {}).get("atomicity_exception")
    if exception:
        still = [c for c in exception.get("claim_ids", []) if any(k["claim_id"] == c for k in kept)]
        if len(still) > 1:
            case["atomicity_exception"] = {**copy.deepcopy(exception), "claim_ids": still}
    consolidation, consolidation_note = carried_consolidation(previous, kept, procedure["steps"], record)
    if consolidation:
        case["consolidation"] = consolidation
    if consolidation_note:
        notes["consolidation"] = consolidation_note
    for field in ("e2e_stage_map", "expansion_checklist_item"):
        if (previous or {}).get(field):
            case[field] = copy.deepcopy(previous[field])
    for field in ("execution_variants", "request_contract"):
        if procedure.get(field):
            case[field] = procedure[field]
    if case.get("execution_variants"):  # PM-38: a new Question's key becomes its id
        case["execution_variants"] = [
            {**v, "oracle": {**v["oracle"], "question": question_ids.get(v["oracle"]["question"], v["oracle"]["question"])}}
            if (v.get("oracle") or {}).get("question") else v for v in case["execution_variants"]]
    if design.get("dimension"):
        case["expansion_dimension"] = design["dimension"]
    elif (previous or {}).get("expansion_dimension"):
        case["expansion_dimension"] = previous["expansion_dimension"]
    if procedure.get("single_step_reason"):
        case["single_step_reason"] = procedure["single_step_reason"]
    return case, notes


def carried_consolidation(previous: dict[str, Any] | None, kept: list[dict[str, Any]], steps: list[dict[str, Any]],
                          record: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
    """Front T: a consolidated case keeps its per-check judgment through an update only for the
    claims the revalidated claim mapping still exercises, each on the step that mapping names. A
    check revalidated on a step takes that step's expected result (the model wrote it this
    round); a check whose step did not change keeps its own. Fewer than two checks on distinct
    steps no longer make a consolidated case, and the consolidation is withdrawn, never kept stale."""
    previous_consolidation = (previous or {}).get("consolidation")
    if not previous_consolidation:
        return None, None
    mapped = {item["claim_id"]: item["step_refs"] for item in kept if item.get("step_refs")}
    revalidated = {r["claim"] for r in record if r["result"] == "REVALIDATED"}
    checks = []
    for check in previous_consolidation["checks"]:
        refs = mapped.get(check["claim_id"])
        if not refs:
            continue
        expected = check["expected"]
        if check["claim_id"] in revalidated and 0 < refs[0] <= len(steps):
            expected = steps[refs[0] - 1].get("expected_result") or expected
        checks.append({**copy.deepcopy(check), "step_refs": list(refs), "expected": expected})
    distinct = len({tuple(c["step_refs"]) for c in checks}) == len(checks)
    if len(checks) < 2 or not distinct:
        return None, ("WITHDRAWN: fewer than two claims remain on distinct steps"
                      if len(checks) < 2 else "WITHDRAWN: two remaining claims share a step")
    return {**copy.deepcopy(previous_consolidation), "checks": checks}, \
        ("KEPT" if len(checks) == len(previous_consolidation["checks"]) else "NARROWED")


def retrace(previous: dict[str, Any], entry: dict[str, Any], analysis: dict[str, Any], base: dict[str, Any]
            ) -> tuple[dict[str, Any], dict[str, Any]]:
    """A traceability correction: only requirement refs, identifiers and tags change; the procedure,
    oracle and every other field keep their bytes."""
    trace, notes = traceability(previous, {**entry, "decisions": []}, analysis, base)
    links = {f"{kind}_refs": associated(previous.get(f"{kind}_refs", []), entry, kind) for kind in ("question", "finding")}
    return {**copy.deepcopy(previous), **trace, **links}, notes


def absorb(survivor: dict[str, Any], retired: list[dict[str, Any]]) -> dict[str, Any]:
    """The survivor of an approved consolidation keeps its own definition and gains every legitimate
    reference of the retired equivalents, so no trace, Question or Finding is lost."""
    case = copy.deepcopy(survivor)
    for other in retired:
        for field in (*TRACE_FIELDS, "coverage_point_refs"):
            merged = list(case.get(field, []))
            for value in other.get(field, []):
                if value not in merged:
                    merged.append(value)
            case[field] = sorted(merged) if field in {"question_refs", "finding_refs"} else merged
    return case


def _schema(case: dict[str, Any], label: str, errors: list[str]) -> None:
    import validation
    validation.validate_schema(case, "test-case.schema.json", label, errors)


def change_record(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Field-level before/after of the persisted definitions — never reconstructed from prose."""
    changed, unchanged, fields = [], [], {}
    for field in DEFINITION_FIELDS:
        if before.get(field) == after.get(field):
            unchanged.append(field)
            continue
        changed.append(field)
        fields[field] = {"before": before.get(field), "after": after.get(field)}
    steps = []
    old, new = before.get("steps", []), after.get("steps", [])
    for number in range(1, max(len(old), len(new)) + 1):
        a = old[number - 1] if number <= len(old) else None
        b = new[number - 1] if number <= len(new) else None
        if a is None or b is None:
            steps.append({"step": number, "change": "ADDED" if a is None else "REMOVED"})
        else:
            parts = [p for p in ("action", "expected_result") if a.get(p) != b.get(p)]
            if parts:
                steps.append({"step": number, "change": "CHANGED", "parts": parts})
    return {"changed": changed, "unchanged": unchanged, "fields": fields, "steps": steps,
            "previous_definition_digest": stable_digest(before), "effective_definition_digest": stable_digest(after)}
