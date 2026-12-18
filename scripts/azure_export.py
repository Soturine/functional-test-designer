#!/usr/bin/env python3
"""ftd-azure: FTD-run aggregation for a normalized Azure DevOps Test Plans input,
organized requirement by requirement. Local and deterministic: it never contacts Azure.

This module owns only the FTD side: selecting a canonical run and its finalized chaos
runs (/ftd-chaos; stored internally under `challenges/<id>`), minting stable scoped
export keys, normalizing canonical/chaos cases into common export records, and
building requirement -> case relationships. Every Azure-specific concern — payload
mapping, Suite placement, create/update/unchanged/conflict diffing, external ids,
content hashes, integration state and transport/publish — stays owned by
`integrations/azure_devops.py`; this module calls into it rather than reimplementing it.

A chaos case (`CH-017`) never becomes `TC-244`: locally it stays a chaos identity
forever. Only its Azure *export key* — `chaos:<chaos_run_id>:CH-017` — identifies it as
a Test Case work item, so two chaos runs that both mint `CH-001` never collide. Keys
written by earlier versions as `challenge:<id>:CH-017` are migrated deterministically.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import artifact_root_of, locale_language, normalize_identifier, read_json, variant_rows_by_case, write_json
from procedures import AUTOMATION_UNKNOWNS, MATERIAL_UNKNOWNS, state_contract
import pipeline
from integrations import azure_manual_import as manual
from integrations.azure_devops import (
    build_group_suite_mapping, build_preview, load_integration_state, persist_integration_state,
    write_fallback_export,
)

UNASSIGNED = "Unassigned"
SCHEMA_VERSION = "2"
LEGACY_CHAOS_PREFIX = "challenge:"


def canonical_export_key(local_id: str) -> str:
    return f"canonical:{local_id}"


def chaos_export_key(chaos_run_id: str, local_id: str) -> str:
    return f"chaos:{chaos_run_id}:{local_id}"


def migrate_export_key(key: str) -> str:
    """`challenge:<id>:CH-001` (pre-ftd-chaos) -> `chaos:<id>:CH-001`; other keys unchanged."""
    return "chaos:" + key[len(LEGACY_CHAOS_PREFIX):] if key.startswith(LEGACY_CHAOS_PREFIX) else key


def migrate_integration_state(state: dict[str, Any]) -> dict[str, Any]:
    """Integration state keyed by legacy export keys, re-keyed without losing external ids."""
    entries = state.get("test_cases", {})
    return {**state, "test_cases": {migrate_export_key(key): value for key, value in entries.items()}}


def _export_canonical_case(case: dict[str, Any]) -> dict[str, Any]:
    cleanup = list(case.get("cleanup", []))
    return {
        "export_key": canonical_export_key(case["id"]), "local_id": case["id"], "source_kind": "CANONICAL",
        "title": case["title"], "priority": case["priority"], "status": case["status"],
        "preconditions": case.get("preconditions", []),
        "test_data": case.get("test_data", []),
        "steps": [{"action": s["action"], "expected_result": s.get("expected_result")} for s in case.get("steps", [])],
        "postconditions": case.get("postconditions", []), "cleanup": cleanup,
        "state_contract": case.get("state_contract") or state_contract(cleanup),
        **({"restoration": case["restoration"]} if case.get("restoration") else {}),
        "requirement_refs": case.get("source_identifiers", []),
        "related_test_cases": [], "question_refs": list(case.get("question_refs", [])),
        "execution_tags": list(case.get("tags", [])),
        **({"consolidation": {"continue_after_failure": case["consolidation"]["continue_after_failure"],
                              "failure_note": case["consolidation"]["failure_note"],
                              "checks": [{k: c[k] for k in ("claim_id", "step_refs", "expected")}
                                         for c in case["consolidation"]["checks"]]}}
           if case.get("consolidation") else {}),
        "automation_suitability": case.get("automation_suitability"),
        "automation_readiness": case.get("automation_readiness"),
        "readiness_blockers": list(case.get("readiness_blockers", [])),
        "automation_layer": case.get("automation_layer"), "automation_tool_hint": case.get("automation_tool_hint"),
        "execution_variants": case.get("execution_variants", []), "request_contract": case.get("request_contract"),
        "environment_requirements": [], "required_resources": [], "chaos_run_id": None,
    }


def readiness_reasons(case: dict[str, Any]) -> list[dict[str, str]]:
    """DF-21: what is missing, in the procedure's own words — the structured unknowns it declared
    (`KIND: detail` notes), never an invented blocker."""
    kinds = {*MATERIAL_UNKNOWNS, *AUTOMATION_UNKNOWNS}
    reasons = []
    for note in case.get("notes", []) or []:
        kind, _, detail = str(note).partition(": ")
        if kind in kinds and detail.strip():
            reasons.append({"kind": kind, "detail": detail.strip(),
                            "affects": "AUTOMATION_ONLY" if kind in AUTOMATION_UNKNOWNS else "EXECUTION"})
    return reasons


def procedure_notes(case: dict[str, Any]) -> list[str]:
    """PM-14: the procedure's own free-text notes (execution hints, known limitations), as the
    agent wrote them. A `KIND: detail` unknown is not repeated here: it is a readiness reason."""
    unknown_notes = {f"{item['kind']}: {item['detail']}" for item in readiness_reasons(case)}
    return [note for note in case.get("notes", []) or []
            if note.strip() and note.strip() not in unknown_notes]


def attach_procedure_notes(package: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Opt-in (`--procedure-notes`): each canonical record carries its procedure notes, shown in
    their own Azure description section as context, never as preconditions, evidence or a result.
    Off by default, so published hashes do not change for anyone who did not ask for it."""
    by_id = {c["id"]: c for c in cases}
    for record in package["test_cases"]:
        case = by_id.get(record.get("local_id"))
        if case and record.get("source_kind", "CANONICAL") == "CANONICAL":
            notes = procedure_notes(case)
            if notes:
                record["procedure_notes"] = notes
    package.setdefault("options", {})["procedure_notes"] = True
    return package


