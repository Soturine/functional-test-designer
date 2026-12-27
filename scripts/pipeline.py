#!/usr/bin/env python3
"""The official Functional Test Designer pipeline.

    selected sources -> SOURCE_SELECTION -> SEMANTIC_EXTRACTION        (runtime)
                     -> TEST_DESIGN -> EXPANSION -> PROCEDURES          (model stages)
                     -> VALIDATION -> RENDER -> PUBLICATION             (runtime)

The runtime owns scope, source reading, identifier indexing, ids, validation,
canonical state and publication. The model owns the QA reasoning: it receives a work
order after every stage and submits the next stage's output. A stage output is
validated against runtime-owned facts before it is recorded; it is never a trusted
precondition.

Integrity: every recorded stage appends a hash-chained manifest entry that also binds
the digests of the stage's stored payload and result. Canonical state is built only
from those recorded results, and public files are rendered only from canonical state.
Editing any stored stage file, skipping a stage or writing final outputs directly is
detected by `verify_manifest`.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402
    provenance as runtime_provenance,
    GENERATOR, RootError, StageError, artifact_root_of, content_tokens, copy_atomic, file_digest,
    normalize_identifier, now, read_json, stable_digest, write_json, write_text_atomic,
)
import design as design_stage  # noqa: E402
import design_packets  # noqa: E402
import expansion as expansion_stage  # noqa: E402
import instructions as instructions_stage  # noqa: E402
import execution_policy  # noqa: E402
import profiles as profiles_stage  # noqa: E402
import procedures as procedure_stage  # noqa: E402
import reading as reading_stage  # noqa: E402
import sources  # noqa: E402
import validation  # noqa: E402


SKILL_ROOT = Path(__file__).resolve().parents[1]
STAGES = (
    "SOURCE_SELECTION", "SEMANTIC_EXTRACTION", "TEST_DESIGN", "EXPANSION", "PROCEDURES",
    "VALIDATION", "RENDER", "PUBLICATION",
)
MODEL_STAGES = {"design": "TEST_DESIGN", "expansion": "EXPANSION", "procedures": "PROCEDURES"}
FOLLOWING = {"design": "expansion", "expansion": "procedures", "procedures": "finalize"}
PUBLIC_FORMATS = {"HTML", "JSON", "MARKDOWN", "DIAGNOSTICS", "OPERATIONAL", "REGISTER"}
DEFAULT_FORMATS = ("HTML", "JSON", "MARKDOWN")


class IntegrityError(ValueError):
    """The run cannot prove that the official pipeline produced its state."""


def _owned_run(run_dir: Path, root: Path | None = None) -> Path:
    """A run directory checked on its *unresolved* path (so a link inside the root is seen),
    optionally against the artifact root the user named; then resolved."""
    try:
        owner = artifact_root_of(run_dir)
    except RootError as exc:
        raise IntegrityError(str(exc)) from exc
    if root is not None and owner != Path(root).resolve():
        raise IntegrityError(f"the run {Path(run_dir).name} belongs to the artifact root {owner}, not to the "
                             f"requested {Path(root).resolve()}; pass one of them, not both")
    return Path(run_dir).resolve()


# --- run files ------------------------------------------------------------------------

def run_directory(artifact_root: Path, run_id: str) -> Path:
    if not run_id or any(part in run_id for part in ("/", "\\", "..")):
        raise ValueError("run_id must be a safe local identifier")
    return Path(artifact_root).resolve() / ".ftd" / "runs" / run_id


def _manifest(run_dir: Path) -> dict[str, Any]:
    return read_json(run_dir / "run-manifest.json")


def _state(run_dir: Path) -> dict[str, Any]:
    return read_json(run_dir / "run-state.json")


def _save_state(run_dir: Path, **changes: Any) -> dict[str, Any]:
    path = run_dir / "run-state.json"
    state = read_json(path) if path.is_file() else {}
    state.update(changes)
    state["updated_at"] = now()
    write_json(path, state)
    return state


def _record(run_dir: Path, stage: str, *, started_at: str, inputs: Any, outputs: Any,
            files: list[Path] | None = None) -> None:
    """Append one hash-chained stage record; stages can only be recorded in order."""
    path = run_dir / "run-manifest.json"
    manifest = read_json(path) if path.is_file() else {
        "manifest_version": "2", "generator": GENERATOR, "stages": [],
        "canonical": None, "publication": None,
    }
    position = len(manifest["stages"])
    expected = STAGES[position] if position < len(STAGES) else None
    if stage != expected:
        raise IntegrityError(f"stage {stage} cannot be recorded at position {position}; expected {expected}")
    previous = manifest["stages"][-1]["chain_digest"] if position else "GENESIS"
    record = {
        "stage": stage, "order": position + 1, "started_at": started_at, "finished_at": now(),
        "input_digest": stable_digest(inputs), "output_digest": stable_digest(outputs),
        "files": {item.name: file_digest(item) for item in files or []},
        "generator": GENERATOR, "previous_chain_digest": previous,
    }
    record["chain_digest"] = stable_digest(record)
    manifest["stages"].append(record)
    write_json(path, manifest)


def verify_manifest(path: Path, *, require_publication: bool = True) -> dict[str, Any]:
    """Prove stage order, chain integrity, stored stage files, canonical and publication."""
    path = Path(path)
    if path.is_dir():
        path = path / "run-manifest.json"
    manifest = read_json(path)
    run_dir = path.parent
    stages = manifest.get("stages", [])
    names = [item.get("stage") for item in stages]
    expected = list(STAGES if require_publication else STAGES[: len(names)])
    if names != expected:
        raise IntegrityError(f"official stage chain is incomplete or reordered: {names}")
    previous = "GENESIS"
    for record in stages:
        if record.get("previous_chain_digest") != previous:
            raise IntegrityError(f"broken manifest link before {record.get('stage')}")
        payload = {key: value for key, value in record.items() if key != "chain_digest"}
        if record.get("chain_digest") != stable_digest(payload):
            raise IntegrityError(f"stage record was modified: {record.get('stage')}")
        for name, digest in record.get("files", {}).items():
            stored = run_dir / "stages" / name
            if not stored.is_file() or file_digest(stored) != digest:
                raise IntegrityError(f"stored stage file {name} does not match the manifest")
        previous = record["chain_digest"]
    canonical = manifest.get("canonical")
    if require_publication or canonical is not None:
        if not isinstance(canonical, dict):
            raise IntegrityError("run manifest is not bound to canonical state")
        target = run_dir / canonical.get("file", "")
        if not target.is_file() or file_digest(target) != canonical.get("sha256"):
            raise IntegrityError("canonical state digest mismatch")
    if require_publication:
        publication = manifest.get("publication")
        if not isinstance(publication, dict) or not publication.get("files"):
            raise IntegrityError("run manifest has no publication proof")
        # The root the run lives in now, not the one recorded at publication: a copied root
        # proves its own files, never the ones of the tree it was copied from.
        root = artifact_root_of(run_dir)
        for item in publication["files"]:
            target = root / item["path"]
            if not target.is_file() or file_digest(target) != item["sha256"]:
                raise IntegrityError(f"published artifact digest mismatch: {item['path']}")
    return manifest


def _check_sources_unchanged(run: dict[str, Any], records: list[dict[str, Any]]) -> None:
    """Digest check once per stage (never per Test Case); contents are not reread."""
    workspace = Path(run["workspace"])
    for record in records:
        path = workspace / record["path"]
        if not path.is_file() or file_digest(path) != record["content_digest"]:
            raise IntegrityError(f"selected source changed after the run started: {record['path']}")


_FINGERPRINT_REASONS = {
    "corpus": "SOURCE_HASH_CHANGED", "roles": "SOURCE_ROLE_CHANGED",
    "selectors": "SELECTOR_STRUCTURE_CHANGED", "request": "REQUEST_CHANGED", "locale": "LOCALE_CHANGED",
}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def selection_fingerprint(
    records: list[dict[str, Any]], selectors: list[dict[str, Any]] | None,
    normalized_request: dict[str, Any] | None, locale: str | None,
) -> dict[str, Any]:
    """What a run means, beyond which bytes it read: the corpus (path + digest), each
    file's role, the selector structure (path, role, order, owned files), the semantic
    part of the normalized request (guidance, seeds, source order) and the requested
    locale. Presentation choices (formats, output directory, diagnostics) and reading
    preferences are deliberately excluded: they never change what a run means. A
    component that could not be known (None) is not compared."""
    components = {
        "corpus": _digest([(r["path"], r["content_digest"]) for r in records]),
        "roles": _digest([(r["path"], r["role"]) for r in records]),
        "selectors": _digest([(s["path"], s["role"], s["order"], s["files"]) for s in selectors]) if selectors else None,
        "request": _digest({k: normalized_request.get(k) for k in ("guidance", "seeds", "source_order")})
        if normalized_request is not None else None,
        "locale": locale or "INFERRED",
    }
    return {"digest": _digest(components), "components": components}


def _stored_fingerprint(run_dir: Path) -> dict[str, Any]:
    """The fingerprint of an existing run; runs written before it was stored are
    fingerprinted from their own persisted records, plan and normalized request."""
    run = read_json(run_dir / "run.json")
    if run.get("selection_fingerprint"):
        return run["selection_fingerprint"]
    records = read_json(run_dir / "sources.json")["records"]
    plan_path = run_dir / "reading" / "task-plan.json"
    selectors = read_json(plan_path).get("selectors") if plan_path.is_file() else None
    request_path = run_dir / "normalized-request.json"
    request = read_json(request_path) if request_path.is_file() else None
    fingerprint = selection_fingerprint(records, selectors, request, None)
    fingerprint["components"]["locale"] = None  # not recorded by older runs
    return fingerprint


def selection_changes(previous: dict[str, Any], current: dict[str, Any]) -> list[str]:
    before, after = previous.get("components", {}), current.get("components", {})
    return [reason for key, reason in _FINGERPRINT_REASONS.items()
            if before.get(key) is not None and after.get(key) is not None and before[key] != after[key]]


def _derivation(run_dir: Path, derive_from: str, fingerprint: dict[str, Any],
                profile: dict[str, Any]) -> dict[str, Any]:
    """T09: what a derived run reuses from its source run, refused unless only the profile differs."""
    source = run_dir.parent / str(derive_from)
    if str(derive_from) == run_dir.name or not (source / "run.json").is_file():
        raise IntegrityError(f"derive_from must name another existing run in {run_dir.parent}: {derive_from!r}")
    if _state(source).get("status") != "VALIDATED":
        raise IntegrityError(f"derive_from needs a VALIDATED run; {source.name} is {_state(source).get('status')}")
    verify_manifest(source / "run-manifest.json", require_publication=False)
    changes = selection_changes(_stored_fingerprint(source), fingerprint)
    if changes:
        raise IntegrityError(f"{source.name} differs in {', '.join(changes)}; a derived run changes only the profile "
                             "(start a new run for other changes)")
    previous = read_json(source / "run.json").get("profile")
    first, changed = profiles_stage.first_affected_stage(previous, profile)
    if first is None:
        raise IntegrityError(f"{source.name} already has this profile; nothing to derive")
    order = profiles_stage.MODEL_STAGE_ORDER
    return {"run_id": source.name, "canonical_digest": file_digest(source / "canonical-suite.json"),
            "profile": profiles_stage.effective(previous), "changed_axes": changed, "first_affected_stage": first,
            "reused_stages": list(order[:order.index(first)])}


def carry_derived_stages(run_dir: Path) -> dict[str, Any]:
    """Resubmit the source run's payloads for the stages a derivation reuses, through the same
    gates. A payload the new profile refuses stops the carry there and is reported, never forced."""
    run_dir = Path(run_dir).resolve()
    derivation = read_json(run_dir / "run.json").get("derived_from") or {}
    source = run_dir.parent / derivation.get("run_id", "")
    carried, stopped = [], None
    for stage in derivation.get("reused_stages", []):
        if _state(run_dir).get("next_stage") != stage:
            break
        try:
            submit_stage(run_dir, stage, read_json(source / "stages" / f"{stage}.payload.json"))
        except StageError as exc:
            stopped = {"stage": stage, "errors": list(exc.errors)[:20]}
            break
        carried.append(stage)
    return {"carried_stages": carried, **({"carry_stopped": stopped} if stopped else {}),
            "next_stage": _state(run_dir).get("next_stage"), "derived_from": derivation.get("run_id")}


def _load(run_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    run_dir = Path(run_dir).resolve()
    if not (run_dir / "run.json").is_file():
        raise IntegrityError(f"{run_dir} is not a pipeline run directory")
    return read_json(run_dir / "run.json"), read_json(run_dir / "sources.json")


def _result(run_dir: Path, stage: str) -> dict[str, Any]:
    return read_json(run_dir / "stages" / f"{stage}.result.json")


# --- start: scope lock and semantic extraction ---------------------------------------

def start_run(
    *, workspace: Path, sources_selected: list[dict[str, Any]], artifact_root: Path, run_id: str,
    locale: str | None = None, request_text: str = "", transcriptions: dict[str, Any] | None = None,
    id_pattern: str | None = None, allow_source_root: bool = False, formats: Any = None,
    diagnostics: bool = False, source_order: list[list[str]] | None = None,
    clarifications: list[dict[str, Any]] | None = None, reading: dict[str, Any] | None = None,
    normalized_request: dict[str, Any] | None = None, supersedes: str | None = None,
    profile: dict[str, Any] | None = None, stage_models: dict[str, str] | None = None,
    derive_from: str | None = None, adopt_interrupted: bool = False, packet_obligations: int | None = None,
) -> dict[str, Any]:
    """Lock scope, read sources, index authority and issue the design work order.

    Requested formats, the diagnostics option, an explicit source order and prior
    clarifications are run properties: the work orders carry them to the model and
    finalize applies the formats unless it is given others.

    `reading` states how the corpus should be read: {"strategy": "MULTI_AGENT_PER_SOURCE"
    (default) | "SEQUENTIAL" | "MULTI_AGENT_BATCHED", "worker_model": "haiku" | ...,
    "concurrency": int}. This runtime never spawns agents itself; it only plans the
    work deterministically (one task per eligible source by default) and records what
    was requested so the invoking agent can follow it. See reading.py.

    `normalized_request` is the host's semantic reading of the instructions file merged with
    explicit overrides (see instructions.py). It is persisted as normalized-request.json
    and its guidance/seeds reach every model work order — as guidance, never authority.

    `supersedes` names an earlier run in the same artifact root that this run explicitly
    revises. The relation is recorded on this run only; the earlier run is never modified.

    `derive_from` (T09) names a VALIDATED run of the same selection whose profile differs. The new
    run resubmits that run's payloads for the stages before the first one the profile change
    affects (each goes through the same gates again) and starts the model work there. The source
    run is never modified, and the lineage is recorded in run.json (`derived_from`).

    Resuming (an existing run id of the same selection, from this or an earlier FTD version) keeps
    every accepted stage; see `_resume`. `adopt_interrupted` (an id the caller minted, not one the
    user chose) resumes the one IN_PROGRESS run of the same selection in this artifact root instead
    of starting over, so a new session after an interruption continues the work.
    """
    began = now()
    # front T: a partial or preset profile is completed and validated before anything is written
    profile = profiles_stage.effective(profile)
    requested = _normalize_formats(formats, diagnostics)
    workspace = Path(workspace).resolve()
    root = sources.resolve_artifact_root(
        skill_root=SKILL_ROOT, source_root=workspace, artifact_root=Path(artifact_root),
        allow_source_root=allow_source_root,
    )
    run_dir = run_directory(root, run_id)
    if supersedes is not None:
        if supersedes == run_id or not (run_dir.parent / supersedes / "run.json").is_file():
            raise IntegrityError(f"supersedes must name another existing run in {run_dir.parent}: {supersedes!r}")
    selection = sources.assign_roles(workspace, sources_selected)
    selectors = {str(item.get("path", "")).strip() for item in sources_selected}
    for group in source_order or []:
        outside = [str(value) for value in group
                   if str(value) not in selectors and str(value) not in selection["roles"]]
        if outside:
            raise sources.ScopeError("source order names sources outside the selection: " + ", ".join(outside))
    transcripts = {str(key): Path(value) for key, value in (transcriptions or {}).items()}
    records, texts = sources.build_source_records(
        workspace, selection["roles"], transcripts, text_cache=root / ".ftd" / "text-cache",
    )
    ownership = sources.selector_ownership(workspace, sources_selected)
    fingerprint = selection_fingerprint(records, reading_stage.selector_view(records, ownership),
                                        normalized_request, locale)
    events = []
    if adopt_interrupted and derive_from is None and not (run_dir / "run.json").is_file():
        run_dir = _interrupted_run(run_dir, fingerprint) or run_dir
        run_id = run_dir.name
    if (run_dir / "run.json").is_file():
        # A run resumes only when it still means the same thing: same bytes, same roles,
        # same selector structure, same semantic request. Same (path, digest) alone is
        # not enough — the same file promoted to authority is a different run.
        changes = selection_changes(_stored_fingerprint(run_dir), fingerprint)
        state = _state(run_dir)
        if not changes:
            if (run_dir / "reading" / "task-plan.json").is_file():
                # Plans written before selector ownership existed are upgraded in place:
                # every recorded state and reader result is kept, nothing is re-read.
                reading_stage.attach_selectors(run_dir, records, ownership, strategy=(reading or {}).get("strategy"))
                if state.get("next_stage") == "reading":
                    # The current request's reading preferences win over the stored plan.
                    provenance = ((normalized_request or {}).get("effective") or {}).get("provenance")
                    task_plan = reading_stage.apply_preferences(run_dir, reading, provenance)
                    run = read_json(run_dir / "run.json")
                    run["reading"] = {k: task_plan.get(k) for k in ("strategy", "worker_model", "concurrency")}
                    write_json(run_dir / "run.json", run)
            if state.get("status") == "VALIDATED" and not (root / ".ftd" / CURRENT_RUN_FILE).is_file():
                # stopped between VALIDATED and the pointer: mark it only when no run is current yet
                _mark_current_run(run_dir, root, read_json(run_dir / "canonical-suite.json"))
            if state.get("status") == "IN_PROGRESS":
                resumed = _resume(run_dir, profile, stage_models, normalized_request, workspace=workspace, root=root)
                return {"run_dir": str(run_dir), "resumed": True, "state": _state(run_dir), "resume": resumed,
                        "work_order": str(run_dir / "work-order.json")}
            return {"run_dir": str(run_dir), "resumed": True, "state": state,
                    "work_order": str(run_dir / "work-order.json")}
        if state.get("status") in {"VALIDATED", "SUPERSEDED"}:
            raise IntegrityError(
                f"run {run_id} is frozen ({state['status']}) and its selection changed ({', '.join(changes)}); "
                "start a new run id — compatible file catalogs are reused, the frozen run stays evidence")
        # the interrupted work no longer means the same thing, but it is kept as evidence, never deleted
        archive = run_dir.parent.parent / "invalidated-runs" / f"{run_id}--{time.strftime('%Y%m%dT%H%M%S')}"
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(run_dir), str(archive))
        events.append({"event": "invalidated", "reason": changes[0], "reasons": changes,
                       "archived_as": archive.name})
    derivation = _derivation(run_dir, derive_from, fingerprint, profile) if derive_from is not None else None
    run_dir.mkdir(parents=True, exist_ok=True)
    # Authority without runtime text (awaiting its native transcription) has no text yet.
    authority_texts = [texts[r["path"]] for r in records if r["role"] == "FUNCTIONAL_AUTHORITY" and r["path"] in texts]
    locale_info = sources.infer_locale(locale, authority_texts, request_text)
    authority_index = sources.index_authority(records, texts, id_pattern)
    asset_warnings: list[str] = []
    test_assets = sources.discover_all_test_assets(records, texts, asset_warnings)
    text_dir = run_dir / "authority-text"
    for record in records:
        if record["role"] == "FUNCTIONAL_AUTHORITY" and record["path"] in texts:
            name = reading_stage.source_key(record["path"]) + ".txt"
            (text_dir / name).parent.mkdir(parents=True, exist_ok=True)
            (text_dir / name).write_text(texts[record["path"]], encoding="utf-8")
    # Every eligible source's text is snapshotted once, run-scoped, so later stages and
    # a post-suite Challenge can look up bounded evidence without rereading the corpus.
    evidence_dir = run_dir / "evidence" / "text"
    catalog = []
    for record in records:
        text = texts.get(record["path"])
        entry = {"path": record["path"], "role": record["role"], "status": record["status"],
                 "content_digest": record["content_digest"], "text_ref": None, "line_count": None}
        if text is not None:
            name = reading_stage.source_key(record["path"]) + ".txt"
            evidence_dir.mkdir(parents=True, exist_ok=True)
            (evidence_dir / name).write_text(text, encoding="utf-8")
            entry.update({"text_ref": f"text/{name}", "line_count": len(text.splitlines())})
        catalog.append(entry)
    write_json(run_dir / "evidence" / "source-catalog.json", {"sources": catalog})
    reading_request = dict(reading or {})
    reading_plan = reading_stage.plan(
        records, root, run_dir, selectors=ownership,
        strategy=reading_request.get("strategy"),
        worker_model=reading_request.get("worker_model"), concurrency=reading_request.get("concurrency"),
    )
    reading_states = reading_stage.summary(reading_plan)
    run = {
        "run_id": run_id, "generator": GENERATOR, "provenance": runtime_provenance(), "workspace": str(workspace),
        "artifact_root": str(root), "created_at": began, "request_text": request_text,
        "id_pattern": id_pattern, "formats": requested,
        "source_order": [list(map(str, group)) for group in source_order or []],
        "clarifications": [dict(item) for item in clarifications or []],
        "reading": {"strategy": reading_plan["strategy"], "worker_model": reading_plan["worker_model"],
                    "concurrency": reading_plan["concurrency"]},
        "selection_fingerprint": fingerprint,
        **({"supersedes": supersedes} if supersedes else {}),
        **({"derived_from": derivation} if derivation else {}),
        **({"packet_obligations": int(packet_obligations)} if packet_obligations else {}),
        # a run started before this field keeps its path-order packets, so its checked fragments stay valid
        "packet_order": design_packets.RELATIONS,
        # front T: recorded only when it is not the legacy default, so legacy runs stay byte-identical
        **({"profile": dict(profile)} if not profiles_stage.is_default(profile) else {}),
        # DGF-07: the model the user requested per stage, only when one was requested
        **({"stage_models": execution_policy.effective(stage_models)} if execution_policy.effective(stage_models) else {}),
        **locale_info,
    }
    write_json(run_dir / "run.json", run)
    if normalized_request is not None:
        write_json(run_dir / "normalized-request.json", normalized_request)
    elif (run_dir / "normalized-request.json").is_file():
        (run_dir / "normalized-request.json").unlink()
    write_json(run_dir / "sources.json", {
        "scope": {key: selection[key] for key in ("selected_scope_roots", "resolved_scope_paths")},
        "records": records, "authority_index": authority_index, "test_assets": test_assets,
        "test_asset_warnings": asset_warnings,
    })
    _record(run_dir, "SOURCE_SELECTION", started_at=began, inputs=sources_selected,
            outputs={"scope": selection["resolved_scope_paths"], "records": records},
            files=[])
    _record(run_dir, "SEMANTIC_EXTRACTION", started_at=began, inputs=[r["content_digest"] for r in records],
            outputs={"authority_index": authority_index, "test_assets": test_assets, **locale_info})
    if reading_states["PLANNED"] == 0:
        # Nothing left for readers (sequential, or every catalog reused): reconcile now.
        if reading_plan["strategy"] != "SEQUENTIAL" or reading_states["REUSED"]:
            _reconcile_and_bind(run_dir, root)
        first = "design"
    else:
        first = "reading"
    _save_state(run_dir, status="IN_PROGRESS", next_stage=first, events=events,
                rejections={}, stage_seconds={}, stage_started_at=now())
    order = _work_order(run_dir)
    carried = carry_derived_stages(run_dir) if derivation and first == "design" else {}
    return {"run_dir": str(run_dir), "resumed": False, "work_order": str(order), **locale_info,
            "authority_identifiers": len(authority_index), "test_assets": len(test_assets),
            "test_asset_warnings": asset_warnings,
            "reading_task_plan": str(run_dir / "reading" / "task-plan.json"), "reading": run["reading"],
            "reading_states": reading_states, "next_stage": first, **carried}


# --- reading: reader results and reconciliation ------------------------------------------

def _adopt_transcriptions(run_dir: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Make the native transcriptions of files without runtime text this run's snapshots, and
    re-index authority and test assets over them. Everything is computed (and can be refused)
    in memory first; files are written only once it all holds. The original is still the
    authority: the record keeps its digest, and says the text is an agent transcription."""
    run, state = _load(run_dir)
    records = [dict(record) for record in state["records"]]
    by_path = {record["path"]: record for record in records}
    catalog = read_json(run_dir / "evidence" / "source-catalog.json")
    entries = {entry["path"]: dict(entry) for entry in catalog["sources"]}
    texts = {path: (run_dir / "evidence" / entry["text_ref"]).read_text(encoding="utf-8")
             for path, entry in entries.items() if entry.get("text_ref")}
    adopted = []
    for item in items:
        record, text = by_path[item["path"]], item["text"]
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        role = item["reader"].get("role") or reading_stage.READER_ROLE
        record.update(status="TRANSCRIBED", snapshot="TRANSCRIPTION", transcription_digest=digest,
                      transcription_origin="NATIVE_READING",
                      reason=f"native {item['method']} transcription by {role}; the original stays the authority")
        texts[item["path"]] = text
        name = reading_stage.source_key(item["path"]) + ".txt"
        entries[item["path"]].update(status="TRANSCRIBED", text_ref=f"text/{name}", line_count=len(text.splitlines()))
        adopted.append({"path": item["path"], "transcription_digest": digest, "method": item["method"],
                        "reader_role": role, "reader_model": item["reader"].get("model"),
                        "lines": len(text.splitlines())})
    try:
        authority_index = sources.index_authority(records, texts, run.get("id_pattern"))
        warnings: list[str] = []
        test_assets = sources.discover_all_test_assets(records, texts, warnings)
    except sources.ScopeError as exc:
        raise StageError("reading", [f"native transcription cannot be indexed: {exc}"]) from exc
    for item in items:
        name = reading_stage.source_key(item["path"]) + ".txt"
        (run_dir / "evidence" / "text").mkdir(parents=True, exist_ok=True)
        (run_dir / "evidence" / "text" / name).write_text(item["text"], encoding="utf-8")
        if by_path[item["path"]]["role"] == "FUNCTIONAL_AUTHORITY":
            (run_dir / "authority-text").mkdir(parents=True, exist_ok=True)
            (run_dir / "authority-text" / name).write_text(item["text"], encoding="utf-8")
    write_json(run_dir / "evidence" / "source-catalog.json",
               {"sources": [entries[entry["path"]] for entry in catalog["sources"]]})
    write_json(run_dir / "sources.json", {**state, "records": records, "authority_index": authority_index,
                                          "test_assets": test_assets,
                                          "test_asset_warnings": [*state.get("test_asset_warnings", []), *warnings]})
    if run.get("locale_source") in {"USER_REQUEST", "FALLBACK_AMBIGUOUS"}:
        authority_texts = [texts[r["path"]] for r in records if r["role"] == "FUNCTIONAL_AUTHORITY" and r["path"] in texts]
        inferred = sources.infer_locale(None, authority_texts, run.get("request_text", ""))
        if inferred["locale_source"] == "FUNCTIONAL_AUTHORITY":
            write_json(run_dir / "run.json", {**run, **inferred})
    return adopted


