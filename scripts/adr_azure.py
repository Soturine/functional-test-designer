#!/usr/bin/env python3
"""FTD ADR and Azure DevOps: a LOCAL delta package, and an explicit, guarded ADR publication.

`/ftd --adr` only writes the local delta (`output/adr/<adr-id>/azure/`): the Test Cases whose
Azure definition must change — UPDATE of existing cases, CREATE of new ones — never the untouched
suite. An existing case keeps its export key (`canonical:TC-042`), so the publisher finds the same
Work Item; a case created by an ADR round gets `adr:TC-244`, stable across later rounds and free of
the transient round id. Work Item fields are the v2.4 fields (`FTD_METADATA_V1` untouched) plus one
additive, independently versioned `FTD_ADR_METADATA_V1` block.

`/ftd-azure-publish --prepare --adr <adr-id>` reuses the guarded publisher (read-only prepare,
target lock, revision conflicts, explicit approval, no delete) and adds ADR protections: the
Work Item must carry its ftd-key, and a semantic change to a Test Case that was executed — or
whose execution history cannot be read — is REVIEW_REQUIRED instead of UPDATE until the human
decides. Supersession is only a proposal. Execution runs, results, attachments and evidence are
never written: the remote write surface stays the four allowlisted Test Case / Suite operations.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from common import (artifact_root_of, file_digest, normalize_identifier, read_json, stable_digest,
                    variant_rows_by_case, write_json)
import azure_export
import pipeline
from integrations import azure_devops as ado

ADR_METADATA_VERSION = "FTD_ADR_METADATA_V1"
# Fields whose change alters what an execution observes; a change only elsewhere is not semantic.
SEMANTIC_FIELDS = {"title", "objective", "preconditions", "test_data", "steps", "postconditions", "cleanup",
                   "requirement_refs", "type", "primary_type", "test_basis", "failure_domain", "request_contract",
                   "execution_variants", "status"}
REVIEW_UPDATE_SAME = "UPDATE_SAME_TEST_CASE"
# ADR actions whose resulting definition is published; all but CREATE update the same Work Item.
PUBLISHED_ACTIONS = ("UPDATE", "CREATE", "CORRECT", "RETRACE")


def written_entries(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """Every case whose definition this round changes, in order: written entries, then each
    consolidation survivor that is not itself written (it gains the retired cases' references)."""
    entries = [e for e in analysis["test_cases"] if e["action"] in PUBLISHED_ACTIONS]
    listed = {e["id"] for e in analysis["test_cases"]}
    for entry in analysis["test_cases"]:
        if entry["action"] == "CONSOLIDATE" and entry["survivor"] not in listed:
            listed.add(entry["survivor"])
            entries.append({"id": entry["survivor"], "action": "ABSORB", "impact": "DIRECT",
                            "decisions": [d for e in analysis["test_cases"] if e.get("survivor") == entry["survivor"]
                                          for d in e["decisions"]]})
    return entries


def effective_canonical(run_dir: Path, document: dict[str, Any]) -> dict[str, Any]:
    """The effective suite in the canonical shape the organization builder reads (active cases)."""
    canonical = pipeline.read_canonical(Path(run_dir) / "canonical-suite.json")
    index = dict(canonical["index"], requirements=[*document["requirements"], *document["adr_requirements"]],
                 coverage_points=document["coverage_points"], scenarios=document["scenarios"])
    active = [c for c in document["cases"] if document["case_states"][c["id"]]["state"] == "ACTIVE"]
    return {**canonical, "index": index, "cases": active, "questions": {"questions": document["questions"]}}


def attach_variant_rows(run_dir: Path, records: list[dict[str, Any]]) -> None:
    """T04: the declared matrix rows of the canonical run reach every ADR record of a case they
    name, as the canonical export and the FTE handoff show them. Without this a round would drop
    the matrix section from a case's Azure description. Rows are never re-declared or expanded."""
    canonical = pipeline.read_canonical(Path(run_dir) / "canonical-suite.json")
    rows = variant_rows_by_case(canonical["index"].get("variant_matrices"))
    for record in records:
        if rows.get(record["local_id"]):
            record["variant_rows"] = rows[record["local_id"]]


def effective_suites(run_dir: Path, document: dict[str, Any]) -> list[dict[str, Any]]:
    """Suites of the effective organization, keyed by the stable export keys, in v2.4.2 display order."""
    organization = pipeline.organization_for_run(run_dir, effective_canonical(run_dir, document), chaos_runs=[])
    key_of = {cid: state["export_key"] for cid, state in document["case_states"].items()}
    suites = []
    for group in organization["groups"]:
        keys = [key_of[m["case"]] for m in group["members"] if m["origin"] == "CANONICAL"]
        suites.append({"suite_name": group["label"], "group": group["id"], "kind": group["kind"],
                       "suite_type": azure_export.SUITE_TYPES.get(group["kind"], "STATIC"),
                       "order_source": group["order_source"], "identifier": group.get("identifier"),
                       "test_case_refs": list(dict.fromkeys(keys))})
    return azure_export._display_ordered(suites)


def build_delta_package(run_dir: Path, document: dict[str, Any], analysis: dict[str, Any],
                        built: dict[str, Any]) -> dict[str, Any]:
    states = document["case_states"]
    history = document["case_history"]
    writes = written_entries(analysis)
    records = []
    for entry in writes:
        case = built["cases"][entry["id"]]
        record = azure_export._export_canonical_case(case)
        record["export_key"] = states[entry["id"]]["export_key"]
        last = history[entry["id"]][-1]
        record["adr"] = {
            "adr_run_id": document["adr_run_id"], "action": entry["action"], "impact": entry["impact"],
            "decision_refs": entry["decisions"], "previous_definition_digest": last["previous_definition_digest"],
            "effective_definition_digest": last["effective_definition_digest"],
            "supersedes": states[entry["id"]].get("supersedes"),
            "changed_fields": last["changed_fields"],
            "maintenance": lineage(entry, states),
            "semantic_change": entry["action"] != "CREATE" and bool(set(last["changed_fields"]) & SEMANTIC_FIELDS),
            "source_refs": [{"source": p["source"], "reference": p["reference"]}
                            for d in analysis["decisions"] if d["id"] in entry["decisions"] for p in d["provenance"]],
        }
        records.append(record)
    attach_variant_rows(run_dir, records)
    keys = {r["export_key"] for r in records}
    suites = [{**s, "test_case_refs": [k for k in s["test_case_refs"] if k in keys]} for s in effective_suites(run_dir, document)]
    suites = [s for s in suites if s["test_case_refs"]]
    proposals = [{"export_key": states[e["id"]]["export_key"], "local_id": e["id"],
                  "superseded_by": states[e["superseded_by"]]["export_key"], "decision_refs": e["decisions"],
                  "reason": e["reason"]} for e in analysis["test_cases"] if e["action"] == "SUPERSEDE"]
    consolidations = [{"export_key": states[e["id"]]["export_key"], "local_id": e["id"],
                       "consolidated_into": states[e["survivor"]]["export_key"], "decision_refs": e["decisions"],
                       "reason": e["reason"], "remote_action": "NONE_KEEP_HISTORY"}
                      for e in analysis["test_cases"] if e["action"] == "CONSOLIDATE"]
    active = sum(s["state"] == "ACTIVE" for s in states.values())
    return {
        "schema_version": "adr-1", "kind": "FTD_ADR_AZURE_DELTA",
        "source_run": {"run_id": Path(run_dir).name, "canonical_digest": document["parent"]["canonical_digest"]},
        "adr": {"adr_run_id": document["adr_run_id"], "effective_digest": document["effective_digest"],
                "previous_adr_id": document["previous_adr_id"], "lineage": document["lineage"]},
        "test_cases": records, "suites": suites, "supersede_proposals": proposals,
        "consolidation_proposals": consolidations,
        "diagnostics": {"create": sum(e["action"] == "CREATE" for e in writes),
                        "update": sum(e["action"] != "CREATE" for e in writes),
                        "consolidation_proposals": len(consolidations),
                        "supersede_proposals": len(proposals), "untouched": active - len(records),
                        "delete_operations": 0, "live_azure_calls": 0},
    }


def build_effective_package(run_dir: Path, document: dict[str, Any]) -> dict[str, Any]:
    """DF-14: the complete effective suite after a finalized round, for a first publication after
    several rounds (canonical A,B,C; round 1 changes A and adds D; round 2 changes B -> A', B', C, D).
    Every ACTIVE case travels at its current definition under its stable export key. A case no
    round touched keeps its canonical payload (no ADR block, the canonical synchronization hash);
    a changed or created case carries the ADR block of the round that last changed it — never of
    the latest round (DF-16). Retired cases are listed, not published and never deleted."""
    states, history = document["case_states"], document["case_history"]
    decisions = {d["id"]: d for d in document["decisions"]}
    records = []
    for case in document["cases"]:
        cid = case["id"]
        if states[cid]["state"] != "ACTIVE":
            continue
        record = azure_export._export_canonical_case(case)
        record["export_key"] = states[cid]["export_key"]
        changes = [h for h in history.get(cid, []) if h["action"] in {*PUBLISHED_ACTIONS, "ABSORB"}]
        if changes:
            last = changes[-1]
            record["adr"] = {
                "adr_run_id": last["adr_run_id"], "action": last["action"], "impact": last["impact"],
                "decision_refs": last["decisions"], "previous_definition_digest": last["previous_definition_digest"],
                "effective_definition_digest": last["effective_definition_digest"],
                "supersedes": states[cid].get("supersedes"), "changed_fields": last["changed_fields"],
                "maintenance": lineage({"id": cid, "action": last["action"]}, states),
                "semantic_change": any(h["action"] != "CREATE" and set(h["changed_fields"]) & SEMANTIC_FIELDS
                                       for h in changes),
                "source_refs": [{"source": p["source"], "reference": p["reference"]}
                                for d in last["decisions"] if d in decisions for p in decisions[d].get("provenance", [])],
            }
        records.append(record)
    attach_variant_rows(run_dir, records)
    retired = [{"export_key": state["export_key"], "local_id": cid, "state": state["state"],
                "remote_action": "NONE_KEEP_HISTORY"} for cid, state in states.items() if state["state"] != "ACTIVE"]
    return {
        "schema_version": "adr-1", "kind": "FTD_ADR_AZURE_EFFECTIVE",
        "source_run": {"run_id": Path(run_dir).name, "canonical_digest": document["parent"]["canonical_digest"]},
        "adr": {"adr_run_id": document["adr_run_id"], "effective_digest": document["effective_digest"],
                "previous_adr_id": document["previous_adr_id"], "lineage": document["lineage"]},
        "test_cases": records, "suites": effective_suites(run_dir, document), "supersede_proposals": [],
        "consolidation_proposals": [], "retired": retired,
        "diagnostics": {"active": len(records), "changed_by_rounds": sum("adr" in r for r in records),
                        "unchanged_canonical": sum("adr" not in r for r in records), "retired_not_published": len(retired),
                        "untouched": 0, "delete_operations": 0, "live_azure_calls": 0},
    }


def lineage(entry: dict[str, Any], states: dict[str, Any]) -> dict[str, Any]:
    """The lineage an executor needs to keep results attributable (FTE `plan-reexecution`):
    what kind of change this is, which export keys it supersedes or absorbed. Empty lists are
    omitted, so a plain UPDATE declares only its kind."""
    state = states[entry["id"]]
    record = {"change_kind": entry["action"],
              "supersedes": [states[state["supersedes"]]["export_key"]] if state.get("supersedes") else [],
              "retired_aliases": [alias["export_key"] for alias in state.get("aliases", [])]}
    return {key: value for key, value in record.items() if value}


def validate_delta(package: dict[str, Any], analysis: dict[str, Any]) -> list[str]:
    """The delta holds exactly the intended definitions: no unaffected case, no duplicate key."""
    intended = {e["id"] for e in written_entries(analysis)}
    present = [r["local_id"] for r in package["test_cases"]]
    errors = []
    if set(present) != intended or len(present) != len(set(present)):
        errors.append(f"the Azure ADR delta holds {sorted(present)} instead of exactly {sorted(intended)}")
    for record in package["test_cases"]:
        created = record["adr"]["action"] == "CREATE"
        expected = f"adr:{record['local_id']}" if created else None
        if created and record["export_key"] != expected:
            errors.append(f"{record['local_id']} must keep the stable key {expected}")
        if not created and not record["export_key"].startswith(("canonical:", "adr:")):
            errors.append(f"{record['local_id']} lost its existing export key")
        if document_round(record["export_key"]):
            errors.append(f"{record['export_key']} embeds an ADR round id")
    return errors


def document_round(key: str) -> bool:
    return any(part.startswith("adr-") for part in key.split(":"))


def adr_metadata(record: dict[str, Any]) -> dict[str, Any]:
    adr = record["adr"]
    return {"schema": ADR_METADATA_VERSION, "export_key": record["export_key"], "adr_run_id": adr["adr_run_id"],
            "action": adr["action"], "decision_refs": adr["decision_refs"],
            "previous_definition_digest": adr["previous_definition_digest"],
            "effective_definition_digest": adr["effective_definition_digest"], "supersedes": adr["supersedes"],
            "source_refs": adr["source_refs"]}


def adr_fields(record: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """The v2.4 Work Item fields plus one additive ADR block at the end of the description. A package
    finalized by v2.7.0+ also declares lineage inside FTD_METADATA_V1 (`maintenance`); a package
    finalized earlier has none, so its fields stay byte-identical."""
    if record["adr"].get("maintenance"):
        payload = {**payload, "maintenance": record["adr"]["maintenance"]}
    fields = ado.work_item_fields(payload, record["export_key"])
    block = ado.metadata_text(adr_metadata(record), payload)
    fields["System.Description"] += f"<h3>FTD ADR metadata</h3><pre>{ADR_METADATA_VERSION} {html.escape(block)}</pre>"
    return fields


def read_adr_metadata(description: str) -> dict[str, Any] | None:
    import re
    match = re.search(re.escape(ADR_METADATA_VERSION) + r"(.*?)</pre>", description or "", re.S)
    if not match:
        return None
    return json.loads(html.unescape(re.sub(r"<[^>]*>", "", match.group(1))).strip())


# --- explicit ADR publication ----------------------------------------------------------

def _package(run_dir: Path, adr_id: str) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    """The finalized round's delta, verified against the round manifest and the effective state."""
    import adr
    document = adr.load_effective(Path(run_dir), adr_id)
    manifest = adr.verify_round_manifest(adr._round_dir(Path(run_dir), adr_id))
    # the package of the root the run lives in now, not the absolute path recorded at finalize
    path = artifact_root_of(run_dir) / "output" / "adr" / adr_id / "azure" / "azure-adr-export-package.json"
    if not path.is_file() or file_digest(path) != manifest["outputs"]["azure/azure-adr-export-package.json"]["digest"]:
        raise ado.PublicationError("PACKAGE_CHANGED", "the ADR delta package changed since finalize; finalize a new ADR round")
    package = read_json(path)
    if package["adr"]["effective_digest"] != document["effective_digest"]:
        raise ado.PublicationError("PACKAGE_STALE", "the ADR delta does not match the round's effective state")
    return path, package, document


def attach_requirement_links(run_dir: Path, package: dict[str, Any]) -> dict[str, Any]:
    """Opt-in `--link-requirements` for an ADR selection (PM-06). Each selected case's own,
    effective `requirement_refs` are mapped through the requirement Work Items the user mapped in
    `/ftd-azure --requirement-mapping`; that mapping is accepted only from the package built from
    this run's current canonical suite. An identifier nobody mapped stays unlinked and is reported:
    a requirement Work Item is never guessed. The result travels inside the package, so the plan
    digest binds it and apply recomputes it."""
    import azure_publish
    path = azure_publish._package_path(run_dir)
    if not path.is_file():
        raise ado.PublicationError("REQUIREMENT_MAPPING_MISSING", "--link-requirements needs the requirement "
                                  "Work Items mapped by /ftd-azure (--requirement-mapping); run it first")
    canonical = read_json(path)
    if canonical.get("source_run", {}).get("run_id") != package["source_run"]["run_id"] or \
            canonical["source_run"].get("canonical_digest") != package["source_run"]["canonical_digest"]:
        raise ado.PublicationError("REQUIREMENT_MAPPING_STALE", "the /ftd-azure package holding the requirement "
                                  "mapping was not built from this run's canonical suite; run /ftd-azure again")
    mapped = {normalize_identifier(r["identifier"]): str(r["external_id"])
              for r in canonical.get("requirements", []) if r.get("identifier") and r.get("external_id")}
    if not mapped:
        raise ado.PublicationError("REQUIREMENT_MAPPING_MISSING", "no requirement Work Item is mapped in the "
                                  "/ftd-azure package; pass --requirement-mapping to /ftd-azure first")
    linked: dict[str, list[str]] = {}
    unmapped: set[str] = set()
    for record in package["test_cases"]:
        for ref in record.get("requirement_refs", []):
            identifier = normalize_identifier(ref)
            if identifier in mapped:
                linked.setdefault(identifier, []).append(record["export_key"])
            elif identifier:
                unmapped.add(str(ref))
    package["requirements"] = [{"identifier": identifier, "external_id": mapped[identifier],
                                "test_case_refs": sorted(set(keys))} for identifier, keys in sorted(linked.items())]
    package["diagnostics"]["unmapped_requirement_refs"] = sorted(unmapped)
    package.setdefault("options", {})["link_requirements"] = True
    return package


def _selected(run_dir: Path, adr_id: str, selection: str, *, case_context: bool = False,
              question_details: bool = False, link_requirements: bool = False,
              procedure_notes: bool = False, localized_context: bool = False
              ) -> tuple[Path, dict[str, Any], dict[str, Any], str]:
    """The verified package of a selection and its digest: the finalized delta file, or the
    effective package rebuilt from the verified effective state (never read from a file)."""
    path, package, document = _package(run_dir, adr_id)
    if selection == "effective":
        package = build_effective_package(run_dir, document)
    elif selection != "delta":
        raise ado.PublicationError("SELECTION_UNSUPPORTED", f"selection must be delta or effective, not {selection!r}")
    if case_context:
        azure_export.attach_case_context(package, document["cases"], document["findings"])
    if question_details:
        dispositions = document["question_dispositions"]
        open_questions = [q for q in document["questions"]
                          if not dispositions.get(q["id"])
                          or dispositions[q["id"]][-1]["disposition"] != "RESOLVED_BY_ADR"]
        azure_export.attach_question_details(package, open_questions, include_case_links=True)
    if procedure_notes:
        azure_export.attach_procedure_notes(package, document["cases"])
    if localized_context:
        azure_export.attach_context_locale(package, document.get("output_locale", "en"))
    if link_requirements:
        attach_requirement_links(run_dir, package)
    digest = stable_digest(package) if selection == "effective" or package.get("options") else file_digest(path)
    return path, package, document, digest


def _check_published_lineage(package: dict[str, Any], mapping: dict[str, Any], project_id: str) -> None:
    rounds = set(package["adr"]["lineage"])
    entries = mapping["test_cases"]
    newer = []
    for record in package["test_cases"]:
        key = record["export_key"]
        prior = entries.get(key, {})
        previous_round = prior.get("adr_run_id")
        if previous_round and previous_round not in rounds and prior.get("project_id") in (None, project_id):
            newer.append(key)
    if newer:
        raise ado.PublicationError("PUBLISHED_LINEAGE_MISMATCH", "use a finalized round that includes the already "
                                  f"published ADR definitions for {', '.join(newer)}")


def prepare_adr(run_dir: Path, adr_id: str, target: dict[str, Any], remote: Any, *,
                review_decisions: dict[str, str] | None = None, selection: str = "delta",
                layout: str = "grouped", case_context: bool = False, question_details: bool = False,
                link_requirements: bool = False, rename_suites: bool = False,
                rebase_unmanaged: bool = False, setup_step: bool = False, title_reason: bool = False,
                wrapped_metadata: bool = False,
                procedure_notes: bool = False, localized_context: bool = False) -> dict[str, Any]:
    """Read-only: plan the ADR delta, or the complete effective suite, against the explicit target.
    Zero remote writes. The v2.7.0 opt-ins of the canonical publisher (`link_requirements`,
    `rename_suites`, `rebase_unmanaged`) apply to an ADR selection too (PM-06): none is ignored."""
    import azure_publish
    run_dir = Path(run_dir).resolve()
    path, package, document, digest = _selected(run_dir, adr_id, selection, case_context=case_context,
                                                question_details=question_details,
                                                link_requirements=link_requirements, procedure_notes=procedure_notes,
                                                localized_context=localized_context)
    review_decisions = review_decisions or {}
    mapping = azure_export.migrate_integration_state(ado.load_integration_state(run_dir))
    by_key = {r["export_key"]: r for r in package["test_cases"]}
    source = {"run_id": run_dir.name, "run_dir": str(run_dir), "adr_run_id": adr_id, "selection": selection,
              "package_path": str(path) if selection == "delta" else None,
              "package_digest": digest, "canonical_digest": package["source_run"]["canonical_digest"],
              "effective_digest": document["effective_digest"]}
    if package.get("options"):
        source["options"] = package["options"]

    def emit(case: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any] | None:
        record = by_key[case["export_key"]]
        return adr_fields(record, payload) if "adr" in record else None
    plan = ado.build_publication_plan(package, mapping, remote, target, source, emit=emit, layout=layout,
                                      uncertain_keys=azure_publish.uncertain_creates(run_dir),
                                      link_requirements=link_requirements, rename_suites=rename_suites,
                                      rebase_unmanaged=rebase_unmanaged, setup_step=setup_step,
                                      title_reason=title_reason, wrapped_metadata=wrapped_metadata,
                                      output_locale=document.get("output_locale", "en"))
    reader = ado.ReadOnlyRemote(remote)
    project_id, plan_id = plan["target"]["project"]["id"], plan["target"]["plan"]["id"]
    _check_published_lineage(package, mapping, project_id)
    updates = [op for op in plan["operations"]["test_cases"] if op["action"] == "UPDATE"]
    current = reader.get_work_items(project_id, [int(op["work_item_id"]) for op in updates]) if updates else {}
    for op in updates:
        record = by_key[op["export_key"]]
        if "adr" not in record:  # an untouched canonical case: the canonical rules apply
            continue
        work_item = int(op["work_item_id"])
        tags = [t.strip() for t in str(current.get(work_item, {}).get("tags", "")).split(";")]
        if f"ftd-key:{op['export_key']}" not in tags:
            op.update(action="CONFLICT", reason="FTD_KEY_OWNERSHIP_MISMATCH")
            continue
        prior = mapping["test_cases"].get(op["export_key"], {})
        if prior.get("adr_run_id") == record["adr"]["adr_run_id"] and (
            prior.get("effective_definition_digest") == record["adr"]["effective_definition_digest"]
            or prior.get("effective_digest") == document["effective_digest"]
        ):
            continue  # The definition was already synchronized; only the publication representation changed.
        try:
            history = reader.test_case_history(project_id, plan_id, work_item)
            executed = "EXECUTED" if history.get("executed") else "NOT_EXECUTED"
        except Exception as exc:  # unavailable or not permitted: never assumed empty
            history, executed = {"error": type(exc).__name__}, "EXECUTION_HISTORY_UNKNOWN"
        op["execution_history"] = {**history, "status": executed}
        decided = review_decisions.get(record["local_id"]) == REVIEW_UPDATE_SAME
        if record["adr"]["semantic_change"] and executed != "NOT_EXECUTED" and not decided:
            op.update(action="REVIEW_REQUIRED",
                      reason="REVIEW_REQUIRED_EXECUTED_TC" if executed == "EXECUTED" else "EXECUTION_HISTORY_UNKNOWN",
                      options=["update the same Test Case for future executions (--review "
                               f"{record['local_id']}={REVIEW_UPDATE_SAME})",
                               "create a successor Test Case in a new ADR round and keep this one as historical"])
    publishable = {op["export_key"] for op in plan["operations"]["test_cases"] if op["action"] in {"CREATE", "UPDATE", "UNCHANGED"}}
    plan["operations"]["placements"] = [p for p in plan["operations"]["placements"] if p["export_key"] in publishable]
    # a case held for review or in conflict is not written, so neither is its link
    plan["operations"]["links"] = [link for link in plan["operations"]["links"] if link["export_key"] in publishable]
    plan["reconciliation"]["links"] = len(plan["operations"]["links"])
    if link_requirements:
        plan["reconciliation"]["unmapped_requirement_refs"] = package["diagnostics"]["unmapped_requirement_refs"]
    plan["operations"]["supersede_proposals"] = package["supersede_proposals"]
    actions = [op["action"] for op in plan["operations"]["test_cases"]]
    plan["summary"].update(
        create_test_cases=actions.count("CREATE"), update_test_cases=actions.count("UPDATE"),
        unchanged=actions.count("UNCHANGED"), review_required=actions.count("REVIEW_REQUIRED"),
        conflicts=actions.count("CONFLICT") + sum(s["action"] == "CONFLICT" for s in plan["operations"]["suites"]),
        supersede_proposals=len(package["supersede_proposals"]), untouched=package["diagnostics"]["untouched"],
        retired_not_published=len(package.get("retired", [])),
        add_suite_placements=len(plan["operations"]["placements"]), delete_operations=0,
        execution_evidence_writes=0, execution_evidence_deletes=0)
    plan["operation"] = "ADR_PUBLICATION_PLAN"
    destination = path.parent / "publication-plan.json"
    write_json(destination, ado.seal_plan(plan))
    return {"plan": str(destination), "summary": plan["summary"], "preview": preview(plan),
            "approval_phrase": ado.approval_phrase(plan), "remote_writes": 0}


def preview(plan: dict[str, Any]) -> str:
    s = plan["summary"]
    selection = plan["source"].get("selection", "delta")
    lines = ado.publication_preview(plan).splitlines()[:7] + [
        f"ADR round: {plan['source']['adr_run_id']} (effective {plan['source']['effective_digest'][:12]})", "",
        "ADR delta" if selection == "delta" else "Complete effective suite (every active case, current definitions)", f"CREATE                    {s['create_test_cases']}", f"UPDATE                    {s['update_test_cases']}",
        f"UNCHANGED                 {s['unchanged']}", f"REVIEW_REQUIRED           {s['review_required']}",
        f"CONFLICT                  {s['conflicts']}", f"SUPERSEDE_PROPOSAL        {s['supersede_proposals']}",
        f"DELETE                    {s['delete_operations']}", f"UNTOUCHED                 {s['untouched']}",
        *([f"RETIRED (kept remotely)   {s['retired_not_published']}"] if s.get("retired_not_published") else []), "",
        f"Execution evidence writes {s['execution_evidence_writes']}",
        f"Execution evidence deletes {s['execution_evidence_deletes']}"]
    # the same opt-in writes the canonical preview shows (links, renames, rebases, adoption...)
    lines += ado.reconciliation_lines(plan)
    unmapped = (plan.get("reconciliation") or {}).get("unmapped_requirement_refs")
    if unmapped:
        lines.append(f"Requirements not mapped (no link): {', '.join(unmapped)}")
    return "\n".join(lines)


def _annotator(package: dict[str, Any], plan: dict[str, Any]) -> Any:
    """Mark the mapping entries this ADR plan wrote with their lineage (one owner, used by apply
    and by journal recovery, PM-39)."""
    source = plan["source"]
    definitions = {r["export_key"]: r["adr"] for r in package["test_cases"] if "adr" in r}
    written = {op["export_key"]: op["content_hash"] for op in plan["operations"]["test_cases"]
               if op["action"] in {"CREATE", "UPDATE"}}

    def annotate(state: dict[str, Any]) -> None:
        for key, entry in state["test_cases"].items():
            if key in definitions and key in written and entry.get("content_hash") == written[key]:
                definition = definitions[key]
                entry.update(adr_run_id=definition["adr_run_id"], effective_digest=source["effective_digest"],
                             effective_definition_digest=definition["effective_definition_digest"])
    return annotate


def lineage_annotator(plan_path: Path) -> Any:
    """The ADR lineage annotator of a plan whose package is still the one it was prepared from."""
    import azure_publish
    plan = read_json(Path(plan_path))
    source = plan["source"]
    run_dir = azure_publish.run_of_plan(plan_path, source["run_id"])
    _, package, _, digest = _selected(run_dir, source["adr_run_id"], source.get("selection", "delta"),
                                      **source.get("options", {}))
    if digest != source["package_digest"]:
        raise ado.PublicationError("PACKAGE_CHANGED", "the ADR delta changed since prepare; recovery cannot prove lineage")
    return _annotator(package, plan)


def apply_adr(plan_path: Path, remote: Any, *, confirmation: str | None = None, approved: bool = False) -> dict[str, Any]:
    """Write the reviewed ADR plan after re-verifying package, effective state, canonical digest,
    target and remote revisions, and only with explicit approval. REVIEW_REQUIRED and supersede
    proposals are never written."""
    import adr
    import azure_publish
    plan = read_json(Path(plan_path))
    source = plan["source"]
    run_dir = azure_publish.run_of_plan(plan_path, source["run_id"])
    _, package, document, digest = _selected(run_dir, source["adr_run_id"], source.get("selection", "delta"),
                                             **source.get("options", {}))
    if digest != source["package_digest"]:
        raise ado.PublicationError("PACKAGE_CHANGED", "the ADR delta changed since prepare; prepare again")
    if document["effective_digest"] != source["effective_digest"] or \
            adr.verify_canonical(run_dir)["semantic_fingerprint"] != source["canonical_digest"]:
        raise ado.PublicationError("STATE_CHANGED", "the ADR effective state or canonical suite changed since prepare")
    mapping = azure_export.migrate_integration_state(ado.load_integration_state(run_dir))
    _check_published_lineage(package, mapping, plan["target"]["project"]["id"])
    operations = plan["operations"]["test_cases"]
    attempted = mapping["test_cases"].keys() | set(azure_publish.uncertain_creates(run_dir))
    if any(op["action"] == "CREATE" and op["export_key"] in attempted
           for op in operations):
        raise ado.PublicationError("REPREPARE_REQUIRED", "this ADR plan has a CREATE that was already attempted; "
                                  "prepare again to reconcile it by export key")
    annotate = _annotator(package, plan)

    def save(state: dict[str, Any]) -> None:
        annotate(state)
        ado.persist_integration_state(run_dir, state)
    checkpoint = azure_publish.persisting(run_dir, save)

    result = ado.apply_publication_plan(
        plan, remote, mapping, confirmation=confirmation, approved=approved,
        journal=azure_publish.journal_for(run_dir, file_digest(plan_path)), checkpoint=checkpoint,
        snapshot=azure_publish.snapshot_for(Path(plan_path)))
    if result["status"] == "APPLIED":
        ado.persist_integration_state(run_dir, result.pop("mapping"))
    record = {k: v for k, v in result.items() if k != "mapping"}
    write_json(Path(plan_path).with_name("publication-result.json"), {**record, "target": plan["target"]})
    return record


def local_preview(package: dict[str, Any]) -> dict[str, Any]:
    """What the delta would ask Azure for — computed locally, without any connection."""
    return {"operation": "LOCAL_ADR_DELTA_ONLY", "adr_run_id": package["adr"]["adr_run_id"],
            "create": [r["export_key"] for r in package["test_cases"] if r["adr"]["action"] == "CREATE"],
            "update": [r["export_key"] for r in package["test_cases"] if r["adr"]["action"] != "CREATE"],
            "consolidation_proposals": package.get("consolidation_proposals", []),
            "supersede_proposals": package["supersede_proposals"],
            "semantic_updates": [r["export_key"] for r in package["test_cases"] if r["adr"]["semantic_change"]],
            "untouched": package["diagnostics"]["untouched"], "delete_operations": 0, "live_azure_calls": 0,
            "digest": stable_digest(package)}