def chaos_question_refs(case: dict[str, Any]) -> list[str]:
    """The Questions a CH case points at: its related_questions, then those its unknowns link."""
    refs = [*case.get("related_questions", []), *(u.get("question") for u in case.get("unknowns", []))]
    return list(dict.fromkeys(ref for ref in refs if ref))


def _export_chaos_case(chaos_run_id: str, case: dict[str, Any]) -> dict[str, Any]:
    return {
        "export_key": chaos_export_key(chaos_run_id, case["id"]), "local_id": case["id"],
        "source_kind": "CHAOS", "title": case["title"], "priority": case.get("priority", "MEDIUM"),
        "status": case.get("status", "NEEDS_REVIEW"),
        "preconditions": case.get("preconditions", []), "test_data": case.get("test_data", []),
        "steps": [{"action": s["action"], "expected_result": s.get("expected_result")} for s in case.get("steps", [])],
        "postconditions": case.get("postconditions", []), "cleanup": case.get("cleanup", []),
        "state_contract": case.get("state_contract") or state_contract(case.get("cleanup", [])),
        "requirement_refs": case.get("related_source_identifiers", []),
        "related_test_cases": case.get("related_test_cases", []), "question_refs": chaos_question_refs(case),
        "execution_tags": case.get("execution_tags", []),
        "automation_suitability": case.get("automation_suitability"),
        "automation_readiness": None,
        "readiness_blockers": sorted({u["kind"] for u in case.get("unknowns", []) if u.get("kind")}),
        "automation_layer": None, "automation_tool_hint": None,
        "execution_variants": case.get("execution_variants", []), "request_contract": case.get("request_contract"),
        "environment_requirements": case.get("environment_requirements", []),
        "required_resources": case.get("required_resources", []), "chaos_run_id": chaos_run_id,
    }