def _index_visual_identifiers(run_dir: Path, reconciliation: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Official identifiers that functional authority defines only inside a table, figure, diagram
    or scan (its visual facts) join the authority index, so the normative ledger accounts for them
    like any text-defined identifier. The same definition rule and --id-pattern apply; nothing is
    inferred from domain words. An identifier already defined in text keeps its text definition;
    one defined visually by two different files is listed for the main model, never voted on."""
    run, state = _load(run_dir)
    index = list(state["authority_index"])
    known = {normalize_identifier(entry["identifier"]): entry for entry in index}
    added, conflicts = [], []
    for fact in reconciliation.get("authority_visual_facts") or []:
        for entry in sources.extract_identifiers(fact["text"], fact["file"], run.get("id_pattern")):
            key = normalize_identifier(entry["identifier"])
            if key in known:
                if known[key]["source"] != fact["file"] and known[key].get("visual_fact"):
                    conflicts.append({"identifier": entry["identifier"], "sources": [known[key]["source"], fact["file"]],
                                      "visual_facts": [known[key]["visual_fact"], fact["id"]]})
                continue
            item = {"identifier": entry["identifier"], "kind": entry["kind"], "title": entry["title"],
                    "source": fact["file"], "line": None, "locator": fact["locator"], "visual_fact": fact["id"],
                    "excerpt": fact["text"][:1200], "structural_items": 0}
            known[key] = item
            added.append(item)
    if added:
        write_json(run_dir / "sources.json", {**state, "authority_index": [*index, *added]})
    return added, conflicts


def _reconcile_and_bind(run_dir: Path, artifact_root: Path) -> dict[str, Any]:
    result = reading_stage.reconcile(run_dir, artifact_root, lambda items: _adopt_transcriptions(run_dir, items))
    visual_identifiers, visual_conflicts = _index_visual_identifiers(run_dir, result)
    if visual_identifiers:
        result["visual_identifiers"] = [{k: v for k, v in item.items() if k in {"identifier", "title", "source", "locator", "visual_fact"}}
                                        for item in visual_identifiers]
    if visual_conflicts:
        result["visual_identifier_conflicts"] = visual_conflicts
    if visual_identifiers or visual_conflicts:
        write_json(run_dir / "reading" / "reconciliation.json", result)
    # Bound into the TEST_DESIGN manifest record, so Design provably ran on this catalog.
    write_json(run_dir / "stages" / "reading.reconciliation.json", result)
    return result


def submit_reading(run_dir: Path, results: list[dict[str, Any]]) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    state = _state(run_dir)
    if state.get("next_stage") != "reading":
        raise IntegrityError(f"reader results are not expected now (next: {state.get('next_stage')})")
    outcome = reading_stage.submit(run_dir, results)
    return {**outcome, "next_stage": "reading",
            "reconcile": f"python scripts/pipeline.py reading-reconcile --run \"{run_dir}\""}


def reconcile_reading(run_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    run, _ = _load(run_dir)
    state = _state(run_dir)
    if state.get("next_stage") != "reading":
        raise IntegrityError(f"reading is not the next stage (next: {state.get('next_stage')})")
    result = _reconcile_and_bind(run_dir, artifact_root_of(run_dir))
    _save_state(run_dir, next_stage="design", stage_started_at=now())
    order = _work_order(run_dir)
    carried = carry_derived_stages(run_dir) if run.get("derived_from") else {}
    return {"reconciled": True, "next_stage": carried.get("next_stage", "design"), "work_order": str(order), **carried,
            "states": result["states"], "identifier_conflicts": len(result["identifier_conflicts"]),
            "worker_failures": len(result["worker_failures"])}


# --- model stages ------------------------------------------------------------------------

def _taken_keys(design: dict[str, Any]) -> set[str]:
    keys = {item["key"] for item in design["requirements"]}
    keys |= {item["key"] for item in design["claims"]} | {item["key"] for item in design["tests"]}
    keys |= {item["key"] for item in design["questions"]} | {item["key"] for item in design["findings"]}
    return keys


def _all_tests(run_dir: Path) -> list[dict[str, Any]]:
    tests = list(_result(run_dir, "design")["tests"])
    if (run_dir / "stages" / "expansion.result.json").is_file():
        tests += _result(run_dir, "expansion")["tests"]
    return tests


def _interrupted_run(run_dir: Path, fingerprint: dict[str, Any]) -> Path | None:
    """The one IN_PROGRESS run of this artifact root whose selection means the same thing. Several
    candidates are never chosen between by time or name: the caller must name one."""
    candidates = []
    for other in sorted(Path(run_dir).parent.glob("*/run.json")):
        folder = other.parent
        try:
            if _state(folder).get("status") == "IN_PROGRESS" and not selection_changes(_stored_fingerprint(folder),
                                                                                         fingerprint):
                candidates.append(folder)
        except (OSError, ValueError, KeyError):
            continue  # an unreadable run is never adopted
    if len(candidates) > 1:
        raise IntegrityError("several interrupted runs match this selection: "
                             + ", ".join(c.name for c in candidates) + "; resume one with --run-id")
    return candidates[0] if candidates else None


def _resume(run_dir: Path, profile: dict[str, Any], stage_models: dict[str, str] | None,
            normalized_request: dict[str, Any] | None, *, workspace: Path, root: Path) -> dict[str, Any]:
    """Continue an IN_PROGRESS run, possibly started by an earlier FTD version. Nothing accepted is
    redone: a submission cut between its manifest record and its state is completed from the
    recorded files; the stage models asked now apply to the remaining stages; a profile change is
    applied only when every stage it affects is still to come (else it is refused, never half
    applied); a project moved to another folder or machine is followed, since the caller already
    proved the same bytes and roles; the work order is rewritten by this runtime. The resume is
    recorded as an event."""
    run, state = read_json(run_dir / "run.json"), _state(run_dir)
    relocated = {key: str(value) for key, value in (("workspace", workspace), ("artifact_root", root))
                 if run.get(key) != str(value)}
    if relocated:
        run.update(relocated)
        write_json(run_dir / "run.json", run)
    completed = _complete_interrupted_submission(run_dir, state)
    state = _state(run_dir)
    pending = state.get("next_stage")
    changes: dict[str, Any] = {}
    stored = profiles_stage.effective(run.get("profile"))
    provenance = ((normalized_request or {}).get("effective") or {}).get("provenance") or {}
    asked = {axis: value for axis, value in profile.items()
             if value != stored[axis] and provenance.get(f"profile.{axis}", "EXPLICIT") != "DEFAULT"}
    if asked:
        wanted = {**stored, **asked}
        first, axes = profiles_stage.first_affected_stage(stored, wanted)
        order = profiles_stage.MODEL_STAGE_ORDER
        done = order if pending == "finalize" else order[:order.index(pending)] if pending in order else []
        if first in done:
            raise IntegrityError(
                f"run {run_dir.name} is in progress with profile {stored}; changing {', '.join(axes)} reaches the "
                f"{first} stage, which is already accepted. Finish this run and derive the new profile from it "
                "(--derive-from), or start a new run id. Nothing was changed")
        run["profile"] = wanted
        if profiles_stage.is_default(wanted):
            run.pop("profile")
        changes["profile_axes"] = axes
    models = execution_policy.effective(stage_models)
    if models and models != run.get("stage_models"):
        run["stage_models"] = models
        changes["stage_models"] = models
    if changes:
        write_json(run_dir / "run.json", run)
    event = {"event": "resumed", "at": now(), "runtime": GENERATOR, "started_by": run.get("generator"),
             "next_stage": pending, **({"completed_interrupted_submission": completed} if completed else {}),
             **({"relocated": sorted(relocated)} if relocated else {}),
             **changes}
    _save_state(run_dir, events=[*state.get("events", []), event])
    _work_order(run_dir)
    return event


def _complete_interrupted_submission(run_dir: Path, state: dict[str, Any]) -> str | None:
    """A submission recorded in the manifest whose state was never advanced (the process stopped in
    between) is completed, not redone: the manifest proves the stored stage files, and the stored
    result must be the recorded output."""
    stage = state.get("next_stage")
    manifest_path = run_dir / "run-manifest.json"
    if stage not in MODEL_STAGES or not manifest_path.is_file():
        return None
    records = read_json(manifest_path).get("stages", [])
    if not records or records[-1].get("stage") != MODEL_STAGES[stage]:
        return None
    verify_manifest(manifest_path, require_publication=False)
    result = read_json(run_dir / "stages" / f"{stage}.result.json")
    if stable_digest(result) != records[-1].get("output_digest"):
        raise IntegrityError(f"the recorded {stage} result does not match its manifest record; the run cannot be "
                             "resumed safely")
    seconds = state.get("stage_seconds", {})
    seconds.setdefault(stage, round(_epoch(records[-1]["finished_at"]) - _epoch(records[-1]["started_at"]), 3))
    _save_state(run_dir, next_stage=FOLLOWING[stage], stage_seconds=seconds, stage_started_at=now())
    return stage


def submit_stage(run_dir: Path, stage: str, payload: dict[str, Any], check: bool = False,
                 execution: dict[str, Any] | None = None, batch: list[str] | None = None) -> dict[str, Any]:
    """Validate one model stage against runtime-owned facts and record it. With `check` (DF-09
    preflight) the same validation runs and nothing is recorded: no stage file, no rejection
    count, no advance, so a batch can be checked before it is submitted.

    `batch` (with `check` only) lets one parallel worker preflight its own unit: a packet of a large
    portfolio (design, expansion) or, for procedures, the
    Test Cases of the named Scenario Families or ids are the whole scope, a procedure outside it is
    refused, and plan-wide fields (execution_plan, variant_matrices) stay with the central agent.
    It records nothing, not even a draft. The central agent still submits the merged stage whole."""
    run_dir = Path(run_dir).resolve()
    run, source_state = _load(run_dir)
    state = _state(run_dir)
    if stage not in MODEL_STAGES:
        raise ValueError(f"unknown model stage {stage!r}; expected one of {list(MODEL_STAGES)}")
    if batch is not None and not check:
        raise ValueError("a batch is only preflighted (check); the central agent submits the merged stage")
    if state.get("status") != "IN_PROGRESS" or state.get("next_stage") != stage:
        raise IntegrityError(f"stage {stage} is not the next stage (next: {state.get('next_stage')})")
    if not isinstance(payload, dict):
        raise ValueError("stage payload must be a JSON object")
    execution = execution_policy.check_execution(execution)
    verify_manifest(run_dir / "run-manifest.json", require_publication=False)
    _check_official_stage_files(run_dir)
    _check_sources_unchanged(run, source_state["records"])
    if not check:
        _save_state(run_dir, integrity_checks=state.get("integrity_checks", 0) + 1)
    records = source_state["records"]
    workspace = Path(run["workspace"])
    texts = _authority_texts(run_dir, records)
    base = {"locale": run["output_locale"], "source_records": records,
            "authority_index": source_state["authority_index"], "authority_texts": list(texts.values()),
            "profile": run.get("profile")}
    evidence_dir = run_dir / "evidence"
    catalog = {entry["path"]: entry for entry in read_json(evidence_dir / "source-catalog.json")["sources"]}
    line_sources = {str(ref.get("source", "")) for ref in sources.walk_refs(payload) if ref.get("line_start") is not None}
    range_paths = {path: evidence_dir / catalog[path]["text_ref"] for path in line_sources
                   if path not in texts and catalog.get(path, {}).get("text_ref")}
    range_snapshots = set(range_paths.values())
    snapshots: dict[Path, str] = {}

    def snapshot_text(path: Path) -> str:
        if path not in range_snapshots:
            return path.read_text(encoding="utf-8")
        if path not in snapshots:
            snapshots[path] = path.read_text(encoding="utf-8")
        return snapshots[path]

    try:
        if stage == "design":
            reconciled = run_dir / "stages" / "reading.reconciliation.json"
            if reconciled.is_file():
                base["authority_visual_facts"] = read_json(reconciled).get("authority_visual_facts") or []
            packet = None
            if batch is not None:
                packet = _design_packet(run_dir, run, source_state, texts, batch)
                own = set(packet["sources"])
                base["obligations"] = packet["scope"]["obligations"]
                base["authority_visual_facts"] = [f for f in base.get("authority_visual_facts", []) if f.get("file") in own]
            result = design_stage.validate_design(payload, base)
            for number, test in enumerate(result["tests"], 1):
                test["id"] = f"TC-{number:03d}"
        elif stage == "expansion":
            design = _result(run_dir, "design")
            asset_sources = {asset["source"] for asset in source_state["test_assets"]}
            asset_texts = {
                source: snapshot_text(evidence_dir / catalog[source]["text_ref"])
                for source in asset_sources if catalog.get(source, {}).get("text_ref")}
            normalized_path = run_dir / "normalized-request.json"
            guidance = (instructions_stage.guidance_items(read_json(normalized_path))
                        if normalized_path.is_file() else [])
            context = {**base, "design": design, "taken_keys": _taken_keys(design),
                       "test_assets": source_state["test_assets"], "asset_texts": asset_texts,
                       "guidance_items": guidance}
            if batch is not None:
                packet = _expansion_packet(run_dir, run, source_state, texts, design, batch, payload)
                context |= {"test_assets": [], "guidance_items": [], "journey_index": packet["scope"]["use_cases"]}
            result = expansion_stage.validate_expansion(payload, context)
            offset = len(design["tests"])
            for number, test in enumerate(result["tests"], offset + 1):
                test["id"] = f"TC-{number:03d}"
        else:
            design, expanded = _result(run_dir, "design"), _result(run_dir, "expansion")
            tests = [*design["tests"], *expanded["tests"]]
            questions = [*design["questions"], *expanded["questions"]]
            if batch is not None:
                tests = _batch_scope(tests, batch, payload)
            snapshot_paths = sorted((evidence_dir / "text").glob("*.txt"))
            result = procedure_stage.validate_procedures(payload, {
                **base, "tests": tests, "question_keys": [q["key"] for q in questions],
                "source_tokens": procedure_stage.source_vocabulary(
                    snapshot_text(path) for path in snapshot_paths),
                "blocking_by_test": _blocking_by_test(tests, questions),
                "blocking_questions": {q["key"] for q in questions if q["blocking"]},
            })
        # Line ranges are checked against each cited source's own run snapshot (implementation,
        # context and test evidence included), not only against functional authority.
        ref_texts = {source: snapshot_text(path) for source, path in range_paths.items()}
        ref_errors, checked = sources.check_source_refs(workspace, records, {**ref_texts, **texts}, [payload])
        if ref_errors:
            raise StageError(stage, ref_errors)
    except StageError:
        if batch is None:
            _write_draft(run_dir, stage, payload)  # EFF-C04: the next attempt may send only repaired items
        if check:
            raise
        rejections = state.get("rejections", {})
        rejections[stage] = rejections.get(stage, 0) + 1
        _save_state(run_dir, rejections=rejections)
        raise
    result["evidence_references_checked"] = checked
    if check and stage in {"design", "expansion"} and batch is not None:
        # A packet fragment that passed is kept with what it was checked against, so a resumed or
        # repeated session reuses it and redoes only the packets still missing or made stale.
        write_json(_fragment_path(run_dir, packet["packet"], stage), {
            "packet": packet["packet"], "input_digest": packet["input_digest"], "runtime": GENERATOR,
            "checked_at": now(), "obligations": packet["obligations"], "payload": payload})
    if check:
        if batch is None:  # a worker's batch never replaces the stage draft the central agent patches
            _write_draft(run_dir, stage, payload)
        return {"stage": stage, "recorded": False, "valid": True, "warnings": result.get("warnings", []),
                **({"batch": sorted(batch)} if batch is not None else {})}
    draft_path(run_dir, stage).unlink(missing_ok=True)
    stages_dir = run_dir / "stages"
    payload_path, result_path = stages_dir / f"{stage}.payload.json", stages_dir / f"{stage}.result.json"
    write_json(payload_path, payload)
    write_json(result_path, result)
    started = state.get("stage_started_at") or now()
    bound = [payload_path, result_path]
    reconciliation = stages_dir / "reading.reconciliation.json"
    if stage == "design" and reconciliation.is_file():
        bound.append(reconciliation)
    _record(run_dir, MODEL_STAGES[stage], started_at=started, inputs=payload, outputs=result,
            files=bound)
    following = FOLLOWING[stage]
    seconds = state.get("stage_seconds", {})
    seconds[stage] = round(time.time() - _epoch(started), 3)
    executed = state.get("stage_execution", {})
    if execution:  # DGF-10: what the host reports actually ran this stage, next to what was requested
        executed[stage] = {**execution, "requested": run.get("stage_models", {}).get(stage, execution_policy.INHERIT)}
    _save_state(run_dir, next_stage=following, stage_seconds=seconds, stage_started_at=now(),
                **({"stage_execution": executed} if executed else {}))
    order = _work_order(run_dir)
    return {"stage": stage, "recorded": True, "next_stage": following, "work_order": str(order),
            "warnings": result.get("warnings", [])}


# EFF-C04 (targeted repair): a refused or checked payload is kept as a draft outside the run, never
# as stage state. A patch then carries only the repaired items, merged by identity, and the whole
# merged payload goes through every gate of the stage again, so nothing is accepted piecemeal.
ITEM_IDENTITY = ("key", "test", "id")


def _authority_texts(run_dir: Path, records: list[dict[str, Any]]) -> dict[str, str]:
    texts = {}
    for record in records:
        name = reading_stage.source_key(record["path"]) + ".txt"
        if record["role"] == "FUNCTIONAL_AUTHORITY" and (run_dir / "authority-text" / name).is_file():
            texts[record["path"]] = (run_dir / "authority-text" / name).read_text(encoding="utf-8")
    return texts


def _fragment_path(run_dir: Path, packet: str, stage: str = "design") -> Path:
    return draft_path(run_dir, stage).parent / f"{stage}-packets" / f"{packet}.json"


def _fragment_state(run_dir: Path, packet: str, stage: str, digest: str) -> str:
    fragment = _fragment_path(run_dir, packet, stage)
    if not fragment.is_file():
        return "PENDING"
    return "VALID" if read_json(fragment).get("input_digest") == digest else "STALE"


def run_packets(run_dir: Path, run: dict[str, Any], source_state: dict[str, Any],
                texts: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The packets of this run, always partitioned the way the run started."""
    bound = int(run.get("packet_obligations") or design_packets.MAX_PACKET_OBLIGATIONS)
    index = source_state["authority_index"]
    if run.get("packet_order") != design_packets.RELATIONS or len(index) <= bound:
        return design_packets.plan(index, bound)
    return design_packets.plan(index, bound, texts if texts is not None else _authority_texts(run_dir, source_state["records"]))


def design_packet_states(run_dir: Path, run: dict[str, Any] | None = None, source_state: dict[str, Any] | None = None,
                         texts: dict[str, str] | None = None, only: set[str] | None = None) -> list[dict[str, Any]]:
    """The run's design packets, each with its scope, input digest and fragment state:
    VALID (a checked fragment against these exact inputs), STALE (checked against other inputs)
    or PENDING. No packets for a run whose obligations fit one Design context."""
    run_dir = Path(run_dir).resolve()
    if run is None or source_state is None:
        run, source_state = _load(run_dir)
    index = source_state["authority_index"]
    texts = texts if texts is not None else _authority_texts(run_dir, source_state["records"])
    packets = run_packets(run_dir, run, source_state, texts)
    if not packets:
        return []
    # Only what reaches Design invalidates a fragment: granularity, and the hybrid rule (MIXED with a
    # consolidating granularity). A modality or design-scope change keeps every checked packet.
    effective = profiles_stage.effective(run.get("profile"))
    design_profile = {"granularity": effective["granularity"],
                      "hybrid": profiles_stage.consolidates(effective) and effective["modality"] == "MIXED"}
    out = []
    for packet in packets:
        if only is not None and packet["packet"] not in only:
            continue
        scope = design_packets.scope(packet["sources"], index, texts, source_state["records"])
        digest = design_packets.input_digest(scope, texts, design_profile)
        out.append({**packet, "scope": scope, "input_digest": digest,
                    "fragment": _fragment_state(run_dir, packet["packet"], "design", digest)})
    return out


def expansion_packet_states(run_dir: Path, run: dict[str, Any], source_state: dict[str, Any], design: dict[str, Any],
                            texts: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The second pass over the run's packets, against the frozen Design. Each worker evaluates every
    dimension for its own Test Cases. No packets when Design had none."""
    texts = texts if texts is not None else _authority_texts(run_dir, source_state["records"])
    index = source_state["authority_index"]
    packets = run_packets(run_dir, run, source_state, texts)
    if not packets:
        return []
    references = {p["packet"]: design_packets.scope(p["sources"], index, texts, source_state["records"])["references"]
                  for p in packets}
    scopes = design_packets.expansion_scopes(packets, index, design, references)
    profile = profiles_stage.effective(run.get("profile"))
    out = []
    for packet in packets:
        scope = scopes[packet["packet"]]
        digest = stable_digest({"scope": scope, "profile": {k: profile[k] for k in ("granularity", "design_scope")},
                                "texts": {s: stable_digest(texts.get(s, "")) for s in packet["sources"]}})
        out.append({**packet, "scope": scope, "input_digest": digest,
                    "fragment": _fragment_state(run_dir, packet["packet"], "expansion", digest)})
    return out


def _expansion_packet(run_dir: Path, run: dict[str, Any], source_state: dict[str, Any], texts: dict[str, str],
                      design: dict[str, Any], batch: list[str], payload: dict[str, Any]) -> dict[str, Any]:
    states = expansion_packet_states(run_dir, run, source_state, design, texts)
    names = [str(b).strip() for b in batch if str(b).strip()]
    if len(names) != 1:
        raise ValueError("an expansion batch is exactly one packet of the work order's expansion_packets")
    packet = design_packets.find(states, names)[0]
    errors = [f"{key} is suite-wide: the central agent adds it to the merged stage, not a packet"
              for key in ("test_assets", "guidance_dispositions") if payload.get(key)]
    own = {c["key"] for c in packet["scope"]["claims"]}
    for record in payload.get("dimensions", []) or []:
        for candidate in record.get("candidates", []) or []:
            anchors = (candidate.get("test") or {}).get("anchors") or []
            if anchors and not own & set(map(str, anchors)):
                errors.append(f"candidate {candidate.get('key')!r} is anchored outside packet {packet['packet']}")
    if errors:
        raise StageError("expansion", errors)
    return packet


def _design_packet(run_dir: Path, run: dict[str, Any], source_state: dict[str, Any], texts: dict[str, str],
                   batch: list[str]) -> dict[str, Any]:
    names = [str(b).strip() for b in batch if str(b).strip()]
    if len(names) != 1:
        raise ValueError("a design batch is exactly one packet of the work order's design_packets")
    design_packets.find(run_packets(run_dir, run, source_state, texts), names)  # unknown name: refused
    return design_packet_states(run_dir, run, source_state, texts, only=set(names))[0]


def merge_expansion_packets(run_dir: Path, out: Path) -> dict[str, Any]:
    """Join the VALID expansion fragments: one evaluation per dimension, every candidate kept."""
    run_dir = Path(run_dir).resolve()
    if _state(run_dir).get("next_stage") != "expansion":
        raise IntegrityError("expansion packets are merged only while expansion is the next stage")
    run, source_state = _load(run_dir)
    states = expansion_packet_states(run_dir, run, source_state, _result(run_dir, "design"))
    if not states:
        raise ValueError("this run has no expansion packets: its Design fits one context")
    valid = [s["packet"] for s in states if s["fragment"] == "VALID"]
    write_json(out, expansion_stage.merge_fragments(
        [(name, read_json(_fragment_path(run_dir, name, "expansion"))["payload"]) for name in valid]))
    return {"merged": valid, "file": str(out),
            "stale": [s["packet"] for s in states if s["fragment"] == "STALE"],
            "pending": [s["packet"] for s in states if s["fragment"] == "PENDING"],
            "next": "remove what two packets both propose, add what only the whole suite shows (rules shared between "
                    "packets, journeys across features, test_assets, guidance_dispositions), then submit expansion whole"}


def merge_design_packets(run_dir: Path, out: Path) -> dict[str, Any]:
    """Join the VALID packet fragments into one Design payload for the central agent, who resolves
    what spans packets and submits the stage whole. Stale and missing packets are listed, never
    filled in."""
    run_dir = Path(run_dir).resolve()
    if _state(run_dir).get("next_stage") != "design":
        raise IntegrityError("design packets are merged only while design is the next stage")
    states = design_packet_states(run_dir)
    if not states:
        raise ValueError("this run has no design packets: its obligations fit one Design context")
    valid = [s for s in states if s["fragment"] == "VALID"]
    payload = merge_payloads([read_json(_fragment_path(run_dir, s["packet"]))["payload"] for s in valid])
    write_json(out, payload)
    return {"merged": [s["packet"] for s in valid], "file": str(out),
            "stale": [s["packet"] for s in states if s["fragment"] == "STALE"],
            "pending": [s["packet"] for s in states if s["fragment"] == "PENDING"],
            "next": "resolve what spans packets (shared rules, conflicts, duplicates), then submit design whole"
                    " (--file the merged payload; --patch fixes only what the gates name)"}


def draft_path(run_dir: Path, stage: str) -> Path:
    run_dir = Path(run_dir).resolve()
    return run_dir.parent.parent / "drafts" / run_dir.name / f"{stage}.json"


def _write_draft(run_dir: Path, stage: str, payload: dict[str, Any]) -> None:
    write_json(draft_path(run_dir, stage), payload)


def _identity(item: Any) -> str | None:
    if isinstance(item, dict):
        for field in ITEM_IDENTITY:
            if isinstance(item.get(field), str) and item[field].strip():
                return f"{field}:{item[field].strip()}"
    return None


def patch_payload(draft: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """The draft with the patch applied: an item of a list replaces the draft item with the same
    identity (its `key`, `test` or `id`) or is appended; `remove: {field: [identity values]}`
    drops items; a list without identities and any other value replace the draft's."""
    merged = {key: (list(value) if isinstance(value, list) else value) for key, value in draft.items()}
    removals = patch.get("remove") or {}
    if not isinstance(removals, dict):
        raise ValueError("patch remove must be an object {field: [identity, ...]}")
    for field, values in removals.items():
        drop = {str(v) for v in values or []}
        if field not in merged or not isinstance(merged[field], list):
            raise ValueError(f"patch removes from {field!r}, which the draft has no list for")
        found = {i.split(":", 1)[1] for i in map(_identity, merged[field]) if i}
        if drop - found:
            raise ValueError(f"patch removes {sorted(drop - found)} from {field!r}, which the draft does not hold")
        merged[field] = [item for item in merged[field] if (_identity(item) or ":").split(":", 1)[1] not in drop]
    for field, value in patch.items():
        if field == "remove":
            continue
        current = merged.get(field)
        if isinstance(value, list) and isinstance(current, list) and value and all(_identity(v) for v in value):
            position = {_identity(item): n for n, item in enumerate(current) if _identity(item)}
            for item in value:
                if _identity(item) in position:
                    current[position[_identity(item)]] = item
                else:
                    current.append(item)
        else:
            merged[field] = value
    return merged


def items_named(payload: dict[str, Any], errors: list[str]) -> dict[str, list[str]]:
    """A repair hint, not a verdict: each payload item whose identity appears in an error, with
    those errors. The whole stage is still validated again after any patch."""
    named: dict[str, list[str]] = {}
    for value in payload.values():
        for item in value if isinstance(value, list) else []:
            ident = _identity(item)
            if not ident:
                continue
            word = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(ident.split(':', 1)[1])}(?![A-Za-z0-9_-])")
            hits = [e for e in errors if word.search(e)]
            if hits:
                named[ident.split(":", 1)[1]] = hits
    return named


def _batch_scope(tests: list[dict[str, Any]], batch: list[str], payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The Test Cases one procedures worker owns: named by Scenario Family, id or key."""
    wanted = {str(b).strip() for b in batch if str(b).strip()}
    scope = [t for t in tests if wanted & {t.get("family"), t["id"], t["key"]}]
    known = {v for t in tests for v in (t.get("family"), t["id"], t["key"]) if v}
    errors = [f"batch names unknown Scenario Family or Test Case {name!r}" for name in sorted(wanted - known)]
    if not wanted:
        errors.append("batch names no Scenario Family or Test Case")
    refs = {v for t in scope for v in (t["id"], t["key"])}
    errors += [f"batch procedure for {item.get('test')!r} is outside this batch"
               for item in payload.get("procedures", []) or [] if str(item.get("test", "")).strip() not in refs]
    errors += [f"{key} is plan-wide: the central agent adds it to the merged stage, not a batch"
               for key in ("execution_plan", "variant_matrices") if key in payload]
    if errors:
        raise StageError("procedures", errors)
    return scope


def merge_payloads(payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine batch files of one stage: list fields concatenate in the given order."""
    merged: dict[str, Any] = {}
    for payload in payloads:
        for key, value in payload.items():
            if isinstance(value, list):
                merged.setdefault(key, []).extend(value)
            elif (isinstance(value, dict) and isinstance(merged.get(key), dict)
                  and all(isinstance(v, list) for v in (*value.values(), *merged[key].values()))):
                merged[key] = design_packets.merge_domain_models([merged[key], value])  # e.g. domain_model
            elif key in merged and merged[key] != value:
                raise ValueError(f"batch files disagree on {key!r}")
            else:
                merged[key] = value
    return merged


def _epoch(stamp: str) -> float:
    from datetime import datetime
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def _blocking_by_test(tests: list[dict[str, Any]], questions: list[dict[str, Any]]) -> dict[str, bool]:
    blocking = {q["key"] for q in questions if q["blocking"]}
    by_key = {t["key"]: t["id"] for t in tests}
    result: dict[str, bool] = {}
    for test in tests:
        if blocking & set(test.get("question_keys", [])):
            result[test["id"]] = True
    for question in questions:
        if question["blocking"]:
            for ref in question["tests"]:
                result[by_key.get(ref, ref)] = True
    return result


# --- finalize: canonical state, validation, publication ---------------------------------

def _clean_refs(refs: list[dict[str, Any]]) -> list[dict[str, str]]:
    unique: list[dict[str, str]] = []
    for ref in refs:
        item = {"source": str(ref["source"]), "reference": str(ref["reference"])}
        if item not in unique:
            unique.append(item)
    return unique


def build_canonical(run_dir: Path, baseline_comparison: dict[str, Any] | None = None) -> dict[str, Any]:
    """Assemble the public suite exclusively from recorded stage results."""
    run, source_state = _load(run_dir)
    design, expanded = _result(run_dir, "design"), _result(run_dir, "expansion")
    procedure_result = _result(run_dir, "procedures")
    procedures = procedure_result["procedures"]
    tests = [*design["tests"], *expanded["tests"]]
    problems = design_stage.baseline_preserved(design["baseline"], tests)
    if problems:
        raise IntegrityError("normative baseline changed: " + "; ".join(problems))
    by_key = {test["key"]: test for test in tests}
    requirements = design["requirements"]
    req_by_key = {item["key"]: item for item in requirements}
    questions_raw = [*design["questions"], *expanded["questions"]]
    findings_raw = [*design["findings"], *expanded["findings"]]
    question_id = {q["key"]: f"Q-{n:03d}" for n, q in enumerate(questions_raw, 1)}
    finding_id = {f["key"]: f"FND-{n:03d}" for n, f in enumerate(findings_raw, 1)}

    # Claims -> clauses -> coverage points; every claim keeps one explicit destination.
    clauses, points, cp_of_claim = [], [], {}
    for claim in design["claims"]:
        clause_id = claim["id"].replace("CLAIM", "CLAUSE")
        clause = {
            "id": clause_id, "requirement_ref": claim["requirement_ref"], "normalized_claim": claim["text"],
            "authority": "FUNCTIONAL_AUTHORITY", "source_refs": _clean_refs(claim["source_refs"]),
        }
        cp_id = f"CP-{len(points) + 1:03d}"
        point = {
            "id": cp_id, "requirement_ref": claim["requirement_ref"], "statement": claim["text"],
            "clause_refs": [clause_id], "source_refs": clause["source_refs"],
        }
        if claim["destination"] == "TEST":
            clause.update(destination_type="COVERAGE_POINT", destination_id=cp_id)
            point.update(disposition="TEST_CASE", target_refs=[])
            cp_of_claim[claim["id"]] = cp_id
        elif claim["destination"] == "QUESTION":
            clause.update(destination_type="QUESTION", destination_id=question_id[claim["question"]])
            point.update(disposition="QUESTION", target_refs=[question_id[claim["question"]]])
        elif claim["destination"] == "NOT_TESTABLE":
            clause.update(destination_type="NOT_TESTABLE", destination_id=None, reason=claim["reason"])
            point.update(disposition="OUT_OF_SCOPE", target_refs=[], reason=claim["reason"])
        else:
            clause.update(destination_type="FINDING", destination_id=finding_id[claim["finding"]])
            point = None
        clauses.append(clause)
        if point:
            points.append(point)
    points_by_id = {point["id"]: point for point in points}
    for test in tests:
        if test["basis"] == "E2E":
            test["composes"] = [by_key[key]["id"] for key in test.get("composes_keys", [])]
        test["cp_refs"] = list(dict.fromkeys(cp_of_claim[c] for c in test["claims"] if c in cp_of_claim))
        for cp in test["cp_refs"]:
            points_by_id[cp]["target_refs"].append(test["id"])
    families = design_stage.build_families(tests)
    family_of = {tc: family["id"] for family in families for tc in family["test_case_refs"]}
    merge = design_stage.merge_candidates(tests)

    # Questions and findings link both ways with the Test Cases they affect.
    question_links = {key: set() for key in question_id}
    finding_links = {key: set() for key in finding_id}
    for test in tests:
        for key in test.get("question_keys", []):
            question_links[key].add(test["id"])
        for key in test.get("finding_keys", []):
            finding_links[key].add(test["id"])
        for unknown in procedures[test["id"]]["unknowns"]:
            if unknown["question"]:
                question_links[unknown["question"]].add(test["id"])
    for question in questions_raw:
        for ref in question["tests"]:
            if ref in by_key:
                question_links[question["key"]].add(by_key[ref]["id"])
    for finding in findings_raw:
        for ref in finding["tests"]:
            if ref in by_key:
                finding_links[finding["key"]].add(by_key[ref]["id"])
    claim_requirements = {}
    for claim in design["claims"]:
        if claim["question"]:
            claim_requirements.setdefault(claim["question"], set()).add(claim["requirement_ref"])
    questions = []
    for question in questions_raw:
        refs = {req_by_key[key]["id"] for key in question["requirements"]} | claim_requirements.get(question["key"], set())
        default_refs = req_by_key[question["requirements"][0]]["source_refs"]
        questions.append({
            "id": question_id[question["key"]], "related_test_cases": sorted(question_links[question["key"]]),
            "requirement_refs": sorted(refs), "source_refs": _clean_refs(question["source_refs"] or default_refs),
            "question": question["question"], "reason": question["reason"], "blocking": question["blocking"],
            "impact": question["impact"],
        })
    findings = [{
        "id": finding_id[f["key"]], "type": f["type"], "statement": f["statement"],
        "requirement_refs": sorted(req_by_key[key]["id"] for key in f["requirements"]),
        "source_refs": _clean_refs(f["source_refs"]), "related_test_cases": sorted(finding_links[f["key"]]),
        "coverage_disposition": f["coverage_disposition"],
        "question_refs": sorted(question_id[key] for key in f.get("question_keys", [])),
    } for f in findings_raw]
    questions_by_case: dict[str, list[str]] = {}
    for question in questions:
        for tc in question["related_test_cases"]:
            questions_by_case.setdefault(tc, []).append(question["id"])
    findings_by_case: dict[str, list[str]] = {}
    for finding in findings:
        for tc in finding["related_test_cases"]:
            findings_by_case.setdefault(tc, []).append(finding["id"])

    identifier_titles = {normalize_identifier(e["identifier"]): e["identifier"] for e in source_state["authority_index"]}
    cases = []
    for test in tests:
        procedure = procedures[test["id"]]
        case = {
            "schema_version": "2.2", "id": test["id"], "title": test["title"], "status": procedure["status"],
            "priority": test["priority"], "type": test["primary_type"], "objective": test["objective"],
            "requirement_refs": test["requirement_refs"], "scenario_refs": [family_of[test["id"]]],
            "coverage_point_refs": test["cp_refs"],
            "source_refs": _clean_refs(test["source_refs"] + procedure.get("evidence_refs", [])),
            "preconditions": procedure["preconditions"], "test_data": procedure["test_data"],
            "steps": procedure["steps"], "postconditions": procedure["postconditions"],
            "cleanup": procedure["cleanup"],
            "state_contract": procedure_stage.state_contract(procedure["cleanup"], procedure.get("restoration")),
            **({"restoration": procedure["restoration"]} if procedure.get("restoration") else {}),
            "tags": [identifier_titles.get(i, i) for i in test["identifiers"]],
            "notes": procedure["notes"] + [f"{u['kind']}: {u['detail']}" for u in procedure["unknowns"]],
            "test_basis": test["basis"], "primary_type": test["primary_type"], "secondary_tags": [],
            "execution_status": procedure["status"],
            "question_refs": sorted(questions_by_case.get(test["id"], [])),
            "finding_refs": sorted(findings_by_case.get(test["id"], [])),
            "composes": test.get("composes", []),
            "automation_candidate": procedure["automation_suitability"] in {"HIGH", "MEDIUM"},
            "automation_layer": procedure["automation_layer"],
            "automation_tool_hint": procedure["automation_tool_hint"],
            "deterministic": test["basis"] != "EXPLORATORY",
            "priority_reason": test["priority_reason"],
            "automation_suitability": procedure["automation_suitability"],
            "automation_readiness": procedure["automation_readiness"],
            "readiness_blockers": procedure["readiness_blockers"],
            "failure_domain": test["failure_domain"],
            "source_identifiers": [identifier_titles.get(i, i) for i in test["identifiers"]],
        }
        if procedure.get("execution_variants"):  # PM-38: a blocking question key becomes its id
            case["execution_variants"] = [
                {**v, "oracle": {**v["oracle"], "question": question_id.get(v["oracle"]["question"], v["oracle"]["question"])}}
                if (v.get("oracle") or {}).get("question") else v for v in procedure["execution_variants"]]
        if procedure.get("request_contract"):
            case["request_contract"] = procedure["request_contract"]
        if test.get("dimension"):
            case["expansion_dimension"] = test["dimension"]
        if test.get("pattern") or test.get("surface"):
            case["expansion_checklist_item"] = test.get("pattern") or test.get("surface")
        if procedure["single_step_reason"]:
            case["single_step_reason"] = procedure["single_step_reason"]
        if test.get("consolidation"):  # front T: one execution, one verdict per check, on its own step
            ids = dict(zip(test.get("claim_keys") or [], test["claims"]))
            case["consolidation"] = {**test["consolidation"], "checks": [
                {**check, "claim_id": ids.get(check["claim"], check["claim"]),
                 "step_refs": [procedure.get("claim_steps", {}).get(ids.get(check["claim"], check["claim"]),
                                                                    procedure["oracle_step"])]}
                for check in test["consolidation"]["checks"]]}
        if test["basis"] == "ACCEPTANCE":
            if len(test["claims"]) > 1 and not test.get("consolidation"):
                case["atomicity_exception"] = {
                    "reason": "INDIVISIBLE_CONTRACT", "shared_failure_domain": test["indivisible_contract"],
                    "claim_ids": test["claims"],
                }
            case["claim_exercise_map"] = [{
                "claim_id": claim_id, "coverage_point_id": cp_of_claim[claim_id], "test_case_id": test["id"],
                "step_refs": [procedure.get("claim_steps", {}).get(claim_id, procedure["oracle_step"])],
                "assertion_refs": ["expected"],
                "primary_type": test["primary_type"],
            } for claim_id in test["claims"]]
        if test["basis"] == "E2E":
            case["e2e_stage_map"] = [{
                "atomic_test_ref": by_key[stage["test"]]["id"] if stage["test"] in by_key else stage["test"],
                "trigger": stage["trigger"], "assertion_refs": [stage["observation"]],
            } for stage in test["stages"]]
        cases.append(case)

    statuses = {case["id"]: case["status"] for case in cases}
    ledger_errors: list[str] = []
    ledger = design_stage.identifier_ledger(
        source_state["authority_index"], design["claims"], tests, design["dispositions"],
        ledger_errors, statuses=statuses,
    )
    if ledger_errors:
        raise IntegrityError("identifier accounting changed after design: " + "; ".join(ledger_errors))
    claim_req = {claim["id"]: claim["requirement_ref"] for claim in design["claims"]}
    for entry in ledger:
        entry["requirement_refs"] = sorted({claim_req[c] for c in entry["claim_refs"]})
        entry["question_refs"] = [question_id[key] for key in entry["question_refs"] if key in question_id]
        entry["test_refs"] = sorted(set(entry["test_refs"]))

    cp_requirements = {point["requirement_ref"] for point in points}
    public_requirements = [{
        "id": item["id"], "statement": item["statement"],
        "status": item["status"] if item["id"] in cp_requirements else "NEEDS_CLARIFICATION",
        "source_refs": _clean_refs(item["source_refs"]), "source_identifier": item["source_identifier"],
        "source_title": item["source_title"], "source_statement": item["source_statement"], "kind": item["kind"],
    } for item in requirements]
    exercised = {claim for test in tests for claim in test["claims"]}
    gaps = validation.gap_metrics(ledger, design["claims"], exercised,
                                  expanded["test_asset_challenge"], questions, cases)
    reconciliation_path = run_dir / "stages" / "reading.reconciliation.json"
    reconciliation = read_json(reconciliation_path) if reconciliation_path.is_file() else {}
    readings = {}
    if reconciliation.get("reading_policy") and (run_dir / "reading" / "source-catalog.json").is_file():
        for entry in read_json(run_dir / "reading" / "source-catalog.json")["sources"]:
            declared = entry.get("reading") or {}
            readings[entry["path"]] = {"status": entry.get("reading_status")} | {
                key: declared[key] for key in ("method", "completeness", "limitations") if declared.get(key)} | (
                {"reader_role": entry["reader"]["role"]} if (entry.get("reader") or {}).get("role") else {})
    partial = reconciliation.get("partial_authority_readings") or []
    if partial:
        # A partially read authority source limits any claim of complete coverage.
        gaps["partially_read_authority_sources"] = len(partial)
    summary = expanded["dimension_summary"]
    evidence = {
        "SCOPE_VALID": f"{len(source_state['records'])} physical source record(s); roles and digests locked at start.",
        "SOURCE_COVERAGE_VALID": f"{len(ledger)} authority identifier(s), all dispositioned: "
        + ", ".join(f"{k}={v}" for k, v in _count(e["disposition"] for e in ledger).items()),
        "NORMATIVE_BASELINE_VALID": f"{design['baseline']['count']} atomic Acceptance Test Case(s) frozen and unchanged.",
        "ADDITIVE_EXPANSION_VALID": f"{sum(item['evaluated'] for item in summary)}/{len(summary)} dimensions evaluated, "
        f"{sum(item['candidates_considered'] for item in summary)} candidate(s), "
        f"{len(expanded['test_asset_challenge'])} test asset behavior(s) challenged.",
        "PROCEDURE_QUALITY_VALID": f"{len(procedures)} procedure(s) validated in {run['output_locale']}.",
        "EVIDENCE_AND_REFERENCE_VALID": "Every evidence reference is inside the selected scope; Questions/Findings link back.",
        "PIPELINE_INTEGRITY_VALID": "Manifest hash chain verified through PROCEDURES before canonical assembly.",
        "PUBLICATION_VALID": "Canonical state validated against the public schemas before rendering.",
    }
    index = {
        "schema_version": "2.2", "generated_at": now(), "output_locale": run["output_locale"],
        "locale_source": run["locale_source"],
        "sources": [{key: record[key] for key in ("path", "role", "status", "reason", "content_digest")}
                    | {"authority": {"NORMATIVE": "NORMATIVE_PRIMARY", "IMPLEMENTATION": "IMPLEMENTATION",
                                     "SUPPORTING": "SUPPORTING", "QA_ASSET": "QA_ASSET"}[record["authority"]]}
                    | ({"reading": readings[record["path"]]} if record["path"] in readings else {})
                    for record in source_state["records"]],
        "requirements": public_requirements, "normative_clauses": clauses, "findings": findings,
        "coverage_points": points, "scenarios": families,
        **({"execution_plan": procedure_result["execution_plan"]} if procedure_result.get("execution_plan") else {}),
        **({"variant_matrices": procedure_result["variant_matrices"]} if procedure_result.get("variant_matrices") else {}),
        "test_cases": [{
            "id": case["id"], "title": case["title"], "status": case["status"],
            "requirement_refs": case["requirement_refs"], "scenario_refs": case["scenario_refs"],
            "coverage_point_refs": case["coverage_point_refs"], "file": f"test-cases/{case['id']}.json",
            "markdown_file": f"test-cases-md/{case['id']}.md",
            **{field: case[field] for field in ("test_basis", "primary_type", "execution_status", "question_refs",
                                                "finding_refs", "composes", "automation_candidate")},
        } for case in cases],
        "merge_candidates": merge["candidates"], "quality_gates": validation.build_gates(evidence),
        "identifier_dispositions": ledger, "expansion_summary": summary, "gap_metrics": gaps,
        "baseline_comparison": baseline_comparison or {"status": "NOT_APPLIED"},
    }
    key_to_id = {test["key"]: test["id"] for test in tests}
    if expanded.get("guidance_dispositions"):
        index["guidance_dispositions"] = [{
            "item": entry["item"], "text": entry["text"], "disposition": entry["disposition"],
            "test_refs": [key_to_id[key] for key in entry["test_keys"] if key in key_to_id],
            "question_ref": question_id.get(entry["question"]) if entry["question"] else None,
            "reason": entry["reason"]} for entry in expanded["guidance_dispositions"]]
    diagnostics = {
        "domain_model": design["domain_model"], "expansion_candidates": expanded["candidates"],
        "checklists": expanded["checklists"], "journeys": expanded["journeys"],
        "test_asset_challenge": expanded["test_asset_challenge"],
        "merge_detector": {k: v for k, v in merge.items() if k != "candidates"},
        "warnings": [*design["warnings"], *expanded.get("warnings", []), *_result(run_dir, "procedures")["warnings"]],
    }
    if reconciliation.get("reading_policy"):
        diagnostics["source_reading"] = {
            "reading_policy": reconciliation["reading_policy"], "reading_status": reconciliation.get("reading_status", {}),
            "native_transcriptions": reconciliation.get("native_transcriptions", []),
            "partial_authority_readings": partial,
            "authority_visual_facts": [{**fact, "disposition": design.get("visual_fact_dispositions", {}).get(fact["id"])}
                                       for fact in reconciliation.get("authority_visual_facts", [])],
        }
        diagnostics["warnings"] += [f"AUTHORITY_PARTIALLY_READ: {item['path']} - " + "; ".join(item["limitations"])
                                    for item in partial]
    return {"index": index, "questions": {"schema_version": "2.2", "questions": questions},
            "cases": cases, "diagnostics": diagnostics}


# --- publication organization: placements and execution views, never clones -------------
#
# A Test Case keeps one identity; *where* it is shown is derived publication metadata.
# Every projection (HTML, machine-readable JSON, Azure suites) reads this one model.

ORGANIZATION_LABELS = {
    "pt": {"TRANSVERSAL": "Regras de negócio transversais", "E2E": "Casos de uso ponta a ponta (E2E)",
           "LOAD_CONCURRENCY": "Carga e concorrência", "PHYSICAL_DEVICE": "Físicos / dispositivos",
           "CHAOS_RESILIENCE": "Chaos / resiliência", "MANUAL_FIELD": "Manual / campo"},
    "es": {"TRANSVERSAL": "Reglas de negocio transversales", "E2E": "Casos de uso de extremo a extremo (E2E)",
           "LOAD_CONCURRENCY": "Carga y concurrencia", "PHYSICAL_DEVICE": "Físicos / dispositivos",
           "CHAOS_RESILIENCE": "Caos / resiliencia", "MANUAL_FIELD": "Manual / campo"},
    "en": {"TRANSVERSAL": "Cross-cutting business rules", "E2E": "End-to-end use cases (E2E)",
           "LOAD_CONCURRENCY": "Load and concurrency", "PHYSICAL_DEVICE": "Physical / devices",
           "CHAOS_RESILIENCE": "Chaos / resilience", "MANUAL_FIELD": "Manual / field"},
}
EXECUTION_VIEWS = ("E2E", "LOAD_CONCURRENCY", "PHYSICAL_DEVICE", "CHAOS_RESILIENCE", "MANUAL_FIELD")
# Canonical signals per execution view (primary types and automation layers the suite already records).
_VIEW_TYPES = {"LOAD_CONCURRENCY": {"PERFORMANCE", "CONCURRENCY", "RACE_CONDITION"},
               "PHYSICAL_DEVICE": {"HARDWARE_INTEGRATION", "FIELD"},
               "CHAOS_RESILIENCE": {"CHAOS", "RECOVERY", "RESILIENCE"}}
# Post-suite execution tags per view; a case may carry any well-formed tag, these are the recognized ones.
_VIEW_TAGS = {"LOAD_CONCURRENCY": {"LOAD", "PERFORMANCE", "CONCURRENCY"},
              "PHYSICAL_DEVICE": {"PHYSICAL_DEVICE", "HARDWARE", "DEVICE"},
              "CHAOS_RESILIENCE": {"CHAOS_RECOVERY", "CHAOS", "RESILIENCE"},
              "MANUAL_FIELD": {"MANUAL", "FIELD", "MANUAL_FIELD"}}
_STEP_LINE = re.compile(r"^\s*(\d{1,2})[.)]\s+(\S.*)$")


def _use_case_flows(authority_index: list[dict[str, Any]], authority_texts: dict[str, str]) -> dict[str, Any]:
    """Main-flow steps of every documented use case and the use case each alternative or
    exception flow belongs to, read from the authority's own structure: a use case's
    section runs to the next use case (or higher-level identifier); numbered lines before
    its first alternative flow are the main flow; flows defined inside the section are its
    alternatives."""
    # Flow steps are read from text lines; an identifier located in a figure has none.
    ordered = sorted((item for item in authority_index if item.get("line")),
                     key=lambda item: (item.get("source", ""), item.get("line") or 0))
    flows: dict[str, Any] = {}
    for position, item in enumerate(ordered):
        if sources.identifier_kind(item["identifier"]) != "USE_CASE" or not item.get("line"):
            continue
        end, alternatives = None, []
        for later in ordered[position + 1:]:
            if later.get("source") != item.get("source"):
                break
            kind = sources.identifier_kind(later["identifier"])
            if kind in {"ALTERNATIVE_FLOW", "EXCEPTION_FLOW"}:
                alternatives.append(later)
                continue
            end = later.get("line")
            break
        lines = (authority_texts.get(item.get("source", "")) or "").splitlines()
        stop = (alternatives[0]["line"] if alternatives else end or len(lines) + 1) - 1
        steps = [match.group(2) for line in lines[item["line"]:stop] if (match := _STEP_LINE.match(line))]
        flows[normalize_identifier(item["identifier"])] = {
            "identifier": item["identifier"], "steps": steps,
            "alternatives": {normalize_identifier(alt["identifier"]): alt.get("excerpt") or alt.get("title") or ""
                             for alt in alternatives},
        }
    return flows


def _best_step(text: str, steps: list[str], minimum: float = 0.25) -> int | None:
    """The main-flow step a text is about: TF-IDF cosine over the flow's own steps, so
    words every step uses decide nothing. None when no step is a confident match."""
    import math

    def stems(value: str) -> set[str]:
        # A light prefix stem lets inflections meet ("bloquear"/"bloqueia", "confirm"/"confirmed").
        return {token[:5] if len(token) > 5 else token for token in content_tokens(value)}

    step_tokens = [stems(step) for step in steps]
    frequency = Counter(token for tokens in step_tokens for token in tokens)
    weight = {token: math.log((len(steps) + 1) / (count + 1)) + 1 for token, count in frequency.items()}
    words = stems(text)
    best, best_score = None, 0.0
    for index, tokens in enumerate(step_tokens):
        norm = math.sqrt(sum(weight[t] ** 2 for t in tokens)) or 1.0
        score = sum(weight[t] ** 2 for t in tokens & words) / norm / (math.sqrt(sum(weight[t] ** 2 for t in words & set(weight))) or 1.0)
        if score > best_score:
            best, best_score = index, score
    return best if best_score >= minimum else None


def _case_text(case: dict[str, Any]) -> str:
    return " ".join([case.get("title", ""), case.get("objective", "")])


def build_organization(
    canonical: dict[str, Any], *, authority_index: list[dict[str, Any]], authority_texts: dict[str, str],
    chaos_runs: list[dict[str, Any]] | None = None, locale: str | None = None,
) -> dict[str, Any]:
    """Placements of canonical and post-suite cases in functional groups and execution
    views. Functional groups are the authority's functional requirements (or, when it has
    none, its use cases, else the scenario families). Membership is traceability: a case
    joins a requirement group only when it traces to that requirement. A use-case flow only
    ORDERS a group's members (main flow, an alternative flow's cases right after the step it
    challenges); it never adds members. A case that traces to a use case or flow but to no
    requirement joins that use case's own group; one tracing to neither is transversal.
    Without a derivable flow the canonical order is kept. A case appears in several groups
    by reference only."""
    language = (locale or canonical["index"].get("output_locale") or "en").split("-")[0].lower()
    labels = ORGANIZATION_LABELS.get(language, ORGANIZATION_LABELS["en"])
    cases = canonical["cases"]
    order_of = {case["id"]: number for number, case in enumerate(cases)}
    requirements = canonical["index"]["requirements"]
    kind_of = {normalize_identifier(r["source_identifier"]): (r.get("kind") or sources.identifier_kind(r["source_identifier"]))
               for r in requirements if r.get("source_identifier")}
    title_of = {normalize_identifier(r["source_identifier"]): (r["source_identifier"], r.get("source_title"))
                for r in requirements if r.get("source_identifier")}
    flows = _use_case_flows(authority_index, authority_texts)
    owner_use_case = {alt: uc for uc, flow in flows.items() for alt in flow["alternatives"]}

    functional_kind = next((k for k in ("FUNCTIONAL_REQUIREMENT", "USE_CASE") if k in kind_of.values()), None)
    # Which functional group a use case belongs to: the one its Test Cases co-occur with most.
    co: dict[str, Counter] = {}
    for case in cases:
        ids = {normalize_identifier(v) for v in case.get("source_identifiers", [])}
        for uc in (i for i in ids if kind_of.get(i) == "USE_CASE"):
            co.setdefault(uc, Counter()).update(i for i in ids if kind_of.get(i) == functional_kind)
    # Several requirements may share one documented flow: each is ORDERED by the use case its
    # own Test Cases co-occur with most. This never decides who belongs to the requirement.
    group_flow: dict[str, str] = {}
    if functional_kind == "FUNCTIONAL_REQUIREMENT":
        for group in {g for counter in co.values() for g in counter}:
            group_flow[group] = sorted(co, key=lambda u: (-co[u][group], u))[0]
    # A use case's own group follows its own flow.
    for uc in {*flows, *(i for i in kind_of if kind_of[i] == "USE_CASE")}:
        group_flow.setdefault(uc, uc)

    def functional_groups(case: dict[str, Any]) -> tuple[list[str], str]:
        if case.get("test_basis") == "E2E":
            return [], "E2E"
        ids = [normalize_identifier(v) for v in case.get("source_identifiers", [])]
        if functional_kind is None:
            return [f"FAMILY:{(case.get('scenario_refs') or ['-'])[0]}"], "FAMILY"
        direct = [i for i in ids if kind_of.get(i) == functional_kind]
        if direct:
            return list(dict.fromkeys(direct)), "IDENTIFIER"
        # No requirement it traces to: its use case (directly, or as the owner of the flow it
        # exercises) is its home — never a requirement merely sharing that use case.
        via = [i if kind_of.get(i) == "USE_CASE" else owner_use_case.get(i) for i in ids]
        via = [uc for uc in via if uc]
        if via:
            return list(dict.fromkeys(via)), "USE_CASE"
        return ["TRANSVERSAL"], "TRANSVERSAL"

    clauses = {c["id"]: c.get("normalized_claim", "") for c in canonical["index"].get("normative_clauses", [])}
    points = {p["id"]: p for p in canonical["index"].get("coverage_points", [])}
    claim_text = {case["id"]: " ".join(clauses.get(ref, "") for point in case.get("coverage_point_refs", [])
                                      for ref in points.get(point, {}).get("clause_refs", []))
                  for case in cases}
    # A requirement's title names what it is about; its statement only when it has no title.
    requirement_text = {normalize_identifier(r["source_identifier"]): r.get("source_title") or (r.get("source_statement") or "")[:300]
                        for r in requirements if r.get("source_identifier")}
    members: dict[str, list[dict[str, Any]]] = {}
    positions: dict[tuple[str, str], float | None] = {}
    for case in cases:
        groups, via = functional_groups(case)
        if via == "E2E":
            members.setdefault("E2E", []).append({"case": case["id"], "origin": "CANONICAL", "via": "BASIS"})
            continue
        ids = {normalize_identifier(v) for v in case.get("source_identifiers", [])}
        for group in groups:
            flow = flows.get(group_flow.get(group, ""), {})
            steps = flow.get("steps", [])
            position = None
            alternative = next((normalize_identifier(a) for a in case.get("source_identifiers", [])
                                if normalize_identifier(a) in flow.get("alternatives", {})), None)
            if alternative:
                # An alternative flow's cases follow the main-flow step it branches from.
                step = _best_step(flow["alternatives"][alternative], steps)
                position = (step if step is not None else len(steps)) + 0.5
            elif steps and case.get("test_basis") in {None, "ACCEPTANCE", "REGRESSION"}:
                step = None
                if group_flow.get(group) in ids:
                    # A case exercising the use case itself: its claims are the step sentences.
                    step = _best_step(f"{_case_text(case)} {claim_text.get(case['id'], '')}", steps)
                if step is None and group in requirement_text:
                    # A requirement's own acceptance cases stay together, in authority order,
                    # at the step the requirement describes.
                    step = _best_step(requirement_text[group], steps, minimum=0.0)
                position = float(step) if step is not None else None
            positions[(group, case["id"])] = position
            members.setdefault(group, []).append({"case": case["id"], "origin": "CANONICAL", "via": via})
    # Derived, characterization and exploratory cases follow the acceptance case whose
    # coverage point they share.
    point_owner: dict[tuple[str, str], str] = {}
    for case in cases:
        if case.get("test_basis") in {None, "ACCEPTANCE", "REGRESSION"}:
            for point in case.get("coverage_point_refs", []):
                point_owner.setdefault(point, case["id"])
    for case in cases:
        if case.get("test_basis") in {None, "ACCEPTANCE", "REGRESSION", "E2E"}:
            continue
        owners = [point_owner[p] for p in case.get("coverage_point_refs", []) if p in point_owner]
        for group, entries in members.items():
            if any(e["case"] == case["id"] for e in entries) and positions.get((group, case["id"])) is None:
                anchor = next((o for o in owners if (group, o) in positions), None)
                if anchor is not None and positions.get((group, anchor)) is not None:
                    positions[(group, case["id"])] = positions[(group, anchor)]
                    order_of[case["id"]] = order_of[anchor] + order_of[case["id"]] / (10 * len(cases) + 1)

    def sort_members(group: str) -> list[dict[str, Any]]:
        # Cases without a matched flow step keep their canonical neighbours' place.
        carried, last = {}, 0.0
        for entry in sorted(members.get(group, []), key=lambda e: order_of[e["case"]]):
            position = positions.get((group, entry["case"]))
            carried[entry["case"]] = last = position if position is not None else last
        return sorted(members.get(group, []), key=lambda e: (carried[e["case"]], order_of[e["case"]]))

    ordered_groups = {group: sort_members(group) for group in members if group != "E2E"}
    # Post-suite cases sit right after the related canonical case they challenge, in every
    # group that case belongs to; unrelated ones join the transversal group.
    chaos_records = []
    for run in chaos_runs or []:
        for case in run.get("cases", []):
            chaos_records.append({"case": case["id"], "chaos_run_id": run["chaos_run_id"], "raw": case})
    for record in chaos_records:
        related = [r for r in record["raw"].get("related_test_cases", []) if r in order_of]
        entry = {"case": record["case"], "origin": "POST_SUITE", "chaos_run_id": record["chaos_run_id"]}
        placed = False
        for group, entries in ordered_groups.items():
            anchors = [i for i, e in enumerate(entries) if e["origin"] == "CANONICAL" and e["case"] in related]
            if anchors:
                entries.insert(max(anchors) + 1, {**entry, "via": "RELATED_TEST_CASE"})
                placed = True
        if not placed:
            ordered_groups.setdefault("TRANSVERSAL", []).append({**entry, "via": "UNRELATED"})

    def group_label(group: str) -> str:
        if group in labels:
            return labels[group]
        if group.startswith("FAMILY:"):
            return group.split(":", 1)[1]
        display, title = title_of.get(group, (group, None))
        return f"{display} — {title.strip()}" if title and title.strip() and title.strip() != display else display

    def group_kind(group: str) -> str:
        if group == "TRANSVERSAL":
            return "TRANSVERSAL"
        return "USE_CASE" if functional_kind == "FUNCTIONAL_REQUIREMENT" and kind_of.get(group) == "USE_CASE" \
            or (functional_kind == "FUNCTIONAL_REQUIREMENT" and group in flows) else "FUNCTIONAL"

    functional_order = sorted((g for g in members if g not in labels),
                              key=lambda g: (g.startswith("FAMILY:"), group_kind(g) == "USE_CASE", g))
    groups_out = []
    for group in [*functional_order, "TRANSVERSAL"]:
        if group not in ordered_groups:
            continue
        flow_uc = group_flow.get(group)
        ordered = [{**e, "order": i} for i, e in enumerate(ordered_groups[group], 1)]
        matched = any(positions.get((group, e["case"])) is not None for e in ordered)
        groups_out.append({
            "id": group, "kind": group_kind(group), "label": group_label(group),
            "identifier": title_of.get(group, (None,))[0], "flow_reference": flows[flow_uc]["identifier"] if flow_uc in flows else None,
            "order_source": "USE_CASE_MAIN_FLOW" if matched else "CANONICAL_ORDER", "members": ordered,
        })
    execution_order = {}
    for rank, group in enumerate(groups_out):
        for entry in group["members"]:
            key = (entry["origin"], entry.get("chaos_run_id"), entry["case"])
            execution_order.setdefault(key, (rank, entry["order"]))

    by_view: dict[str, list[dict[str, Any]]] = {view: [] for view in EXECUTION_VIEWS}
    by_view["E2E"] = [dict(e) for e in members.get("E2E", [])]
    for case in cases:
        variants = {v.get("kind") for v in case.get("execution_variants", []) or []}
        for view in ("LOAD_CONCURRENCY", "PHYSICAL_DEVICE", "CHAOS_RESILIENCE"):
            if case.get("primary_type") in _VIEW_TYPES[view] or (view == "PHYSICAL_DEVICE" and case.get("automation_layer") == "HARDWARE"):
                by_view[view].append({"case": case["id"], "origin": "CANONICAL", "via": "CATEGORY"})
            elif view in variants:
                by_view[view].append({"case": case["id"], "origin": "CANONICAL", "via": "EXECUTION_VARIANT"})
        if case.get("automation_suitability") == "MANUAL_ONLY" or "MANUAL_FIELD" in variants:
            by_view["MANUAL_FIELD"].append({"case": case["id"], "origin": "CANONICAL", "via": "CATEGORY"})
    load_ids = {e["case"] for e in by_view["LOAD_CONCURRENCY"]}
    for record in chaos_records:
        tags = set(record["raw"].get("execution_tags", []))
        tags |= {v.get("kind") for v in record["raw"].get("execution_variants", []) or []}
        related = set(record["raw"].get("related_test_cases", []))
        for view, recognized in _VIEW_TAGS.items():
            inherited = view == "LOAD_CONCURRENCY" and related and related <= load_ids
            if tags & recognized or inherited:
                by_view[view].append({"case": record["case"], "origin": "POST_SUITE", "chaos_run_id": record["chaos_run_id"],
                                      "via": "EXECUTION_TAG" if tags & recognized else "RELATED_TEST_CASE"})
    physical = {(e["origin"], e["case"]) for e in by_view["PHYSICAL_DEVICE"]}
    if {(e["origin"], e["case"]) for e in by_view["MANUAL_FIELD"]} <= physical:
        by_view["MANUAL_FIELD"] = []  # a manual view identical to the physical one adds nothing
    for view in EXECUTION_VIEWS:
        entries = sorted(by_view[view], key=lambda e: execution_order.get(
            (e["origin"], e.get("chaos_run_id"), e["case"]), (len(groups_out), order_of.get(e["case"], len(cases)))))
        if entries:
            groups_out.append({"id": view, "kind": "EXECUTION_VIEW", "label": labels[view], "identifier": None,
                               "flow_reference": None, "order_source": "EXECUTION_ORDER",
                               "members": [{**e, "order": i} for i, e in enumerate(entries, 1)]})

    memberships: dict[str, list[dict[str, Any]]] = {}
    for group in groups_out:
        for entry in group["members"]:
            key = entry["case"] if entry["origin"] == "CANONICAL" else f"{entry['chaos_run_id']}:{entry['case']}"
            memberships.setdefault(key, []).append({"group": group["id"], "order": entry["order"]})
    return {
        "schema_version": "1", "functional_grouping": functional_kind or "SCENARIO_FAMILY",
        "groups": groups_out, "memberships": memberships,
        "diagnostics": {
            "canonical_cases": len(cases), "post_suite_cases": len(chaos_records),
            "groups": sum(g["kind"] != "EXECUTION_VIEW" for g in groups_out),
            "execution_views": sum(g["kind"] == "EXECUTION_VIEW" for g in groups_out),
            "placements": sum(len(g["members"]) for g in groups_out),
            "multi_membership_cases": sum(len(v) > 1 for v in memberships.values()),
            "cloned_cases": 0,
        },
    }


def _chaos_runs_for(run_dir: Path) -> list[dict[str, Any]]:
    """Finalized post-suite runs of this run and of the revision it explicitly supersedes
    (a successor carries its predecessor's discoveries; they keep their own parent)."""
    run_dir = Path(run_dir)
    run = read_json(run_dir / "run.json")
    parents = [run_dir]
    if run.get("supersedes"):
        parents.append(run_dir.parent / run["supersedes"])
    runs = []
    for parent in parents:
        base = parent / "challenges"
        for folder in sorted(base.iterdir()) if base.is_dir() else []:
            lineage, cases = folder / "challenge-run.json", folder / "challenge-cases.json"
            if lineage.is_file() and cases.is_file() and read_json(lineage).get("status") == "FINALIZED":
                runs.append({"chaos_run_id": folder.name, "parent_run_id": parent.name,
                             "cases": read_json(cases)["cases"]})
    return runs


def organization_for_run(run_dir: Path, canonical: dict[str, Any] | None = None,
                         chaos_runs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The publication organization of a run, from persisted state only (no source reads).
    `chaos_runs` narrows the post-suite runs placed (default: every finalized one)."""
    run_dir = Path(run_dir)
    canonical = canonical or read_canonical(run_dir / "canonical-suite.json")
    source_state = read_json(run_dir / "sources.json")
    texts = {}
    for record in source_state["records"]:
        if record["role"] == "FUNCTIONAL_AUTHORITY":
            path = run_dir / "authority-text" / (reading_stage.source_key(record["path"]) + ".txt")
            if path.is_file():
                texts[record["path"]] = path.read_text(encoding="utf-8")
    chaos_runs = _chaos_runs_for(run_dir) if chaos_runs is None else chaos_runs
    organization = build_organization(canonical, authority_index=source_state["authority_index"],
                                      authority_texts=texts, chaos_runs=chaos_runs)
    organization["post_suite_runs"] = [{k: r[k] for k in ("chaos_run_id", "parent_run_id")} | {"cases": len(r["cases"])}
                                       for r in chaos_runs]
    return organization


def _count(values: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[str(value)] = counts.get(str(value), 0) + 1
    return counts


def canonical_fingerprint(document: dict[str, Any]) -> str:
    return stable_digest({key: document[key] for key in ("index", "questions", "cases")})


def read_canonical(path: Path) -> dict[str, Any]:
    document = read_json(path)
    if document.get("public_schema_version") not in {"1.2", "2.2"}:
        raise IntegrityError("unsupported canonical suite version")
    if document.get("semantic_fingerprint") != canonical_fingerprint(document):
        raise IntegrityError("canonical suite fingerprint mismatch")
    return document


def render_outputs(canonical_path: Path, artifact_root: Path, formats: Any = None) -> dict[str, Any]:
    """Render selected public projections from canonical state only (no source reads)."""
    import render
    if isinstance(formats, str):
        formats = formats.split(",")
    selected = {str(value).strip().upper() for value in (formats or DEFAULT_FORMATS)}
    unsupported = sorted(selected - PUBLIC_FORMATS)
    if unsupported or not selected:
        raise ValueError("Unsupported public output formats: " + ", ".join(unsupported or ["<none>"]))
    canonical = read_canonical(Path(canonical_path))
    work = Path(canonical_path).parent / "render-work"
    if work.exists():
        shutil.rmtree(work)
    write_json(work / "test-cases.json", canonical["index"])
    write_json(work / "questions.json", canonical["questions"])
    cases_by_id = {case["id"]: case for case in canonical["cases"]}
    for entry in canonical["index"]["test_cases"]:
        write_json(work / entry["file"], cases_by_id[entry["id"]])
    errors = validation.validate(work)
    if errors:
        raise ValueError("Canonical suite validation failed:\n- " + "\n- ".join(errors))
    # One organization (functional placements, execution views, post-suite cases) feeds the
    # report, the machine-readable views and the Azure suites alike.
    run_dir = Path(canonical_path).parent
    organization = None
    if (run_dir / "sources.json").is_file() and (run_dir / "run.json").is_file():
        organization = organization_for_run(run_dir, canonical)
        organization["post_suite_cases"] = [
            {**case, "key": f"{run['chaos_run_id']}:{case['id']}", "chaos_run_id": run["chaos_run_id"],
             "parent_run_id": run["parent_run_id"]}
            for run in _chaos_runs_for(run_dir) for case in run["cases"]]
        write_json(work / "organization.json", organization)
    markdown = render.render_markdown(work)
    report = render.render_report(work, artifact_formats=selected & {"JSON", "MARKDOWN"})
    output = Path(artifact_root).resolve() / "output"
    for stale in ("test-cases", "test-cases-md"):
        if (output / stale).is_dir():
            shutil.rmtree(output / stale)
    output.mkdir(parents=True, exist_ok=True)
    rendered, files = [], []
    if "JSON" in selected:
        for name in ("test-cases.json", "questions.json"):
            copy_atomic(work / name, output / name)
            files.append(output / name)
        if organization:
            # Placements reference cases; post-suite case content stays in its own run's files.
            refs = [{k: case.get(k) for k in ("key", "id", "chaos_run_id", "parent_run_id", "title")}
                    for case in organization["post_suite_cases"]]
            write_json(output / "organization.json", {**organization, "post_suite_cases": refs})
            files.append(output / "organization.json")
        for entry in canonical["index"]["test_cases"]:
            (output / "test-cases").mkdir(exist_ok=True)
            copy_atomic(work / entry["file"], output / entry["file"])
            files.append(output / entry["file"])
        rendered.append("JSON")
    if "MARKDOWN" in selected:
        if organization:
            plan = output / "execution-plan.md"
            write_text_atomic(plan, render.render_execution_plan(organization, canonical["index"], canonical["cases"]))
            files.append(plan)
        (output / "test-cases-md").mkdir(exist_ok=True)
        for path in markdown:
            copy_atomic(path, output / "test-cases-md" / path.name)
            files.append(output / "test-cases-md" / path.name)
        rendered.append("MARKDOWN")
    if "HTML" in selected:
        copy_atomic(report, output / "report.html")
        files.append(output / "report.html")
        rendered.append("HTML")
    if "REGISTER" in selected:  # PM-36, opt-in: every Question and Finding in one triage file
        target = output / "register.md"
        write_text_atomic(target, render.render_register(canonical["index"], canonical["questions"]["questions"]
                                                         if isinstance(canonical["questions"], dict)
                                                         else canonical["questions"]))
        files.append(target)
        rendered.append("REGISTER")
    if "OPERATIONAL" in selected:
        target = output / "operational-scenarios.md"
        write_text_atomic(target, render.render_expansion_catalog(canonical["index"], canonical["cases"]))
        files.append(target)
        rendered.append("OPERATIONAL")
    if "DIAGNOSTICS" in selected:
        diagnostics = Path(artifact_root).resolve() / "diagnostics"
        for name, value in canonical.get("diagnostics", {}).items():
            write_json(diagnostics / f"{name.replace('_', '-')}.json", value)
            files.append(diagnostics / f"{name.replace('_', '-')}.json")
        metrics = Path(canonical_path).parent / "run-metrics.json"
        if metrics.is_file():
            copy_atomic(metrics, diagnostics / "run-metrics.json")
            files.append(diagnostics / "run-metrics.json")
        rendered.append("DIAGNOSTICS")
    return {"rendered_public_formats": sorted(rendered), "output_path": str(output),
            "files": [str(path) for path in files], "source_reads_during_render": 0,
            "semantic_fingerprint": canonical["semantic_fingerprint"]}


def _normalize_formats(formats: Any, diagnostics: bool = False) -> list[str]:
    if isinstance(formats, str):
        formats = formats.split(",")
    selected = [str(value).strip().upper() for value in (formats or DEFAULT_FORMATS) if str(value).strip()]
    if diagnostics and "DIAGNOSTICS" not in selected:
        selected.append("DIAGNOSTICS")
    unsupported = sorted(set(selected) - PUBLIC_FORMATS)
    if unsupported:
        raise ValueError("Unsupported public output formats: " + ", ".join(unsupported))
    return selected


def _discard_interrupted_finalize(run_dir: Path, state: dict[str, Any]) -> None:
    """Finalize derives everything from the accepted model stages and calls no model, so a finalize
    cut short is redone whole: its records after PROCEDURES are dropped (their digests kept in an
    event), never re-appended next to a half-done set."""
    path = run_dir / "run-manifest.json"
    manifest = read_json(path)
    keep = len(STAGES) - 3  # SOURCE_SELECTION ... PROCEDURES
    dropped = manifest["stages"][keep:]
    if not dropped and manifest.get("canonical") is None and manifest.get("publication") is None:
        return
    manifest["stages"] = manifest["stages"][:keep]
    manifest["canonical"] = manifest["publication"] = None
    write_json(path, manifest)
    event = {"event": "interrupted_finalize_redone", "at": now(), "runtime": GENERATOR,
             "dropped_records": [{"stage": r.get("stage"), "chain_digest": r.get("chain_digest")} for r in dropped]}
    _save_state(run_dir, events=[*state.get("events", []), event])


def _bind(run_dir: Path, key: str, value: Any) -> None:
    path = run_dir / "run-manifest.json"
    manifest = read_json(path)
    manifest[key] = value
    write_json(path, manifest)


# The only files official stage state consists of. Anything else in `stages/` (a helper script,
# a generated mapping, a scratch payload) is not official state and must live elsewhere.
OFFICIAL_STAGE_FILES = {"reading.reconciliation.json",
                        *(f"{stage}.{kind}.json" for stage in ("design", "expansion", "procedures")
                          for kind in ("payload", "result"))}


def _check_official_stage_files(run_dir: Path) -> None:
    folder = Path(run_dir) / "stages"
    foreign = sorted(p.name for p in folder.iterdir() if p.name not in OFFICIAL_STAGE_FILES) if folder.is_dir() else []
    if foreign:
        raise IntegrityError(
            f"unofficial files in {folder}: {foreign}. Official stage state is written only by the pipeline; keep "
            "helper scripts and drafts outside the run directory — they never become stage state")


def finalize_run(run_dir: Path, formats: Any = None, baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate, persist canonical state, render the requested outputs and publish."""
    run_dir = Path(run_dir).resolve()
    _check_official_stage_files(run_dir)
    run, source_state = _load(run_dir)
    formats = formats or run.get("formats")
    state = _state(run_dir)
    if state.get("next_stage") != "finalize":
        raise IntegrityError(f"finalize requires every model stage (next: {state.get('next_stage')})")
    _discard_interrupted_finalize(run_dir, state)
    state = _state(run_dir)
    verify_manifest(run_dir / "run-manifest.json", require_publication=False)
    _check_sources_unchanged(run, source_state["records"])
    began = now()
    comparison = None
    if baseline is not None:
        import benchmark
        comparison = {"status": "APPLIED"}
    canonical = build_canonical(run_dir, comparison)
    if not profiles_stage.is_default(run.get("profile")):  # bound to the fingerprint, export and resume
        canonical["index"]["generation_profile"] = dict(run["profile"])
        excluded = [{k: c[k] for k in ("dimension", "key", "description", "reason")}
                    for c in _result(run_dir, "expansion")["candidates"] if c["disposition"] == "OUT_OF_SCOPE"]
        if run["profile"].get("design_scope") == "RISK_FOCUSED":  # declared, listed, never hidden
            canonical["index"]["scope_exclusions"] = excluded
    if baseline is not None:
        report = benchmark.compare_with_baseline(canonical, baseline)
        canonical["index"]["baseline_comparison"] = {"status": "APPLIED", **report["counts"]}
        canonical["diagnostics"]["baseline_comparison"] = report
    document = {
        "internal_schema_version": "2", "public_schema_version": "2.2", "run_id": run["run_id"],
        "generator": GENERATOR, **canonical,
    }
    document["semantic_fingerprint"] = canonical_fingerprint(document)
    canonical_path = run_dir / "canonical-suite.json"
    write_json(canonical_path, document)
    _record(run_dir, "VALIDATION", started_at=began, inputs=[r["chain_digest"] for r in _manifest(run_dir)["stages"]],
            outputs={"fingerprint": document["semantic_fingerprint"]})
    _bind(run_dir, "canonical", {"file": canonical_path.name, "sha256": file_digest(canonical_path)})
    metrics = validation.suite_metrics(document["index"], document["cases"], document["questions"]["questions"])
    # Recomputed from the recorded procedures so metric additions never require resubmission.
    procedure_metrics = procedure_stage.procedure_metrics(_result(run_dir, "procedures").get("procedures", {}))
    procedure_seconds = state.get("stage_seconds", {}).get("procedures")
    metrics.update({
        **procedure_metrics,
        "procedure_generation_seconds": procedure_seconds,
        "average_procedure_generation_seconds": round(procedure_seconds / procedure_metrics["procedures_generated"], 3)
        if procedure_seconds and procedure_metrics.get("procedures_generated") else None,
        **reading_metrics(run_dir, source_state["records"]),
        "runtime_source_rereads": 0,
        "source_integrity_checks": state.get("integrity_checks", 0),
    })
    if state.get("stage_execution") or run.get("stage_models"):
        metrics.update({"stage_models_requested": run.get("stage_models", {}),
                        "stage_execution": state.get("stage_execution", {})})
    metrics.update({"stage_seconds": state.get("stage_seconds", {}), "stage_rejections": state.get("rejections", {}),
                    "authority_identifiers": len(source_state["authority_index"]),
                    "test_assets_discovered": len(source_state["test_assets"]),
                    "test_assets_by_source_role": _count(a.get("source_role", "TEST_ASSET")
                                                         for a in source_state["test_assets"]),
                    "warnings": document["diagnostics"]["warnings"] + source_state.get("test_asset_warnings", [])})
    write_json(run_dir / "run-metrics.json", metrics)
    render_began = now()
    rendered = render_outputs(canonical_path, artifact_root_of(run_dir), formats)
    _record(run_dir, "RENDER", started_at=render_began, inputs=document["semantic_fingerprint"],
            outputs=rendered["rendered_public_formats"])
    _publish(run_dir, artifact_root_of(run_dir), rendered["files"])
    _record(run_dir, "PUBLICATION", started_at=render_began, inputs=rendered["rendered_public_formats"],
            outputs=_manifest(run_dir)["publication"])
    verify_manifest(run_dir / "run-manifest.json")
    _save_state(run_dir, status="VALIDATED", next_stage=None)
    _mark_current_run(run_dir, artifact_root_of(run_dir), document)
    # A validated run is frozen: a newer publication never edits it. Supersession is an
    # explicit relation recorded by the newer run (run.json "supersedes"), nothing more.
    return {"run_dir": str(run_dir), "canonical_path": str(canonical_path), "render": rendered,
            "metrics": metrics, "supersedes": run.get("supersedes"), "post_generation": run_post_generation(run_dir)}


def _publish(run_dir: Path, artifact_root: Path, files: list[str]) -> None:
    root = Path(artifact_root).resolve()
    _bind(run_dir, "publication", {
        "artifact_root": str(root), "published_at": now(),
        "files": [{"path": Path(path).resolve().relative_to(root).as_posix(), "sha256": file_digest(Path(path))}
                  for path in sorted(files)],
    })


def render_run(run_dir: Path, formats: Any = None) -> dict[str, Any]:
    """Re-render a validated run from canonical state and refresh the publication proof."""
    run_dir = Path(run_dir).resolve()
    run, _ = _load(run_dir)
    if _state(run_dir).get("status") not in {"VALIDATED", "SUPERSEDED"}:
        raise IntegrityError("only a validated run can be rendered")
    manifest = verify_manifest(run_dir / "run-manifest.json", require_publication=False)
    if manifest.get("canonical") is None or len(manifest["stages"]) != len(STAGES):
        raise IntegrityError("render requires a complete official run")
    rendered = render_outputs(run_dir / "canonical-suite.json", artifact_root_of(run_dir), formats)
    _publish(run_dir, artifact_root_of(run_dir), rendered["files"])
    verify_manifest(run_dir / "run-manifest.json")
    return rendered


def reading_metrics(run_dir: Path, records: list[dict[str, Any]]) -> dict[str, int]:
    """What reading really did, from the reading plan's per-file states: every selected file is
    accounted for, but only files a reader (or the main model, reading sequentially) catalogued
    in this run count as read. A reused catalog is not a read; hashing a file to check that it
    is unchanged is not a read either."""
    plan_path = Path(run_dir) / "reading" / "task-plan.json"
    if not plan_path.is_file():  # runs planned before reading ledgers: every readable file was read once
        readable = sum(record["status"] in {"READ", "TRANSCRIBED"} for record in records)
        return {"source_files_accounted": len(records), "runtime_source_reads": readable,
                "reused_file_catalogs": 0, "source_digest_checks": len(records)}
    states = Counter(task["state"] for task in read_json(plan_path)["tasks"])
    return {
        "source_files_accounted": sum(n for state, n in states.items() if state != "PLANNED"),
        "runtime_source_reads": states["CATALOGED"] + states["MAIN_MODEL"],
        "reused_file_catalogs": states["REUSED"],
        "source_digest_checks": len(records),
    }


CURRENT_RUN_FILE = "current-run.json"


def _mark_current_run(run_dir: Path, artifact_root: Path, canonical: dict[str, Any]) -> Path:
    """The canonical run later commands use when --run is omitted. Written only here, after a
    run is VALIDATED, and atomically (a reader never sees a half-written pointer). Chaos
    runs, failed or unfinished runs never reach this point."""
    target = Path(artifact_root).resolve() / ".ftd" / CURRENT_RUN_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    # `run_dir` is informational (kept for older readers); resolution uses run_id under the root.
    write_json(target, {"run_id": run_dir.name, "run_dir": str(run_dir),
                        "canonical_digest": canonical.get("semantic_fingerprint"), "validated_at": now()})
    return target


def resolve_run(run: Any = None, artifact_root: Any = None) -> Path:
    """explicit --run > <artifact-root>/.ftd/current-run.json > a clear error. Never the
    newest-looking directory. The pointer must still name a VALIDATED run with the same
    canonical digest; otherwise it is refused rather than trusted."""
    explicit_root = artifact_root not in (None, "")
    root = Path(artifact_root) if explicit_root else Path.cwd() / "ftd-output"
    if run not in (None, ""):
        # A run directory, or just a run id under the artifact root.
        if Path(run).is_dir():
            # an explicit run directory wins; everything it writes goes to its own root
            return _owned_run(Path(run))
        by_id = root / ".ftd" / "runs" / str(run)
        if "/" not in str(run) and "\\" not in str(run) and (by_id / "run.json").is_file():
            return _owned_run(by_id, root)
        raise IntegrityError(f"--run {run!r} is neither a run directory nor a run id under {root / '.ftd' / 'runs'}")
    pointer = root / ".ftd" / CURRENT_RUN_FILE
    if not pointer.is_file():
        raise IntegrityError(f"no --run given and no current validated run in {root}; run /ftd-gen first, pass "
                             "--run <run-dir>, or pass --output-dir <artifact-root>")
    try:
        current = read_json(pointer)
        # The run is looked up by id under *this* root: an absolute run_dir persisted by an older
        # runtime (or left in a copied root) never sends a command to another tree.
        run_id = str(current["run_id"])
        if not run_id or any(part in run_id for part in ("/", "\\", "..")):
            raise IntegrityError(f"unsafe run_id {run_id!r}")
        run_dir = _owned_run(root / ".ftd" / "runs" / run_id, root)
        recorded = Path(str(current.get("run_dir") or run_dir)).resolve()
        if recorded != run_dir and recorded.parent == run_dir.parent:
            raise IntegrityError(f"the pointer names run {run_id} but records {recorded.name}")
        if _state(run_dir).get("status") != "VALIDATED":
            raise IntegrityError("not a validated run")
        verify_manifest(run_dir / "run-manifest.json", require_publication=False)
        if read_canonical(run_dir / "canonical-suite.json").get("semantic_fingerprint") != current.get("canonical_digest"):
            raise IntegrityError("the canonical suite no longer matches the recorded digest")
    except (OSError, ValueError, KeyError, TypeError) as exc:  # IntegrityError is a ValueError
        raise IntegrityError(f"the current-run pointer {pointer} cannot be trusted ({exc}); pass --run explicitly") from exc
    return run_dir


def post_generation_actions(run_dir: Path) -> list[str]:
    """The follow-up actions the user asked for (instructions file or current request)."""
    path = Path(run_dir) / "normalized-request.json"
    return list((read_json(path).get("effective") or {}).get("post_generation") or []) if path.is_file() else []


def run_post_generation(run_dir: Path) -> dict[str, Any]:
    """After the canonical finalize: canonical → optional chaos → refresh → optional local Azure
    export → stop. A chaos pass is semantic work for the host, so it is returned as the next
    action (its own finalize refreshes the publication and runs the local export). Remote
    publication is never part of this sequence."""
    actions = post_generation_actions(run_dir)
    if "CHAOS" in actions:
        steps = ["finalize chaos (refreshes the publication)"]
        if "AZURE_LOCAL_EXPORT" in actions:
            steps.append("local /ftd-azure export")
        return {"requested": actions, "done": [], "next_actions": [{
            "action": "CHAOS", "command": f'python scripts/workflow.py chaos --run "{Path(run_dir)}"',
            "then": steps}, "STOP"]}
    done = {}
    if "AZURE_LOCAL_EXPORT" in actions:
        import azure_export
        done["AZURE_LOCAL_EXPORT"] = azure_export.convert_run(run_dir)
    return {"requested": actions, "done": done, "next_actions": ["STOP"]}


def refresh_publication_after_post_suite(parent_run_dir: Path) -> list[str]:
    """After a post-suite run finalizes, re-render the publication that shows it: the parent
    run, or a successor that explicitly supersedes it, whichever currently owns the published
    output. Canonical state is never touched and nothing is read or regenerated; a run whose
    publication was already replaced by another run is left as it is."""
    parent = Path(parent_run_dir).resolve()
    candidates = [parent] + sorted(
        path.parent for path in parent.parent.glob("*/run.json")
        if path.parent != parent and read_json(path).get("supersedes") == parent.name)
    refreshed = []
    for run_dir in candidates:
        if _state(run_dir).get("status") != "VALIDATED":
            continue
        try:
            verify_manifest(run_dir / "run-manifest.json", require_publication=True)
        except IntegrityError:
            continue  # its published files are no longer the current output
        render_run(run_dir)
        refreshed.append(run_dir.name)
    return refreshed


def status(run_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    return {"state": _state(run_dir), "stages": [item["stage"] for item in _manifest(run_dir)["stages"]]}


# --- work orders -------------------------------------------------------------------------

STAGE_GUIDE = {
    "reading": [
        "One lightweight reader per entry in `reader_assignments`: each entry is one source selector the user declared (a file or a whole directory), never one reader per physical file. Prefer the lightweight model this host offers (e.g. Haiku on Claude). Run at most `concurrency` readers at once; later `wave`s wait for a free slot. Honor any explicit user preference recorded in `reading`.",
        "Each reader reads its selector's files with ordinary file/navigation tools (list, open, read ranges, search) — it must not write or run helper scripts, parsers or crawlers to automate cataloging. It returns one selector result: facts (headings, identifiers with their stated titles, actors, entities, states, operations, integrations, config_facts, candidate_rules, flows, test_assets, excerpts with file and line spans, references, ambiguities), each citing its `file`, plus a `files` entry for EVERY pending file: CATALOGED with that file's own catalog, INSPECTED (read, nothing to add), or FAILED with an error. Readers never decide claims, oracles, Test Cases, Findings, Questions, coverage or authority.",
        "Native-first: open each ORIGINAL with the host's own tools (file reader, native PDF/document reader, vision) and read all of it, including tables, figures, diagrams, captions and scanned pages; the snapshot is only for verifying excerpt lines. Every file entry carries `reading` = {method, completeness, inspected, limitations}: COMPLETE only when you saw the whole original; a text layer alone is PARTIAL. Content only a picture, table or drawn diagram shows goes in `visual_facts` (file, locator, kind, text). Functional authority marked transcription_required has no runtime text: transcribe it in reading.transcription, keeping identifiers and titles verbatim. If the host cannot open a format, report FAILED with the reason - never claim a reading that did not happen.",
        "A large selector is read in shards: `agent_plan.py` cuts any selector above its line bound into shard units (and a reader may split further only when its real context requires). Submit each shard's result separately (same `selector_id`, a `shard` label) — they reconcile back into one selector catalog.",
        "Submit results with `pipeline.py reading-submit`, then run `pipeline.py reading-reconcile`, which refuses while any physical file is unaccounted. You may prepare an authority-only skeleton while readers run, but Design is decided and submitted only after reconciliation. If sub-agents are unavailable, restart with --reading-strategy SEQUENTIAL and read the sources yourself; say which mode actually ran. In a SEQUENTIAL run the files listed here are the ones whose originals need native reading: read them yourself and submit their results with reader.role MAIN_MODEL.",
    ],
    "design": [
        "This is a semantic reasoning stage (so are expansion and procedures): write each item from its own claims, evidence and oracle. Do not generate the payload with a mapping or template script; templated items are rejected, and helper files never go into the run's stages/ directory.",
        "Use the reconciled reader catalog (reading/source-catalog.json and reconciliation.json) as your index of the corpus, then read what you need from the evidence snapshots or authority-text/. Conflicts listed in reconciliation are for you to judge — nothing was majority-voted. You own the QA reasoning; the runtime only validates.",
        "Build a lightweight domain_model from the sources: actors, entities, states, operations, invariants, permissions, integrations, events, dependencies, observables, failure_surfaces. Use the project's own vocabulary.",
        "Create one requirement per authority identifier or unidentified requirement. Keep source_identifier/source_title exactly as the authority states them (see authority_identifiers).",
        "Decompose each requirement AND each business rule into atomic claims: one independently diagnosable obligation each. Transversal rules (uniqueness, audit, roles, state machines, deduplication, idempotency, history/KPIs, isolation, lifecycle) need their own claims.",
        "Design one atomic Acceptance test per failure domain: title, objective, family, actor, state, trigger, expected (the oracle), failure_domain, primary_type, priority, priority_reason. Independent obligations triggered by one action stay separate tests; explain indivisible_contract only for one indivisible observation.",
        "Every authority identifier must end exercised by tests or carry an explicit disposition (QUESTION_REQUIRED, NOT_TESTABLE_WITH_REASON, SUPERSEDED_BY_AUTHORITY). Missing implementation is never a reason to drop normative behavior.",
        "Write all human-readable text in output_locale. Keep code symbols, endpoints, constants, enums, fields, ids and filenames as they are.",
    ],
    "expansion": [
        "The normative baseline is frozen: add, never edit. Evaluate every dimension in `dimensions` across all families and record what you considered.",
        "Walk operator_error_patterns and failure_surfaces as reasoning prompts: decide how, or whether, each applies to THIS project using its domain_model. Mark irrelevant ones NOT_APPLICABLE with the project-specific reason; never materialize a scenario just because the checklist names it.",
        "When `user_guidance` lists items (anchors `instructions.md#guidance-NNN` / `#seed-NNN`), give each exactly one `guidance_dispositions` entry: MATERIALIZED or ALREADY_COVERED with the `tests` that exercise it, USED_FOR_ORDERING or NOT_APPLICABLE_WITH_REASON with a `reason`, or QUESTION_REQUIRED with the `question`. Guidance is not authority and never forces a Test Case; it must not disappear unanswered.",
        "Materialized candidates carry a test with basis DERIVED (oracle_source in authority), CHARACTERIZATION (oracle_source in implementation/test assets) or EXPLORATORY (undefined policy: safe invariants plus a Question). Anchor each to the normative claims it derives from.",
        "ALREADY_COVERED needs covered_by plus the candidate intent (actor, state, trigger, failure_domain, expected); coverage is checked semantically against the target test.",
        "Challenge every discovered test asset: normalize its intent, compare, and disposition it. Existing tests never become authority.",
        "Give every use case an E2E candidate (use_case): a MATERIALIZED journey composes at least two atomic tests stage by stage; otherwise ALREADY_COVERED by atomics, QUESTION_REQUIRED or NOT_APPLICABLE with a reason.",
    ],
    "procedures": [
        "Write an executable procedure for every Test Case: preconditions (real starting context), test_data, steps (action + observable expected_result), postconditions/cleanup when relevant.",
        "Write each step once, for two readers: a tester who has never seen the product and an agent that will later translate it into UI/API/load automation. Make clear, when evidence supports it, WHO acts (actor/session), WHERE (execution surface), WHAT (one atomic action), on which TARGET, with which DATA (semantic fixture), and the EXPECTED observable result. Never invent selectors, test ids, labels, screens, routes, endpoints, credentials, columns, device commands, messages or timeouts — declare an unknown instead. Keep canonical steps tool-agnostic (no Playwright/TestSprite/k6 syntax).",
        "Use semantic fixtures (ROLE_A, ENTITY_ACTIVE_A, ACCOUNT_B) with clear properties when exact values are unnecessary; use real values only when evidence provides them. Never invent routes, labels or ids.",
        "One step only when one action completes the failure domain (explain single_step_reason); never compress a multi-action flow.",
        "The oracle_step (default: last) must observe the designed expected result.",
        "A procedure must stand alone at execution time: a tester or an automation agent reading only the Test Case must not need the requirements, source code or FTD internals to understand what it means and how to run it. State the resources and their relationships (who ACTOR_A is, which properties ENTITY_A has, which device or environment is involved), the starting state, what evidence to collect, the resulting state (postconditions) and, when evidence supports it, how to return the environment to a reusable state (cleanup).",
        "A step that changes the environment or suppresses a signal to create the test condition (restart or stop a service, cut a connection, power off or shield a device, keep a tag or label from being read) needs evidence that says how: list the step number in an evidence_ref's `supports`. Without it, keep the scenario (its intent, e.g. 'a traversal in which the identifier is not captured') and declare UNKNOWN_SETUP_PATH or MISSING_EXECUTION_SURFACE — never invent the technique, and such a case is not READY.",
        "Every expected result states what becomes observable (a status, counter, state, message or record) — never only that the request was sent, received or processed — and names one outcome: when the policy could go either way, declare the unknown instead of writing 'X or Y'. Every semantic fixture used (ACTOR_A, ENTITY_A, DEVICE_B) is described in test_data with its role, properties and relationships, consistently across preconditions and steps.",
        "Load, latency and capacity: an expected result may assert a numeric threshold only when the designed Test Case states it. When the sources define no SLA, write a characterization: apply a declared, progressively increasing load (experiment configuration, in the action or test_data), record rate, throughput, latency, errors/timeouts, lost or duplicated operations and integrity failures, stop by the declared method, and report the observed saturation or degradation point — linking the Question that asks for the threshold.",
        "Record only material unknowns (MISSING_ORACLE, AMBIGUOUS_POLICY, UNRESOLVED_PERMISSION, MISSING_EXECUTION_SURFACE, UNKNOWN_SETUP_PATH, EXTERNAL_DEPENDENCY_UNAVAILABLE) or automation-only unknowns (MISSING_FIXTURE, MISSING_SELECTOR, MISSING_ENVIRONMENT). Status and automation readiness are derived from them. The test is who could run it: an automation-only kind means a person can still prepare and run the case with what the sources describe and only a harness lacks the fixture, selector or environment. When nobody could reach the starting state that way (no documented path, or the implementation itself prevents it), the unknown is UNKNOWN_SETUP_PATH (or MISSING_EXECUTION_SURFACE) and the case is not READY.",
        "Classify automation.suitability (HIGH, MEDIUM, LOW, MANUAL_ONLY) and automation.layer independently of readiness.",
        "When the request calls for a semantic execution sequence, submit an optional execution_plan using references/stage-contracts.md. Use evidence for state or data dependencies. A preceding test's PASS is never a setup method.",
        "When the request calls for a variant matrix, submit variant_matrices using references/stage-contracts.md. Include only evidenced configurations and link each row to the Test Cases that judge it.",
    ],
}


def _work_order(run_dir: Path) -> Path:
    run, source_state = _load(run_dir)
    state = _state(run_dir)
    stage = state.get("next_stage")
    order: dict[str, Any] = {
        "run_dir": str(run_dir), "next_stage": stage, "output_locale": run["output_locale"],
        "locale_source": run["locale_source"], "instructions": STAGE_GUIDE.get(stage, []),
        "submit": f"python scripts/pipeline.py submit --run \"{run_dir}\" --stage {stage} --file <payload.json>"
        if stage in MODEL_STAGES else (
            f"python scripts/pipeline.py reading-submit --run \"{run_dir}\" --file <reader-result.json> (repeatable), "
            f"then python scripts/pipeline.py reading-reconcile --run \"{run_dir}\""
            if stage == "reading" else f"python scripts/pipeline.py finalize --run \"{run_dir}\""),
        "contract": "references/stage-contracts.md",
        "requested_formats": run.get("formats"),
    }
    if run.get("source_order"):
        order["source_order"] = run["source_order"]
    if stage in MODEL_STAGES and execution_policy.guidance(run.get("stage_models"), stage):
        order["model_policy"] = execution_policy.guidance(run.get("stage_models"), stage)
    if stage in MODEL_STAGES and profiles_stage.guidance(run.get("profile")):
        order["generation_profile"] = profiles_stage.guidance(run.get("profile"))
    if run.get("clarifications"):
        order["user_clarifications"] = run["clarifications"]
    if stage in MODEL_STAGES and (run_dir / "normalized-request.json").is_file():
        normalized = read_json(run_dir / "normalized-request.json")
        order["user_guidance"] = {
            "guidance": normalized.get("guidance", []), "seeds": normalized.get("seeds", []),
            "items": instructions_stage.guidance_items(normalized),
            "note": "From the instructions file: seeds and guidance provoke reasoning and never limit it. "
                    "They are not authority — a seed the selected authority/evidence does not support "
                    "is never promoted to a normative Test Case, Finding or oracle.",
        }
    if stage == "reading":
        task_plan = read_json(run_dir / "reading" / "task-plan.json")
        catalog = {e["path"]: e for e in read_json(run_dir / "evidence" / "source-catalog.json")["sources"]}
        order["reading"] = {k: task_plan[k] for k in ("strategy", "worker_model", "concurrency", "reader_role")}
        order["reader_assignments"] = [{
            **{k: a[k] for k in ("selector_id", "selector_path", "role", "wave", "files_total", "files_already_accounted")},
            "files_pending": [{
                **{k: t[k] for k in ("source_key", "path", "content_digest")},
                "snapshot": str(run_dir / "evidence" / catalog[t["path"]]["text_ref"]) if catalog[t["path"]]["text_ref"] else None,
                "line_count": catalog[t["path"]]["line_count"],
                **{k: t[k] for k in ("format", "native_reading", "extracted_layer", "page_count", "transcription_required")
                   if t.get(k) is not None},
                **({"snapshot_kind": t["snapshot"]} if t.get("snapshot") else {}),
            } for t in a["files_pending"]],
        } for a in reading_stage.assignments(task_plan)]
        order["reader_result_contract"] = {
            "selector_result_fields": sorted(reading_stage.SELECTOR_RESULT_FIELDS),
            "file_entry": {"fields": ["source_key", "path", "content_digest", "status", "catalog", "error", "reading"],
                           "status": list(reading_stage.FILE_STATUSES)},
            "reading_declaration": {
                "required": bool(task_plan.get("reading_policy")), "policy": task_plan.get("reading_policy"),
                "fields": {"method": sorted(reading_stage.READING_METHODS),
                           "completeness": list(reading_stage.COMPLETENESS),
                           "inspected": "what was looked at (pages, sections, sheets, figures) where knowable",
                           "limitations": "what was not seen or could not be read; required when PARTIAL",
                           "tool": "the host tool that opened the original",
                           "page_count": "optional; must match the runtime's count when it knows one",
                           "transcription": "only for a file with no runtime text; required for such functional authority"},
                "visual_facts": {"fields": ["file", "locator", "kind", "text", "page"], "kind": list(reading_stage.VISUAL_KINDS),
                                 "note": "content only a table, figure, diagram, scan or image shows; never invent ids"},
            },
            "catalog_sections": sorted(reading_stage.CATALOG_FIELDS),
            "forbidden_catalog_sections": sorted(reading_stage.FORBIDDEN_FIELDS),
            "provenance": "every selector-level fact may cite `file` (an owned path); excerpts must",
            "reader": {"role": reading_stage.MAIN_MODEL_ROLE if task_plan["strategy"] == "SEQUENTIAL"
                       else reading_stage.READER_ROLE, "model": "the model that actually ran",
                       "attribution": "use MAIN_MODEL for a file the main model read itself; never claim a reader that did not run"},
        }
    if stage == "design":
        order["sources"] = [{k: r[k] for k in ("path", "role", "status", "reason")} for r in source_state["records"]]
        if (run_dir / "reading" / "source-catalog.json").is_file():
            status_of = {e["path"]: e.get("reading_status") for e in read_json(run_dir / "reading" / "source-catalog.json")["sources"]}
            for entry in order["sources"]:
                if status_of.get(entry["path"]):
                    entry["reading_status"] = status_of[entry["path"]]
        if (run_dir / "reading" / "reconciliation.json").is_file():
            order["reader_catalog"] = str(run_dir / "reading" / "source-catalog.json")
            order["reading_reconciliation"] = str(run_dir / "reading" / "reconciliation.json")
            reconciled = read_json(run_dir / "reading" / "reconciliation.json")
            if reconciled.get("authority_visual_facts"):
                order["authority_visual_facts"] = reconciled["authority_visual_facts"]
                order["visual_fact_dispositions"] = {
                    "required": True, "dispositions": list(design_stage.VISUAL_FACT_DISPOSITIONS),
                    "note": "Each fact a reader saw only in a table, figure, diagram or scan of functional authority "
                            "gets one entry: REQUIREMENT / COVERED_BY_TEXT (requirements), NOT_NORMATIVE (reason) or "
                            "QUESTION_REQUIRED (question). It is agent-attested evidence: cite its file and locator."}
            if reconciled.get("partial_authority_readings"):
                order["partial_authority_readings"] = reconciled["partial_authority_readings"]
        packets = design_packet_states(run_dir, run, source_state)
        if packets:
            # A large portfolio: the obligations reach models packet by packet (stage_packet.py --packet),
            # so the central context holds the plan and the reconciliation, not every obligation.
            order["authority_identifiers_file"] = {"file": str(run_dir / "sources.json"), "key": "authority_index",
                                                   "count": len(source_state["authority_index"])}
            order["sources"] = [e for e in order["sources"] if e["role"] == "FUNCTIONAL_AUTHORITY"
                                or e["status"] not in {"READ", "TRANSCRIBED"}]
            order["sources_omitted"] = "context and evidence sources that were read are listed per packet"
            order["design_packets"] = {
                "packets": [{k: p[k] for k in ("packet", "sources", "obligations", "grouped_by", "fragment") if k in p}
                            | {"cited_from_other_packets": len(p["scope"]["references"])} for p in packets],
                "steps": [
                    "For each packet not VALID: python scripts/stage_packet.py --run <run> --packet <P> gives its "
                    "obligations, the identifiers it cites from other packets (shared rules) and its related sources.",
                    "Draft that packet's design fragment (same payload shape as Design) and preflight it: "
                    "python scripts/pipeline.py submit --run <run> --stage design --check --batch <P> --file <fragment>. "
                    "Every obligation of the packet must be covered or disposed; other identifiers stay citable.",
                    "Prefix the keys of a fragment with its packet (P03-...) so fragments never collide.",
                    "python scripts/pipeline.py design-merge --run <run> --out <design.json> joins the VALID fragments.",
                    "Then reconcile centrally what spans packets: shared rules applied differently, conflicts between "
                    "features, duplicated obligations, the domain_model; submit design whole through every gate.",
                    "A packet whose fragment is VALID is not redone on resume; STALE means its sources or profile "
                    "changed since its check.",
                ]}
        else:
            order["authority_identifiers"] = source_state["authority_index"]
        texts = {r["path"]: path.read_text(encoding="utf-8") for r in source_state["records"]
                 if (path := run_dir / "authority-text" / (reading_stage.source_key(r["path"]) + ".txt")).is_file()}
        diagnosis = sources.authority_diagnostics(source_state["records"], texts, source_state["authority_index"],
                                                  run.get("id_pattern"))
        if diagnosis:
            order["authority_diagnostics"] = diagnosis
        order["domain_dimensions"] = list(design_stage.DOMAIN_DIMENSIONS)
    elif stage == "expansion":
        design = _result(run_dir, "design")
        order["domain_model"] = design["domain_model"]
        packets = expansion_packet_states(run_dir, run, source_state, design)
        if packets:
            uses: dict[str, list[str]] = {}
            for p in packets:
                for name in {i for t in p["scope"]["related_tests"] for i in t["identifiers"]}:
                    uses.setdefault(name, []).append(p["packet"])
            order["design_result_file"] = str(run_dir / "stages" / "design.result.json")
            order["expansion_packets"] = {
                "packets": [{"packet": p["packet"], "sources": p["sources"], "tests": len(p["scope"]["tests"]),
                             "related_tests": len(p["scope"]["related_tests"]), "fragment": p["fragment"]} for p in packets],
                "rules_across_packets": [{"identifier": i, "packets": uses[i]} for i in sorted(uses) if len(uses[i]) > 1],
                "steps": [
                    "For each packet not VALID: python scripts/stage_packet.py --run <run> --packet <P> gives its frozen "
                    "Test Cases, their claims, its use cases and the tests of other packets for the rules it cites.",
                    "Evaluate every dimension and both checklists for that packet and preflight the fragment: "
                    "python scripts/pipeline.py submit --run <run> --stage expansion --check --batch <P> --file <fragment>. "
                    "Prefix new keys with the packet (P03-...).",
                    "python scripts/pipeline.py expansion-merge --run <run> --out <expansion.json> joins the VALID "
                    "fragments: every candidate kept, each dimension evaluated once.",
                    "Then reconcile centrally: remove what two packets both propose; add what only the whole suite "
                    "shows (rules_across_packets, journeys across features, test_assets, guidance); submit expansion "
                    "whole through every gate.",
                ]}
        else:
            order["frozen_tests"] = [_expansion_test(t) for t in design["tests"]]
            order["claims"] = [_expansion_claim(c) for c in design["claims"]]
        order["dimensions"] = list(expansion_stage.DIMENSIONS)
        order["operator_error_patterns"] = expansion_stage.OPERATOR_PATTERNS
        order["failure_surfaces"] = expansion_stage.FAILURE_SURFACES
        if not packets:
            order["use_cases"] = [e for e in source_state["authority_index"] if e["kind"] == "USE_CASE"]
        order["test_assets"] = source_state["test_assets"]
    elif stage == "procedures":
        # Lightweight, already-indexed context: the model writes procedures from these
        # slices and targeted lookups instead of rereading the corpus per Test Case.
        tests = _all_tests(run_dir)
        if run_packets(run_dir, run, source_state):
            order["tests_by_batch"] = ("python scripts/stage_packet.py --run <run> --packet <family> gives the tests of "
                                       "one batch with their claims, authority excerpts and sources")
        else:
            order["evidence_index"] = [{k: r[k] for k in ("path", "role")} for r in source_state["records"]
                                       if r["role"] != "FUNCTIONAL_AUTHORITY" and r["status"] in {"READ", "TRANSCRIBED"}]
            order["tests"] = procedure_tests(run_dir, source_state, tests)
        batches: dict[str, list[str]] = {}
        for t in tests:
            batches.setdefault(t["family"], []).append(t["id"])
        order["batches"] = [{"family": family, "tests": ids} for family, ids in batches.items()]
    path = run_dir / "work-order.json"
    write_json(path, order)
    return path


def _expansion_test(test: dict[str, Any]) -> dict[str, Any]:
    return {k: test[k] for k in ("id", "key", "title", "family", "actor", "state", "trigger", "expected",
                                 "failure_domain", "claim_keys")}


def _expansion_claim(claim: dict[str, Any]) -> dict[str, Any]:
    return {k: claim[k] for k in ("key", "requirement_key", "text", "destination", "identifiers")}


def procedure_tests(run_dir: Path, source_state: dict[str, Any], tests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What a procedures writer needs of each Test Case: its intent, its claims and the authority behind them."""
    claims = {c["id"]: c["text"] for c in _result(run_dir, "design")["claims"]}
    excerpts = {normalize_identifier(e["identifier"]): (e["identifier"], e["excerpt"][:400])
                for e in source_state["authority_index"]}
    return [{
        **{k: t.get(k) for k in ("id", "key", "basis", "title", "objective", "actor", "state", "trigger",
                                 "expected", "failure_domain", "dimension", "family")},
        "claims": [claims[c] for c in t["claims"] if c in claims],
        "authority_excerpts": dict(excerpts[i] for i in t["identifiers"] if i in excerpts),
    } for t in tests]


# --- CLI -----------------------------------------------------------------------------

def _parse_mapping(values: list[str], label: str) -> list[tuple[str, str]]:
    pairs = []
    for value in values or []:
        key, separator, item = value.rpartition("=")
        if not separator or not key or not item:
            raise SystemExit(f"{label} must look like PATH=VALUE: {value}")
        pairs.append((key, item))
    return pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="lock scope, plan source readers and issue the first work order")
    start.add_argument("--workspace", required=True, type=Path)
    start.add_argument("--source", action="append", required=True, help="SELECTOR=ROLE (repeatable)")
    start.add_argument("--artifact-root", required=True, type=Path)
    start.add_argument("--run-id", required=True)
    start.add_argument("--locale")
    start.add_argument("--request", default="")
    start.add_argument("--transcription", action="append", default=[], help="SOURCE=TEXT_FILE for unreadable sources")
    start.add_argument("--id-pattern")
    start.add_argument("--formats", help="HTML,JSON,MARKDOWN,DIAGNOSTICS,OPERATIONAL,REGISTER (default HTML,JSON,MARKDOWN)")
    start.add_argument("--diagnostics", action="store_true")
    start.add_argument("--order", action="append", default=[], help="comma-separated selectors read as one ordered group (repeatable)")
    start.add_argument("--reading-strategy", choices=("MULTI_AGENT_PER_SOURCE", "MULTI_AGENT_BATCHED", "SEQUENTIAL"),
                       help="default MULTI_AGENT_PER_SOURCE; SEQUENTIAL disables the default multi-agent reading plan")
    start.add_argument("--reading-model", help="preferred lightweight worker model, e.g. haiku")
    start.add_argument("--reading-concurrency", type=int, help="bounded concurrent reading tasks")
    start.add_argument("--supersedes", help="an earlier run id this run explicitly revises (never modified)")
    start.add_argument("--derive-from", help="T09: a VALIDATED run of the same selection with another profile; "
                                             "reuses its stages before the first one the profile change affects")
    start.add_argument("--stage-model", action="append", default=[], metavar="STAGE=MODEL",
                       help="request a model for a model stage (design, expansion, procedures); repeatable")
    submit = commands.add_parser("submit", help="submit one model stage payload")
    submit.add_argument("--run", required=True, type=Path)
    submit.add_argument("--stage", required=True, choices=sorted(MODEL_STAGES))
    submit.add_argument("--check", action="store_true",
                        help="preflight: run the same validation and record nothing (exit 1 with every problem)")
    submit.add_argument("--patch", action="store_true",
                        help="the files carry only repaired items: merge them into the last refused or checked "
                             "payload of this stage (by key/test/id; remove: {field: [ids]}) and validate it whole")
    submit.add_argument("--file", required=True, type=Path, action="append",
                        help="stage payload; repeat to merge batch files (e.g. one per Scenario Family)")
    submit.add_argument("--batch", action="append", default=[], metavar="FAMILY_OR_ID",
                        help="with --check in procedures: preflight one parallel worker's Scenario Family (or ids); "
                             "repeatable; records nothing")
    submit.add_argument("--executed-by", metavar="MODEL", help="the model that actually ran this stage (recorded)")
    submit.add_argument("--agents", type=int, help="with --executed-by: how many agents ran it")
    submit.add_argument("--input-tokens", type=int, help="with --executed-by: input tokens the host reported (never estimate)")
    submit.add_argument("--output-tokens", type=int, help="with --executed-by: output tokens the host reported")
    final = commands.add_parser("finalize", help="validate, persist canonical state and publish")
    final.add_argument("--run", required=True, type=Path)
    final.add_argument("--formats", help="defaults to the formats requested at start")
    final.add_argument("--baseline", type=Path, help="benchmark-only historical baseline")
    again = commands.add_parser("render", help="re-render a validated run from canonical state")
    again.add_argument("--run", type=Path, help="default: the current validated run of --output-dir")
    again.add_argument("--output-dir", type=Path, help="artifact root holding .ftd/current-run.json (default ./ftd-output)")
    again.add_argument("--formats", default=",".join(DEFAULT_FORMATS))
    for name in ("status", "verify", "reading-reconcile"):
        sub = commands.add_parser(name)
        sub.add_argument("--run", required=True, type=Path)
    for name, what in (("design-merge", "Design"), ("expansion-merge", "Expansion")):
        merge = commands.add_parser(name, help=f"join the valid packet fragments into one {what} payload")
        merge.add_argument("--run", required=True, type=Path)
        merge.add_argument("--out", required=True, type=Path)
    reader = commands.add_parser("reading-submit", help="record source-reader results (repeatable --file)")
    reader.add_argument("--run", required=True, type=Path)
    reader.add_argument("--file", required=True, type=Path, action="append")
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            result = start_run(
                workspace=args.workspace,
                sources_selected=[{"path": path, "role": role} for path, role in _parse_mapping(args.source, "--source")],
                artifact_root=args.artifact_root, run_id=args.run_id, locale=args.locale,
                request_text=args.request, transcriptions=dict(_parse_mapping(args.transcription, "--transcription")),
                id_pattern=args.id_pattern, formats=args.formats, diagnostics=args.diagnostics,
                source_order=[group.split(",") for group in args.order],
                reading={"strategy": args.reading_strategy, "worker_model": args.reading_model,
                        "concurrency": args.reading_concurrency}, supersedes=args.supersedes, derive_from=args.derive_from,
                stage_models=execution_policy.parse_pairs(args.stage_model),
            )
        elif args.command == "submit":
            if (args.agents, args.input_tokens, args.output_tokens) != (None, None, None) and not args.executed_by:
                parser.error("--agents and token counts need --executed-by")
            payload = merge_payloads([read_json(path) for path in args.file])
            if args.patch:
                draft = draft_path(args.run, args.stage)
                if not draft.is_file():
                    parser.error(f"--patch needs an earlier refused or checked payload of {args.stage} ({draft})")
                payload = patch_payload(read_json(draft), payload)
            if args.batch and (not args.check or args.patch):
                parser.error("--batch preflights one worker's unit: use it with --check and without --patch")
            result = submit_stage(args.run, args.stage, payload,
                                  check=args.check, batch=args.batch or None,
                                  execution={"model": args.executed_by, "agents": args.agents,
                                             "input_tokens": args.input_tokens, "output_tokens": args.output_tokens}
                                  if args.executed_by else None)
        elif args.command == "finalize":
            result = finalize_run(args.run, args.formats, read_json(args.baseline) if args.baseline else None)
            result.pop("metrics", None)
        elif args.command == "render":
            result = render_run(resolve_run(args.run, args.output_dir), args.formats.split(","))
            result.pop("files", None)
        elif args.command == "status":
            result = status(args.run)
        elif args.command == "reading-submit":
            loaded = [read_json(path) for path in args.file]
            result = submit_reading(args.run, [r for item in loaded for r in (item.get("results") if "results" in item else [item])])
        elif args.command == "reading-reconcile":
            result = reconcile_reading(args.run)
        elif args.command == "design-merge":
            result = merge_design_packets(args.run, args.out)
        elif args.command == "expansion-merge":
            result = merge_expansion_packets(args.run, args.out)
        else:
            verify_manifest(args.run)
            result = {"verified": True}
    except (StageError, IntegrityError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        if isinstance(exc, StageError) and args.command == "submit" and draft_path(args.run, args.stage).is_file():
            hint = items_named(read_json(draft_path(args.run, args.stage)), exc.errors)
            print(json.dumps({"draft": str(draft_path(args.run, args.stage)), "items_named_in_errors": hint,
                              "repair": "resubmit only the repaired items with --patch"}, ensure_ascii=False,
                             indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
