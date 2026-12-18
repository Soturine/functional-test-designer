#!/usr/bin/env python3
"""/ftd-azure-publish: the only FTD command that can write to Azure DevOps.

Two explicit phases over the local `/ftd-azure` package (which itself never connects):

  --prepare  authenticates, reads the explicitly named organization/project/plan and writes a
             local `publication-plan.json` (CREATE/UPDATE/UNCHANGED/CONFLICT/SKIPPED, suites and
             placements). It performs zero remote writes.
  --apply    reopens that plan, checks the FTD package and canonical digests, revalidates the
             exact target and remote versions, shows what will be written and writes only after
             explicit approval (the typed phrase `PUBLISH <project> / <plan>`, or --approved).

Publication v1 is non-destructive: no delete, no suite-membership removal, no overwrite of
unmanaged or remotely changed Test Cases. v2.7.0 adds, each only when asked and approved, a new
Test Plan (--create-plan), Tests/Tested By links to mapped requirements (--link-requirements),
suite label renames (--rename-suites) and the rebase of a remote edit that touched no field FTD
manages (--rebase-unmanaged). Every write is journaled before and after it happens
(integration-state/azure-devops-receipts.jsonl), the mapping is saved after each write, and a
CREATE whose result was lost is recovered by its ftd-key instead of repeated. Credentials are
runtime-only and never written anywhere. All Azure specifics live in
integrations/azure_devops.py; this module only ties them to a finalized FTD run.
"""

from __future__ import annotations

import contextlib
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import json  # noqa: E402

from common import artifact_root_of, detach_hard_link, file_digest, read_json, stable_digest, write_json  # noqa: E402
import azure_export  # noqa: E402
import pipeline  # noqa: E402
from integrations.azure_devops import (  # noqa: E402
    AzureCliCredential, EnvironmentCredential, InteractiveCredential, PublicationError, RestAzureRemote,
    apply_publication_plan, approval_phrase, build_publication_plan, check_plan_seal, seal_plan, load_integration_state,
    persist_integration_state, publication_preview, record_verification, recovery_preview, verify_publication,
)

# --strict (PM-31): a stable exit status per outcome for automation. Without it the documented
# legacy behavior stays: 0 whenever the command itself completed, 1 for an error.
EXIT_OK, EXIT_ERROR, EXIT_NEEDS_DECISION, EXIT_NOT_APPLIED, EXIT_MISMATCH, EXIT_INCOMPLETE = 0, 1, 3, 4, 5, 6


def outcome_exit_code(phase: str, result: dict[str, Any]) -> int:
    """The strict exit status of a completed phase. A zero proves only what the phase checks:
    prepare = no conflict or pending review in the plan; apply = every write done; verify = every
    managed field and membership read back equal. A non-zero apply may still have written."""
    if phase == "prepare":
        summary = result.get("summary", {})
        return EXIT_NEEDS_DECISION if summary.get("conflicts") or summary.get("review_required") else EXIT_OK
    if phase == "recover":  # every journaled write proven and recorded, or nothing to recover
        unresolved = {k: v for k, v in result.get("summary", {}).items() if k not in {"CONVERGED", "RECOVERABLE", "NOT_APPLIED"}}
        if unresolved:
            return EXIT_NEEDS_DECISION
        return EXIT_OK if result.get("status") in {"RECOVERED", "NOTHING_TO_RECOVER"} else EXIT_NOT_APPLIED
    if phase == "apply":
        status = result.get("status")
        return EXIT_OK if status == "APPLIED" else (EXIT_NEEDS_DECISION if status == "CONFLICTS" else EXIT_NOT_APPLIED)
    status = result.get("status")
    return {"VERIFIED": EXIT_OK, "INCOMPLETE": EXIT_INCOMPLETE}.get(status, EXIT_MISMATCH)


LOCK_FILE = "azure-devops.lock"