def attach_question_details(package: dict[str, Any], questions: list[dict[str, Any]], *,
                            include_case_links: bool = False) -> dict[str, Any]:
    """Opt-in (FTD-I06): each record carries the full text of the Questions it references, so a
    tester in Azure sees what is open and whether it blocks. Off by default, so published content
    hashes do not change for users who did not ask for it; FTD_METADATA_V1 is unchanged."""
    by_id = {q["id"]: q for q in questions}
    by_case: dict[str, list[str]] = {}
    if include_case_links:
        for q in questions:
            for case_id in q.get("related_test_cases", []):
                by_case.setdefault(case_id, []).append(q["id"])
    for record in package["test_cases"]:
        refs = list(dict.fromkeys([*record.get("question_refs", []), *by_case.get(record["local_id"], [])]))
        if include_case_links:
            record["question_refs"] = [ref for ref in refs if ref in by_id]
        details = [{"id": ref, "question": by_id[ref].get("question"), "blocking": bool(by_id[ref].get("blocking")),
                    "impact": by_id[ref].get("impact")} for ref in refs if ref in by_id]
        if details:
            record["question_details"] = details
            blocking = [q["id"] for q in details if q["blocking"]]
            if blocking:
                record["blocking_question_refs"] = blocking
    package.setdefault("options", {})["question_details"] = True
    return package