@contextlib.contextmanager
def state_lock(run_dir: Path, purpose: str) -> Iterator[None]:
    """One writer of a run's integration state at a time (PM-40 / H06): apply, verify and recover.
    An existing lock is never taken over or removed automatically: whether its holder still runs
    cannot be proven portably, and adopting another writer's state is exactly the risk."""
    path = Path(run_dir) / "integration-state" / LOCK_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        holder = path.read_text(encoding="utf-8", errors="replace").strip() or "unknown"
        raise PublicationError("STATE_LOCKED", f"another publication holds {path} ({holder}); if no publisher is "
                                               "running for this run, delete that file and retry") from None
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(json.dumps({"pid": os.getpid(), "host": platform.node(), "purpose": purpose,
                                 "since": datetime.now(timezone.utc).isoformat()}))
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def persisting(run_dir: Path, save: Any) -> Any:
    """A checkpoint that says what to do when the local state cannot be saved after a remote write:
    the write itself is journaled, so `--recover` can prove and record it (PM-39/40)."""
    def checkpoint(value: dict[str, Any]) -> None:
        try:
            save(value)
        except OSError as error:
            raise PublicationError("STATE_PERSIST_FAILED", f"a remote write succeeded and is journaled, but the local "
                                   f"state could not be saved ({error}); nothing was lost: run --recover with this plan "
                                   "to preview, then --recover --approved to record it") from error
    return checkpoint


def recover(plan_path: Path, remote: Any, *, approved: bool = False) -> dict[str, Any]:
    """PM-39: preview (read-only) which journaled writes of this plan the local mapping misses and
    whether each is proven complete; with approval, record only the RECOVERABLE ones locally.
    Never writes remotely. Continue the remaining operations with a new prepare and approval."""
    plan_path = Path(plan_path)
    plan = read_json(plan_path)
    seal = check_applied_plan(plan_path, plan)
    run_dir = run_of_plan(plan_path, plan["source"]["run_id"])
    digest = file_digest(plan_path)
    with state_lock(run_dir, "recover"):
        mapping = azure_export.migrate_integration_state(load_integration_state(run_dir))
        receipts = [e for e in read_receipts(run_dir) if e.get("plan_digest") == digest]
        preview = recovery_preview(plan, remote, mapping, receipts)
        recoverable = [c for c in preview["cases"] if c["outcome"] == "RECOVERABLE"]
        status = "NOTHING_TO_RECOVER" if not recoverable else "PREVIEW"
        if recoverable and approved:
            annotate = lambda state: None  # noqa: E731
            if plan.get("operation") == "ADR_PUBLICATION_PLAN":
                import adr_azure
                annotate = adr_azure.lineage_annotator(plan_path)
            record = journal_for(run_dir, digest)
            for case in recoverable:
                mapping.setdefault("test_cases", {})[case["export_key"]] = dict(case["entry"])
            annotate(mapping)
            persist_integration_state(run_dir, mapping)
            for case in recoverable:
                record({"event": "DONE", "kind": "recover_mapping", "export_key": case["export_key"],
                        "work_item_id": int(case["work_item_id"]), "rev": case["entry"]["last_synchronized_version"]})
            status = "RECOVERED"
        result = {**preview, "status": status, "plan_seal": seal,
                  "remaining": "prepare again and approve to continue the other operations"}
        write_json(plan_path.with_name("publication-recovery.json"), result)
        return result


def _package_path(run_dir: Path) -> Path:
    return artifact_root_of(run_dir) / "output" / "azure" / "azure-export-package.json"


def receipts_path(run_dir: Path) -> Path:
    return Path(run_dir) / "integration-state" / "azure-devops-receipts.jsonl"


def read_receipts(run_dir: Path) -> list[dict[str, Any]]:
    """The append-only, hash-chained publication journal. A broken chain fails closed."""
    path = receipts_path(run_dir)
    if not path.is_file():
        return []
    events, previous = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("previous") != previous or event.get("digest") != stable_digest(
                {k: v for k, v in event.items() if k != "digest"}):
            raise PublicationError("RECEIPTS_CORRUPT", f"{path.name} was edited or truncated; inspect it before publishing")
        events.append(event)
        previous = event["digest"]
    return events


def check_applied_plan(plan_path: Path, plan: dict[str, Any]) -> str:
    """Verify and recover never write to Azure DevOps, and act on a plan that was applied. A plan
    sealed by prepare must match its seal. A plan prepared before the seal existed (v2.8.0) is
    accepted only when the hash-chained publication journal holds receipts for that exact file,
    which proves it is the plan that was applied, so an interrupted v2.8.0 publication can be
    verified and recovered without repeating any remote write. Apply always requires a seal."""
    if plan.get("plan_digest"):
        check_plan_seal(plan)
        return "SEALED"
    digest = file_digest(Path(plan_path))
    run_dir = run_of_plan(plan_path, plan["source"]["run_id"])
    if any(event.get("plan_digest") == digest for event in read_receipts(run_dir)):
        return "LEGACY_JOURNALED"
    check_plan_seal(plan)  # raises PLAN_UNBOUND: nothing proves this unsealed plan was applied
    return "UNREACHABLE"


def snapshot_for(plan_path: Path) -> Any:
    """PM-11: a writer of the pre-apply snapshot of one plan. The first snapshot of a plan is the
    true prior state and is never overwritten; failing to keep it stops apply before any write."""
    def write(snapshot: dict[str, Any]) -> None:
        path = Path(plan_path).with_name(f"publication-snapshot-{str(snapshot.get('plan_digest'))[:12]}.json")
        if path.exists():
            return
        try:
            from integrations.azure_devops import _now
            write_json(path, {**snapshot, "taken_at": _now()})
        except OSError as exc:
            raise PublicationError("SNAPSHOT_FAILED", f"the pre-apply snapshot could not be saved ({exc}); "
                                                      "nothing was written") from exc
    return write


def journal_for(run_dir: Path, plan_digest: str) -> Any:
    path = receipts_path(run_dir)
    events = read_receipts(run_dir)
    state = {"previous": events[-1]["digest"] if events else None}

    def record(event: dict[str, Any]) -> None:
        from integrations.azure_devops import _now
        entry = {**event, "plan_digest": plan_digest, "at": _now(), "previous": state["previous"]}
        entry["digest"] = stable_digest(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        detach_hard_link(path)
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
        state["previous"] = entry["digest"]
    return record


def uncertain_creates(run_dir: Path) -> list[str]:
    """Export keys whose CREATE was started but never confirmed (lost response, interruption)."""
    pending: set[str] = set()
    for event in read_receipts(run_dir):
        key = event.get("export_key")
        if not key:
            continue
        if event["event"] == "INTENT" and event.get("kind") == "create_test_case":
            pending.add(key)
        elif event["event"] == "DONE" and event.get("kind") in {"create_test_case", "update_test_case", "adopt_test_case",
                                                                  "recover_mapping"}:
            pending.discard(key)  # confirmed, or adopted by its ftd-key (PM-01: without a write)
    return sorted(pending)


def _canonical_digest(run_dir: Path) -> str | None:
    return pipeline.read_canonical(run_dir / "canonical-suite.json").get("semantic_fingerprint")


def run_of_plan(plan_path: Path, run_id: str) -> Path:
    """The run a publication plan belongs to, from where the plan *is*
    (`<root>/output/azure/` or `<root>/output/adr/<id>/azure/`), never from the absolute run_dir
    recorded in it: a plan inside a copied artifact root applies that root's state."""
    plan_path = Path(plan_path).absolute()
    output = next((parent for parent in plan_path.parents if parent.name == "output"), None)
    if output is None:
        raise PublicationError("PLAN_LOCATION", f"{plan_path} is not inside an artifact root's output folder")
    if not run_id or any(part in str(run_id) for part in ("/", "\\", "..")):
        raise PublicationError("PLAN_LOCATION", f"unsafe run id {run_id!r} in the plan")
    return pipeline._owned_run(output.parent / ".ftd" / "runs" / str(run_id))


def prepare(run_dir: Path, target: dict[str, Any], remote: Any, *, include_needs_review: bool = True,
            include_blocked: bool = True, adr: str | None = None, review: dict[str, str] | None = None,
            selection: str = "delta", layout: str = "grouped", case_context: bool = False,
            question_details: bool = False, publish_consolidated: bool = False,
            procedure_notes: bool = False, localized_context: bool = False, **reconcile: Any) -> dict[str, Any]:
    """Read-only: resolve the explicit target and write the local publication plan. With `adr`,
    the plan covers that finalized ADR round's delta, or with `selection="effective"` the complete
    effective suite after it (first publication after several rounds). `layout` is `grouped` or
    `root-only` for any selection."""
    run_dir = Path(run_dir).resolve()
    if adr:
        import adr_azure
        return adr_azure.prepare_adr(run_dir, adr, target, remote, review_decisions=review, selection=selection,
                                     layout=layout, case_context=case_context, question_details=question_details,
                                     procedure_notes=procedure_notes, localized_context=localized_context, **reconcile)
    if case_context or question_details or procedure_notes or localized_context:
        raise PublicationError("OPTIONS_REQUIRE_ADR", "without --adr, pass context flags to /ftd-azure")
    if selection != "delta":
        raise PublicationError("SELECTION_UNSUPPORTED", "--selection effective needs --adr <finalized round>; the "
                                                        "canonical suite is published without --adr")
    package_path = _package_path(run_dir)
    if not package_path.is_file():
        raise PublicationError("PACKAGE_MISSING", "run /ftd-azure first: the publisher consumes its local package")
    package = read_json(package_path)
    run = read_json(run_dir / "run.json")
    run_id = run["run_id"]
    if package["source_run"]["run_id"] != run_id or package["source_run"].get("canonical_digest") != _canonical_digest(run_dir):
        raise PublicationError("PACKAGE_STALE", "the local package was not built from this run's current canonical suite")
    consolidated = [c["export_key"] for c in package["test_cases"] if c.get("consolidation")]
    if consolidated and not publish_consolidated:  # front T: compact publication is an explicit choice
        raise PublicationError("CONSOLIDATED_REQUIRES_OPT_IN", f"{len(consolidated)} consolidated Test Case(s) (one "
                               "execution judged as several checks, one result per step): pass --publish-consolidated "
                               "to publish them, after checking that your runner records a result per step")
    mapping = azure_export.migrate_integration_state(load_integration_state(run_dir))
    source = {"run_id": run_id, "run_dir": str(run_dir), "package_path": str(package_path),
              "package_digest": file_digest(package_path), "canonical_digest": package["source_run"].get("canonical_digest")}
    plan = build_publication_plan(package, mapping, remote, target, source, include_needs_review=include_needs_review,
                                  include_blocked=include_blocked, uncertain_keys=uncertain_creates(run_dir),
                                  layout=layout, output_locale=run.get("output_locale", "en"), **reconcile)
    destination = package_path.parent / "publication-plan.json"
    write_json(destination, seal_plan(plan))
    return {"plan": str(destination), "summary": plan["summary"], "preview": publication_preview(plan),
            "approval_phrase": approval_phrase(plan), "remote_writes": 0}


def apply(plan_path: Path, remote: Any, *, confirmation: str | None = None, approved: bool = False) -> dict[str, Any]:
    """Write the prepared plan after digest, target and version checks and explicit approval."""
    plan = read_json(Path(plan_path))
    check_plan_seal(plan)
    with state_lock(run_of_plan(plan_path, plan["source"]["run_id"]), "apply"):
        if plan.get("operation") == "ADR_PUBLICATION_PLAN":
            import adr_azure
            return adr_azure.apply_adr(Path(plan_path), remote, confirmation=confirmation, approved=approved)
        return _apply_canonical(plan_path, plan, remote, confirmation=confirmation, approved=approved)


def _apply_canonical(plan_path: Path, plan: dict[str, Any], remote: Any, *, confirmation: str | None,
                     approved: bool) -> dict[str, Any]:
    source = plan["source"]
    run_dir = run_of_plan(plan_path, source["run_id"])
    package_path = _package_path(run_dir)
    if not package_path.is_file() or file_digest(package_path) != source["package_digest"]:
        raise PublicationError("PACKAGE_CHANGED", "the FTD package changed since prepare; prepare again")
    if _canonical_digest(run_dir) != source["canonical_digest"]:
        raise PublicationError("CANONICAL_CHANGED", "the canonical suite changed since prepare; prepare again")
    mapping = azure_export.migrate_integration_state(load_integration_state(run_dir))
    result = apply_publication_plan(plan, remote, mapping, confirmation=confirmation, approved=approved,
                                    journal=journal_for(run_dir, file_digest(Path(plan_path))),
                                    snapshot=snapshot_for(Path(plan_path)),
                                    checkpoint=persisting(run_dir, lambda value: persist_integration_state(run_dir, value)))
    if result["status"] == "APPLIED":
        persist_integration_state(run_dir, result.pop("mapping"))
    record = {key: value for key, value in result.items() if key != "mapping"}
    write_json(Path(plan_path).with_name("publication-result.json"), {**record, "target": plan["target"]})
    return record


def verify(plan_path: Path, remote: Any) -> dict[str, Any]:
    """Read-back after apply: every managed field and placement of the plan against the remote.
    Writes `publication-verification.json` next to the plan; performs no remote write."""
    plan = read_json(Path(plan_path))
    seal = check_applied_plan(Path(plan_path), plan)
    run_dir = run_of_plan(plan_path, plan["source"]["run_id"])
    with state_lock(run_dir, "verify"):
        mapping = azure_export.migrate_integration_state(load_integration_state(run_dir))
        report = {**verify_publication(plan, remote, mapping), "plan_seal": seal}
        write_json(Path(plan_path).with_name("publication-verification.json"), {**report, "target": plan["target"]})
        # local only: the next Prepare must see an unresolved read-back failure (PM-31)
        persist_integration_state(run_dir, record_verification(mapping, report, plan, file_digest(Path(plan_path))))
    return report


def remote_for(organization: str, auth: str) -> RestAzureRemote:
    """Credentials are chosen by the user at runtime; nothing about them is persisted."""
    if auth == "azure-cli":
        credential: Any = AzureCliCredential()
    elif auth == "interactive":
        credential = InteractiveCredential()
    elif auth.startswith("env:") and len(auth) > 4:
        credential = EnvironmentCredential(auth[4:])
    else:
        raise PublicationError("CREDENTIAL_REQUIRED", "choose --auth azure-cli, interactive or env:<VARIABLE>")
    return RestAzureRemote(organization, credential)


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--prepare", action="store_true", help="read the target and write publication-plan.json (no writes)")
    phase.add_argument("--apply", type=Path, metavar="PLAN", help="apply a prepared publication-plan.json")
    phase.add_argument("--verify", type=Path, metavar="PLAN",
                       help="read back an applied publication-plan.json: every managed field and placement (no writes)")
    phase.add_argument("--recover", type=Path, metavar="PLAN",
                       help="after an interrupted apply: preview which journaled writes are proven complete (no writes); "
                            "with --approved, record them in the local state only (PM-39)")
    parser.add_argument("--run", type=Path, help="finalized run (with --prepare); default: the current validated run")
    parser.add_argument("--output-dir", type=Path, help="artifact root holding .ftd/current-run.json (default ./ftd-output)")
    parser.add_argument("--organization", help="organization URL, e.g. https://dev.azure.com/<org>")
    parser.add_argument("--project", help="project id or exact name")
    parser.add_argument("--plan", help="Test Plan id or exact name")
    parser.add_argument("--root-suite", help="optional destination suite id or exact name")
    parser.add_argument("--auth", default="", help="azure-cli | interactive | env:<VARIABLE>")
    parser.add_argument("--approved", action="store_true", help="explicit non-interactive approval (with --apply)")
    parser.add_argument("--adr", metavar="ADR_ID", help="with --prepare: publish this finalized ADR round (see --selection)")
    parser.add_argument("--selection", choices=("delta", "effective"), default="delta",
                        help="with --adr: only the round's changes (delta, default) or the complete effective suite "
                             "after it (effective: every active case at its current definition)")
    parser.add_argument("--layout", choices=("grouped", "root-only"), default="grouped",
                        help="grouped: one suite per FTD group (default); root-only: no suites, every case once in "
                             "the plan root or --root-suite")
    parser.add_argument("--case-context", action="store_true",
                        help="with --prepare and --adr: publish priority rationale, readiness, Findings and evidence")
    parser.add_argument("--question-details", action="store_true",
                        help="with --prepare and --adr: publish current open Question text and blocking state")
    parser.add_argument("--procedure-notes", action="store_true",
                        help="with --prepare and --adr: add procedure notes to the Azure description (PM-14)")
    parser.add_argument("--localized-context", action="store_true",
                        help="with --prepare and --adr: use the run language for the Azure description (PM-27)")
    parser.add_argument("--review", action="append", default=[], metavar="TC=UPDATE_SAME_TEST_CASE",
                        help="with --adr: the human decision for an executed Test Case (repeatable)")
    parser.add_argument("--create-plan", action="store_true", help="with --prepare: create --plan if no plan has that name")
    parser.add_argument("--link-requirements", action="store_true",
                        help="with --prepare: add Tests/Tested By links to requirement Work Items mapped in /ftd-azure")
    parser.add_argument("--rename-suites", action="store_true", help="with --prepare: rename a suite whose FTD label changed")
    parser.add_argument("--rebase-unmanaged", action="store_true",
                        help="with --prepare: accept a remote edit that touched no field FTD manages instead of a conflict")
    parser.add_argument("--setup-step", action="store_true",
                        help="with --prepare: a first runner step shows the preconditions and test data (PM-32)")
    parser.add_argument("--title-reason", action="store_true",
                        help="with --prepare: a REVIEW/BLOCKED/EXPLORATORY title ends with why, from its blocking "
                             "questions or declared gaps (PM-35)")
    parser.add_argument("--wrapped-metadata", action="store_true",
                        help="with --prepare: write the FTD metadata JSON one key per line instead of one long line (PM-37)")
    parser.add_argument("--publish-consolidated", action="store_true",
                        help="with --prepare: publish consolidated Test Cases (front T), one result per step in the runner")
    parser.add_argument("--strict", action="store_true",
                        help="exit non-zero unless the phase fully succeeded: 3 conflict/review, 4 not applied, "
                             "5 read-back mismatch, 6 incomplete (1 stays an error)")
    args = parser.parse_args(argv)
    try:
        has_context = args.case_context or args.question_details or args.procedure_notes or args.localized_context
        if has_context and not (args.prepare and args.adr):
            raise PublicationError("OPTIONS_REQUIRE_ADR", "publication context flags need --prepare and --adr; "
                                   "for canonical cases, pass them to /ftd-azure")
        prepare_only = [flag for flag, value in (
            ("--adr", args.adr), ("--review", args.review), ("--create-plan", args.create_plan),
            ("--link-requirements", args.link_requirements), ("--rename-suites", args.rename_suites),
            ("--rebase-unmanaged", args.rebase_unmanaged), ("--publish-consolidated", args.publish_consolidated),
            ("--setup-step", args.setup_step), ("--title-reason", args.title_reason),
            ("--wrapped-metadata", args.wrapped_metadata)) if value]
        if prepare_only and not args.prepare:  # the plan already fixed these; never silently ignored (PM-06)
            raise PublicationError("OPTIONS_REQUIRE_PREPARE", f"{', '.join(prepare_only)} only take effect with "
                                   "--prepare; prepare again with them, then apply the new plan")
        if args.prepare:
            missing = [flag for flag, value in (("--organization", args.organization), ("--project", args.project),
                                                ("--plan", args.plan)) if not value]
            try:
                run_dir = pipeline.resolve_run(args.run, args.output_dir)
            except pipeline.IntegrityError as exc:
                missing.insert(0, f"--run ({exc})")
            if args.selection == "effective" and not args.adr:
                missing.append("--adr (--selection effective publishes a finalized ADR round's effective suite)")
            if missing:
                raise PublicationError("TARGET_REQUIRED", f"--prepare needs {', '.join(missing)}; the destination is "
                                                          "never guessed")
            # Which suite would be published is shown before any credential or remote call.
            print(f"Run: {run_dir.name}\nCanonical digest: {_canonical_digest(run_dir)}")
            review = dict(item.split("=", 1) for item in args.review if "=" in item)
            result = prepare(run_dir, {"organization": args.organization, "project": args.project, "plan": args.plan,
                                       "root_suite": args.root_suite, "create_plan": args.create_plan},
                             remote_for(args.organization, args.auth), adr=args.adr, review=review,
                             selection=args.selection, layout=args.layout, case_context=args.case_context,
                             question_details=args.question_details, link_requirements=args.link_requirements,
                             rename_suites=args.rename_suites, rebase_unmanaged=args.rebase_unmanaged,
                             publish_consolidated=args.publish_consolidated, procedure_notes=args.procedure_notes,
                             localized_context=args.localized_context,
                             **({"setup_step": True} if args.setup_step else {}),
                             **({"title_reason": True} if args.title_reason else {}),
                             **({"wrapped_metadata": True} if args.wrapped_metadata else {}))
            print(result["preview"])
        elif args.recover:
            plan = read_json(args.recover)
            result = recover(args.recover, remote_for(plan["target"]["organization"]["url"], args.auth),
                             approved=args.approved)
        elif args.verify:
            plan = read_json(args.verify)
            result = verify(args.verify, remote_for(plan["target"]["organization"]["url"], args.auth))
        else:
            plan = read_json(args.apply)
            remote = remote_for(plan["target"]["organization"]["url"], args.auth)
            print(publication_preview(plan))
            confirmation = None
            if not args.approved and sys.stdin.isatty():
                confirmation = input(f"Type {approval_phrase(plan)!r} to publish: ").strip()
            result = apply(args.apply, remote, confirmation=confirmation, approved=args.approved)
    except (PublicationError, ValueError, OSError) as exc:
        print(json.dumps({"errors": [str(exc)]}, indent=2, ensure_ascii=False))
        return 1
    phase = "prepare" if args.prepare else ("verify" if args.verify else ("recover" if args.recover else "apply"))
    code = outcome_exit_code(phase, result)
    print(json.dumps({**{k: v for k, v in result.items() if k != "preview"}, "strict_exit_code": code},
                     indent=2, ensure_ascii=False, default=str))
    return code if args.strict else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