def attach_case_context(package: dict[str, Any], cases: list[dict[str, Any]],
                        findings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Opt-in (v2.8.0, DF-21/DF-22): each record carries its priority rationale, what is missing
    before it can be executed, the Findings that concern it and the source evidence it was
    designed from, so a tester in Azure understands the case without the local report. Off by
    default, like question details: published hashes do not change for users who did not ask for
    it; FTD_METADATA_V1 is unchanged."""
    by_id = {c["id"]: c for c in cases}
    for record in package["test_cases"]:
        case = by_id.get(record.get("local_id"))
        if not case or record.get("source_kind", "CANONICAL") != "CANONICAL":
            continue
        if case.get("priority_reason"):
            record["priority_reason"] = case["priority_reason"]
        reasons = readiness_reasons(case)
        if reasons:
            record["readiness_reasons"] = reasons
        related = [f for f in findings or []
                   if f["id"] in case.get("finding_refs", []) or case["id"] in f.get("related_test_cases", [])]
        if related:
            record["finding_details"] = [{"id": f["id"], "type": f.get("type"), "statement": f.get("statement")}
                                         for f in related]
        evidence = list(dict.fromkeys(f"{ref['source']} ({ref['reference']})" for ref in case.get("source_refs", [])))
        if evidence:
            record["evidence"] = evidence
    package.setdefault("options", {})["case_context"] = True
    return package


def attach_context_locale(package: dict[str, Any], locale: str) -> None:
    language = locale_language(locale)
    for record in package["test_cases"]:
        record["context_locale"] = language
    package.setdefault("options", {})["localized_context"] = True


def build_export_package(
    run_dir: Path, *, chaos_ids: list[str] | None = None, requirement_mapping: dict[str, Any] | None = None,
    question_details: bool = False, case_context: bool = False, procedure_notes: bool = False,
    localized_context: bool = False,
) -> dict[str, Any]:
    """`chaos_ids=None` includes every finalized chaos run under this parent; an empty
    list means canonical-only; a specific list includes exactly those (each must be
    FINALIZED — an unfinished run is never consumed, and naming one is an error)."""
    run_dir = Path(run_dir).resolve()
    canonical = pipeline.read_canonical(run_dir / "canonical-suite.json")
    run = read_json(run_dir / "run.json")
    # Finalized chaos runs of this run and of the revision it explicitly supersedes; the
    # internal storage folder keeps its historical name `challenges/`.
    finalized = {item["chaos_run_id"]: item for item in pipeline._chaos_runs_for(run_dir)}
    if chaos_ids is None:
        picked = list(finalized.values())
    else:
        picked = []
        parents = [run_dir] + ([run_dir.parent / run["supersedes"]] if run.get("supersedes") else [])
        for chaos_id in chaos_ids:
            if chaos_id in finalized:
                picked.append(finalized[chaos_id])
            elif any((parent / "challenges" / chaos_id / "challenge-run.json").is_file() for parent in parents):
                raise ValueError(f"chaos run {chaos_id!r} is not finalized; only a finalized run can be exported")
            else:
                raise ValueError(f"chaos run {chaos_id!r} does not exist under {run_dir}")
    chaos_runs: list[dict[str, Any]] = []
    export_cases: list[dict[str, Any]] = [_export_canonical_case(case) for case in canonical["cases"]]
    for item in picked:
        export_cases.extend(_export_chaos_case(item["chaos_run_id"], case) for case in item["cases"])
        chaos_runs.append({"chaos_run_id": item["chaos_run_id"], "parent_run_id": item["parent_run_id"],
                           "cases": len(item["cases"])})
    rows = variant_rows_by_case(canonical["index"].get("variant_matrices"))  # T04: declared rows only
    for entry in export_cases:
        if entry["source_kind"] == "CANONICAL" and rows.get(entry["local_id"]):
            entry["variant_rows"] = rows[entry["local_id"]]
    requirement_mapping = requirement_mapping or {}
    by_identifier: dict[str, list[str]] = {}
    for entry in export_cases:
        origin = "DIRECT"
        idents = [normalize_identifier(v) for v in entry["requirement_refs"] if v]
        if not idents and entry["source_kind"] == "CHAOS" and entry["related_test_cases"]:
            related = [c for c in export_cases if c["source_kind"] == "CANONICAL" and c["local_id"] in entry["related_test_cases"]]
            idents = sorted({normalize_identifier(i) for case in related for i in case["requirement_refs"] if i})
            origin = "INHERITED_FROM_RELATED_TC"
        entry["trace_origin"] = origin if idents else "UNASSIGNED"
        for identifier in idents or [UNASSIGNED]:
            by_identifier.setdefault(identifier, []).append(entry["export_key"])
    req_titles = {normalize_identifier(r["source_identifier"]): (r["source_identifier"], r.get("source_title"))
                  for r in canonical["index"]["requirements"]}
    requirements = []
    for identifier, keys in sorted(by_identifier.items(), key=lambda item: (item[0] == UNASSIGNED, item[0])):
        if identifier == UNASSIGNED:
            requirements.append({"identifier": None, "title": None, "suite_name": UNASSIGNED,
                                 "external_id": None, "test_case_refs": sorted(set(keys))})
            continue
        display, title = req_titles.get(identifier, (identifier, None))
        requirements.append({
            "identifier": display, "title": title, "suite_name": suite_name(display, title),
            "external_id": (requirement_mapping.get(display) or {}).get("external_id"),
            "test_case_refs": sorted(set(keys)),
        })
    canonical_count = sum(1 for c in export_cases if c["source_kind"] == "CANONICAL")
    suites = _organization_suites(run_dir, canonical, picked, requirements)
    package = {
        "schema_version": SCHEMA_VERSION,
        "source_run": {"run_id": run["run_id"], "canonical_digest": canonical.get("semantic_fingerprint")},
        "chaos_runs": chaos_runs,
        "requirements": requirements,
        "suites": suites,
        "test_cases": export_cases,
        "diagnostics": {
            "canonical_test_cases": canonical_count,
            "chaos_test_cases": len(export_cases) - canonical_count,
            "requirement_groups": sum(1 for r in requirements if r["identifier"]),
            "unassigned_cases": len(by_identifier.get(UNASSIGNED, [])),
            "suites": len(suites),
            "suite_placements": sum(len(s["test_case_refs"]) for s in suites),
            "multi_suite_cases": sum(1 for count in _placements(suites).values() if count > 1),
            "cloned_test_cases": 0,
        },
    }
    if question_details:
        attach_question_details(package, canonical["questions"]["questions"])
    if case_context:
        attach_case_context(package, canonical["cases"], canonical["index"].get("findings", []))
    if procedure_notes:
        attach_procedure_notes(package, canonical["cases"])
    if localized_context:
        attach_context_locale(package, canonical["index"].get("output_locale", "en"))
    return package


def suite_name(identifier: str | None, title: str | None) -> str:
    """`identifier — official title` when both exist; any official identifier scheme works."""
    if identifier and title and title.strip() and title.strip() != identifier:
        return f"{identifier} — {title.strip()}"
    return identifier or title or UNASSIGNED


SUITE_TYPES = {"FUNCTIONAL": "REQUIREMENT_BASED", "USE_CASE": "STATIC", "TRANSVERSAL": "STATIC", "EXECUTION_VIEW": "STATIC"}
# Azure display order: requirement groups, then use-case groups, then transversal rules, then
# execution views (kept in the organization's own order), then anything unassigned.
SUITE_KIND_RANK = {"FUNCTIONAL": 0, "USE_CASE": 1, "TRANSVERSAL": 2, "EXECUTION_VIEW": 3}


def natural_key(text: str | None) -> tuple:
    """`REQ-2` before `REQ-10`, `RF1` before `RF10` before `UC003`: digit runs compare as numbers,
    for any identifier scheme."""
    return tuple((0, int(part), "") if part.isdigit() else (1, 0, part.casefold())
                 for part in re.split(r"(\d+)", text or "") if part)


def _display_ordered(suites: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Requirement and use-case suites in natural identifier order; the others keep the
    organization's order. Members inside a suite are never reordered."""
    def key(item: tuple[int, dict[str, Any]]) -> tuple:
        position, suite = item
        rank = SUITE_KIND_RANK.get(suite["kind"], len(SUITE_KIND_RANK)) if suite.get("group") else len(SUITE_KIND_RANK)
        named = rank < SUITE_KIND_RANK["TRANSVERSAL"]
        return rank, natural_key(suite.get("identifier") or suite.get("group")) if named else (), position
    return [suite for _, suite in sorted(enumerate(suites), key=key)]


def _placements(suites: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for suite in suites:
        for key in suite["test_case_refs"]:
            counts[key] = counts.get(key, 0) + 1
    return counts


def _organization_suites(run_dir: Path, canonical: dict[str, Any], chaos_runs: list[dict[str, Any]],
                         requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Suites follow the publication organization (functional groups in operational order,
    transversal rules, execution views). Requirement identifiers stay trace metadata on each
    case. Without a persisted organization input, one suite per requirement is kept."""
    if not ((run_dir / "sources.json").is_file() and (run_dir / "run.json").is_file()):
        return _display_ordered([{"suite_name": r["suite_name"], "group": r["identifier"], "kind": "FUNCTIONAL",
                                  "suite_type": "REQUIREMENT_BASED", "order_source": "CANONICAL_ORDER",
                                  "test_case_refs": r["test_case_refs"]} for r in requirements])
    organization = pipeline.organization_for_run(run_dir, canonical, chaos_runs=chaos_runs)
    suites = []
    for group in organization["groups"]:
        keys = [canonical_export_key(m["case"]) if m["origin"] == "CANONICAL"
                else chaos_export_key(m["chaos_run_id"], m["case"]) for m in group["members"]]
        suites.append({
            "suite_name": group["label"], "group": group["id"], "kind": group["kind"],
            "suite_type": SUITE_TYPES.get(group["kind"], "STATIC"), "order_source": group["order_source"],
            "flow_reference": group.get("flow_reference"), "identifier": group.get("identifier"),
            "test_case_refs": list(dict.fromkeys(keys)),
        })
    placed = set(_placements(suites))
    orphans = [r for req in requirements for r in req["test_case_refs"] if r not in placed]
    if orphans:  # e.g. a chaos case related to nothing and tagged for no execution view
        suites.append({"suite_name": UNASSIGNED, "group": None, "kind": "UNASSIGNED", "suite_type": "STATIC",
                       "order_source": "CANONICAL_ORDER", "test_case_refs": list(dict.fromkeys(orphans))})
    return _display_ordered(suites)


def _suite_groups(package: dict[str, Any]) -> list[dict[str, Any]]:
    """FTD's own organization as the generic named groups `azure_devops.build_group_suite_mapping`
    expects. Naming a group is FTD aggregation; turning groups into Azure Suite placements is
    delegated."""
    return [{"suite": s["suite_name"], "suite_type": s["suite_type"], "export_keys": s["test_case_refs"]}
            for s in package["suites"]]


def preview_export(
    package: dict[str, Any], *, project: str, plan: str, suite: str, mapping: dict[str, Any] | None = None,
    include_needs_review: bool = True,
) -> dict[str, Any]:
    """Local and read-only: no remote call happens here. All Azure-specific mapping,
    diffing and Suite placement is delegated to integrations/azure_devops.py."""
    carried = ("local_id", "title", "priority", "status", "preconditions", "test_data", "steps", "postconditions", "cleanup",
               "state_contract", "requirement_refs", "related_test_cases", "question_refs", "blocking_question_refs", "maintenance", "source_kind", "automation_suitability",
               "automation_readiness", "readiness_blockers", "automation_layer", "automation_tool_hint",
               "required_resources", "environment_requirements", "chaos_run_id", "execution_variants",
               "request_contract", "question_details", "restoration", "priority_reason", "readiness_reasons",
               "finding_details", "evidence", "procedure_notes", "context_locale")
    azure_cases = [{"id": case["export_key"], "tags": case["execution_tags"], "coverage_point_refs": [],
                    **{field: case.get(field) for field in carried}} for case in package["test_cases"]]
    return build_preview(
        azure_cases, mapping or {}, project=project, plan=plan, suite=suite,
        include_needs_review=include_needs_review,
        suite_mapping=build_group_suite_mapping(_suite_groups(package)),
    )


def convert_run(
    run_dir: Path, *, chaos_ids: list[str] | None = None, output: Any = "json",
    requirement_mapping: dict[str, Any] | None = None, target: dict[str, str | None] | None = None,
    manual_import: dict[str, Any] | None = None, question_details: bool = False, case_context: bool = False,
    procedure_notes: bool = False, localized_context: bool = False,
) -> dict[str, Any]:
    """/ftd-azure: validated FTD state -> local Azure DevOps input JSON. Writes
    `<artifact_root>/output/azure/azure-export-package.json` (requirement-grouped input) and
    `azure-preview.json` (create/update/unchanged/skipped/conflicts plus Suite placements,
    diffed against local integration state). With `manual_import`, also writes the CSV files for
    a manual Azure Test Case import under `output/azure/manual-import/`. Never authenticates,
    never calls Azure."""
    formats = {str(token).strip().casefold() for token in (output.split(",") if isinstance(output, str) else output)}
    if formats != {"json"}:
        raise ValueError("/ftd-azure produces local JSON only; use --output json")
    run_dir = Path(run_dir).resolve()
    run = read_json(run_dir / "run.json")
    package = build_export_package(run_dir, chaos_ids=chaos_ids, requirement_mapping=requirement_mapping,
                                   question_details=question_details, case_context=case_context,
                                   procedure_notes=procedure_notes, localized_context=localized_context)
    import_plan = None
    if manual_import is not None:  # decided before anything is written
        options = manual.import_options(**{k: manual_import.get(k) for k in ("area_path", "assigned_to", "state")})
        export = manual_import.get("existing_azure_export")
        import_plan = manual.build_plan(
            package, options, fresh_target=bool(manual_import.get("fresh_target")),
            existing=manual.read_azure_export(Path(export), migrate_export_key) if export else None,
            existing_source=Path(export).name if export else None, allow_create=bool(manual_import.get("allow_create")))
    target = target or {}
    state = migrate_integration_state(load_integration_state(run_dir))
    preview = preview_export(
        package, project=target.get("project"), plan=target.get("plan") or run["run_id"],
        suite=target.get("suite") or run["run_id"], mapping={"test_cases": state.get("test_cases", {})},
    )
    preview["operation"] = "LOCAL_PREVIEW_ONLY"
    destination = artifact_root_of(run_dir) / "output" / "azure"
    write_json(destination / "azure-export-package.json", package)
    write_json(destination / "azure-preview.json", preview)
    imported = manual.write_manual_import(package, destination / "manual-import", import_plan) if import_plan else None
    return {
        **({"manual_import": imported} if imported else {}),
        "package": str(destination / "azure-export-package.json"),
        "preview": str(destination / "azure-preview.json"),
        "chaos_runs": [c["chaos_run_id"] for c in package["chaos_runs"]],
        **package["diagnostics"],
        "create": len(preview["create"]), "update": len(preview["update"]),
        "unchanged": len(preview["unchanged"]), "skipped": len(preview["skipped"]),
        "conflicts": len(preview["conflicts"]), "live_azure_calls": 0,
    }


def add_manual_import_arguments(parser: Any) -> None:
    group = parser.add_argument_group("manual Azure import (local CSV files; never connects)")
    group.add_argument("--manual-import", action="store_true", help="also write CSV files for a manual Azure import")
    group.add_argument("--fresh-target", action="store_true", help="the Azure target is new and empty: create every case")
    group.add_argument("--existing-azure-export", type=Path,
                       help="CSV/XLSX exported from Azure Test Plans (with Tags): update those Test Cases by their IDs")
    group.add_argument("--allow-create", action="store_true",
                       help="with --existing-azure-export: also create cases that have no stable match")
    group.add_argument("--area-path", help="Azure Area Path of the Test Cases (required with --manual-import)")
    group.add_argument("--assigned-to", help="optional Azure user; left blank when omitted")
    group.add_argument("--state", help=f"Azure state for the rows (default {manual.DEFAULT_STATE})")


def manual_import_request(args: Any) -> dict[str, Any] | None:
    if not args.manual_import:
        if any((args.fresh_target, args.existing_azure_export, args.allow_create, args.area_path, args.assigned_to,
                args.state)):
            raise ValueError("--fresh-target, --existing-azure-export, --allow-create, --area-path, --assigned-to and "
                             "--state apply only with --manual-import")
        return None
    return {"fresh_target": args.fresh_target, "existing_azure_export": args.existing_azure_export,
            "allow_create": args.allow_create, "area_path": args.area_path, "assigned_to": args.assigned_to,
            "state": args.state}


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="/ftd-azure: local Azure DevOps input JSON from a finalized run.")
    parser.add_argument("--run", required=True)
    parser.add_argument("--output", default="json")
    parser.add_argument("--chaos-id", action="append", default=None, help="repeatable; omit for all finalized chaos runs")
    parser.add_argument("--canonical-only", action="store_true", help="include no chaos runs")
    parser.add_argument("--requirement-mapping", help="path to {identifier: {external_id}} JSON")
    parser.add_argument("--project")
    parser.add_argument("--plan")
    parser.add_argument("--suite")
    parser.add_argument("--question-details", action="store_true",
                        help="carry the full text of each case's Questions into the Azure description")
    parser.add_argument("--case-context", action="store_true",
                        help="carry each case's priority rationale and what is missing before execution "
                             "into the Azure description")
    parser.add_argument("--procedure-notes", action="store_true",
                        help="carry each case's procedure notes into their own Azure description section (PM-14)")
    parser.add_argument("--localized-context", action="store_true",
                        help="use the run language for Azure description labels (PM-27)")
    add_manual_import_arguments(parser)
    args = parser.parse_args(argv)
    try:
        result = convert_run(
            args.run, chaos_ids=[] if args.canonical_only else args.chaos_id, output=args.output,
            requirement_mapping=read_json(args.requirement_mapping) if args.requirement_mapping else None,
            target={"project": args.project, "plan": args.plan, "suite": args.suite},
            manual_import=manual_import_request(args), question_details=args.question_details,
            case_context=args.case_context, procedure_notes=args.procedure_notes,
            localized_context=args.localized_context,
        )
    except (ValueError, OSError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
