#!/usr/bin/env python3
"""Preview-first, idempotent Azure DevOps Test Plans adapter contract."""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ElementTree
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol

from common import fixture_details, locale_language, stable_digest, variant_oracle_text, write_text_atomic


class AzureTransport(Protocol):
    def create_test_case(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    def update_test_case(self, external_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...


def _hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Bumped when the Work Item representation changes in a way the fields alone would not show.
AZURE_WORK_ITEM_CONTRACT_VERSION = 2


def publication_hash(payload: dict[str, Any], export_key: str, *, step_text: str = "html") -> str:
    """The synchronization hash of what Azure actually receives — the emitted Work Item fields —
    not of the internal payload, so any change in the published representation reads as UPDATE
    and an unchanged one stays UNCHANGED. `step_text="legacy"` only recognizes a hash written
    before the step-text escaping fix (see work_item_fields)."""
    return _hash({"contract_version": AZURE_WORK_ITEM_CONTRACT_VERSION,
                  "fields": work_item_fields(payload, export_key, step_text=step_text)})


def map_test_case(case: dict[str, Any]) -> dict[str, Any]:
    """Map portable Test Plan concepts plus the execution context an executor needs to run
    the case without the canonical suite at hand: its fixture definitions (test_data), its
    end state and cleanup, and whether state is restored by the case itself or by a harness
    reset (state_contract). The canonical suite remains authoritative."""
    return {
        # front T: present only for a consolidated case (legacy payloads and hashes are unchanged)
        **({"consolidation": case["consolidation"]} if case.get("consolidation") else {}),
        "local_id": case["id"],
        "ftd_id": case.get("local_id") or str(case["id"]).rsplit(":", 1)[-1],
        "title": case["title"],
        "priority": case["priority"],
        "preconditions": list(case.get("preconditions") or []),
        "test_data": [dict(row) for row in case.get("test_data") or []],
        "steps": [
            {"action": step["action"], "expected_result": step.get("expected_result")}
            for step in case.get("steps", [])
        ],
        "postconditions": list(case.get("postconditions") or []),
        "cleanup": list(case.get("cleanup") or []),
        "tags": list(case.get("tags", [])),
        "trace_refs": {
            "requirements": list(case.get("requirement_refs", [])),
            "coverage_points": list(case.get("coverage_point_refs", [])),
            "related_test_cases": list(case.get("related_test_cases") or []),
        },
        "status": case["status"],
        **({"priority_reason": case["priority_reason"]} if case.get("priority_reason") else {}),
        **({"readiness_reasons": [dict(r) for r in case["readiness_reasons"]]} if case.get("readiness_reasons") else {}),
        "source_kind": case.get("source_kind", "CANONICAL"),
        "question_refs": list(case.get("question_refs") or []),
        **({"question_details": [dict(q) for q in case["question_details"]]} if case.get("question_details") else {}),
        **({"variant_rows": [dict(r) for r in case["variant_rows"]]} if case.get("variant_rows") else {}),
        **({"finding_details": [dict(f) for f in case["finding_details"]]} if case.get("finding_details") else {}),
        **({"evidence": list(case["evidence"])} if case.get("evidence") else {}),
        **({"procedure_notes": list(case["procedure_notes"])} if case.get("procedure_notes") else {}),
        **({"context_locale": case["context_locale"]} if case.get("context_locale") else {}),
        **({"blocking_question_refs": list(case["blocking_question_refs"])} if case.get("blocking_question_refs") else {}),
        **({"maintenance": dict(case["maintenance"])} if case.get("maintenance") else {}),
        "automation": {
            "suitability": case.get("automation_suitability"),
            "readiness": case.get("automation_readiness"),
            "readiness_blockers": list(case.get("readiness_blockers") or []),
            "layer": case.get("automation_layer"),
            "tool_hint": case.get("automation_tool_hint"),
        },
        "execution": {
            "state_contract": case.get("state_contract") or ("SELF_CLEANING" if case.get("cleanup") else "REQUIRES_FIXTURE_RESET"),
            **({"restoration": case["restoration"]} if case.get("restoration") else {}),
            "required_resources": list(case.get("required_resources") or []),
            "environment_requirements": list(case.get("environment_requirements") or []),
            "variants": [dict(v) for v in case.get("execution_variants") or []],
            "request_contract": dict(case["request_contract"]) if case.get("request_contract") else None,
        },
    }


RISK_SUITE_TAGS = (
    "negative", "operator-error", "adversarial", "resilience", "fault-injection",
    "recovery", "concurrency", "e2e", "cross-cutting", "security", "data-integrity",
)


def build_group_suite_mapping(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Azure Test Plan/Suite placement for arbitrary named groups.

    Each group is `{"suite": name, "suite_type": optional, "export_keys": [...]}`.
    One export key may belong to several groups without being cloned — this is the
    generic Azure-side placement mechanism `ftd-azure` uses for requirement-by-
    requirement organization, and the same one `build_suite_mapping` below uses for
    risk-tag static suites. Callers (e.g. azure_export.py) decide what a "group" means
    in their own domain; this function only owns the Azure suite-membership shape.
    """
    memberships: dict[str, list[dict[str, Any]]] = {}
    suite_members: dict[str, list[str]] = {}
    for group in groups:
        suite = group["suite"]
        for key in group.get("export_keys", []):
            memberships.setdefault(key, []).append(
                {"suite": suite, "suite_type": group.get("suite_type", "REQUIREMENT_BASED")}
            )
            suite_members.setdefault(suite, []).append(key)
    # Members keep the order the caller gave (e.g. operational flow); suites keep theirs too.
    return {
        "memberships": [{"local_id": key, "suites": suites} for key, suites in memberships.items()],
        "suite_members": {name: list(dict.fromkeys(keys)) for name, keys in suite_members.items()},
        "canonical_test_cases": len(memberships), "cloned_test_cases": 0,
    }


def build_suite_mapping(
    cases: list[dict[str, Any]],
    *,
    requirement_suite: str,
    risk_suites: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Place one canonical Test Case in several organizational views without cloning it.

    Azure DevOps suites are folders over the same work item. A requirement-backed
    case belongs to its requirement suite and may also appear in a risk-oriented
    static suite; the semantic Test Case is never duplicated to achieve that.
    """
    risk_suites = risk_suites or {tag: f"Operational {tag}" for tag in RISK_SUITE_TAGS}
    unsupported = sorted(set(risk_suites) - set(RISK_SUITE_TAGS))
    if unsupported:
        raise ValueError("Unsupported risk suite tags: " + ", ".join(unsupported))
    suites: dict[str, list[str]] = {}
    memberships: list[dict[str, Any]] = []
    for case in cases:
        local_id = str(case["id"])
        tags = [str(value).strip().casefold() for value in case.get("tags", [])]
        targets = []
        if case.get("requirement_refs"):
            targets.append({"suite": requirement_suite, "suite_type": "REQUIREMENT_BASED"})
        for tag in RISK_SUITE_TAGS:
            if tag in tags and tag in risk_suites:
                targets.append({
                    "suite": risk_suites[tag], "suite_type": "STATIC", "tag": tag,
                })
        if not targets:
            targets.append({"suite": requirement_suite, "suite_type": "REQUIREMENT_BASED"})
        for target in targets:
            suites.setdefault(target["suite"], []).append(local_id)
        memberships.append({
            "local_id": local_id,
            "requirement_refs": list(case.get("requirement_refs", [])),
            "suites": targets,
        })
    return {
        "requirement_suite": requirement_suite,
        "memberships": memberships,
        "suite_members": {name: sorted(dict.fromkeys(ids)) for name, ids in sorted(suites.items())},
        "canonical_test_cases": len({item["local_id"] for item in memberships}),
        "suite_placements": sum(len(item["suites"]) for item in memberships),
        "cloned_test_cases": 0,
    }


def is_blocked(status: Any) -> bool:
    """One rule for every surface: the legacy `BLOCKED` and every detailed `BLOCKED_*` status."""
    return str(status or "").startswith("BLOCKED")


def excluded_by_policy(status: Any, *, include_needs_review: bool, include_blocked: bool = True) -> str | None:
    """Planning inclusion is not execution eligibility: every status is published with its status
    visible unless the user deliberately excludes a whole class. A deliberate exclusion is always
    recorded with its reason, never a silent skip, and applies to every BLOCKED_* alike."""
    if is_blocked(status) and not include_blocked:
        return f"EXCLUDED_BLOCKED:{status}"
    if status == "NEEDS_REVIEW" and not include_needs_review:
        return "EXCLUDED_NEEDS_REVIEW"
    return None


def build_preview(
    cases: list[dict[str, Any]], mapping: dict[str, Any], *,
    project: str, plan: str, suite: str, include_needs_review: bool = False, include_blocked: bool = True,
    external_versions: dict[str, str] | None = None,
    suite_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    external_versions = external_versions or {}
    result: dict[str, Any] = {
        "target": {"project": project, "plan": plan, "suite": suite},
        "create": [], "update": [], "unchanged": [], "skipped": [], "conflicts": [],
    }
    if suite_mapping is not None:
        result["suite_mapping"] = suite_mapping
    entries = mapping.get("test_cases", {})
    for case in cases:
        payload = map_test_case(case)
        content_hash = publication_hash(payload, case["id"])
        reason = excluded_by_policy(case["status"], include_needs_review=include_needs_review,
                                    include_blocked=include_blocked)
        if reason:
            result["skipped"].append({"local_id": case["id"], "status": case["status"], "reason": reason})
            continue
        prior = entries.get(case["id"])
        candidate = {"local_id": case["id"], "content_hash": content_hash, "payload": payload}
        if not prior:
            result["create"].append(candidate)
        elif prior.get("content_hash") == content_hash:
            result["unchanged"].append({"local_id": case["id"], "external_id": prior["external_id"]})
        elif external_versions.get(prior["external_id"], prior.get("last_synchronized_version")) != prior.get("last_synchronized_version"):
            result["conflicts"].append({"local_id": case["id"], "external_id": prior["external_id"]})
        else:
            result["update"].append({**candidate, "external_id": prior["external_id"]})
    return result


def apply_preview(preview: dict[str, Any], transport: AzureTransport, *, approved: bool = False) -> list[dict[str, Any]]:
    if not approved:
        return []
    if preview["conflicts"]:
        raise ValueError("Resolve preview conflicts before external writes")
    results = [transport.create_test_case(item["payload"]) for item in preview["create"]]
    results.extend(transport.update_test_case(item["external_id"], item["payload"]) for item in preview["update"])
    return results


def write_fallback_export(root: Path, preview: dict[str, Any]) -> list[Path]:
    destination = root / "exports" / "azure-devops"
    destination.mkdir(parents=True, exist_ok=True)
    documents = {
        "import-plan.json": {"target": preview["target"], "operation": "preview-only"},
        "test-case-payloads.json": {"create": preview["create"], "update": preview["update"]},
        "mapping-preview.json": preview,
    }
    paths = []
    for name, document in documents.items():
        path = destination / name
        write_text_atomic(path, json.dumps(document, indent=2) + "\n")
        paths.append(path)
    return paths


def _integration_state_path(run_dir: Path) -> Path:
    return Path(run_dir) / "integration-state" / "azure-devops.json"


def persist_integration_state(run_dir: Path, state: dict[str, Any]) -> Path:
    """Persist non-secret idempotency metadata under the private run directory."""
    path = _integration_state_path(run_dir)
    write_text_atomic(path, json.dumps(state, indent=2) + "\n")
    return path


def load_integration_state(run_dir: Path) -> dict[str, Any]:
    """The read side of `persist_integration_state`; empty state when nothing was synced yet."""
    path = _integration_state_path(run_dir)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"test_cases": {}}


# --- guarded remote publication (v1: non-destructive) --------------------------------------
#
# `/ftd-azure` stays local. Only `/ftd-azure-publish` talks to Azure DevOps, in two phases:
# PREPARE reads the explicitly chosen target and writes a local publication plan (zero remote
# writes); APPLY revalidates that exact target and, only after explicit approval, creates or
# updates FTD-managed Test Cases, creates child static suites and adds suite placements. There
# is no delete, no removal, no plan creation and no overwrite of unmanaged or changed items.

PRIORITY_NUMBER = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
MANAGED_TAG = "ftd-managed"
READ_METHODS = ("organization", "list_projects", "list_test_plans", "list_suites", "list_suite_test_cases",
                "get_work_items", "list_plan_test_cases", "test_case_history",
                # v2.7.0 reconciliation reads (optional: a remote without them keeps the v2.6.0 behavior)
                "find_test_cases_by_key", "get_work_item_detail")
WRITE_METHODS = ("create_test_case", "update_test_case", "create_suite", "add_test_cases_to_suite",
                 # v2.7.0, each only on explicit opt-in and approval: Tests/Tested By link, new Test Plan,
                 # renamed suite label. Still no delete and no membership removal of any kind.
                 "add_requirement_link", "create_test_plan", "rename_suite")
TESTS_LINK = "Microsoft.VSTS.Common.TestedBy-Reverse"  # Test Case -> requirement ("Tests")


class AzureRemote(Protocol):
    """Read side of a remote Azure DevOps organization. Ids are Azure's immutable ids."""
    def organization(self) -> dict[str, Any]: ...  # {"url", "name"}
    def list_projects(self) -> list[dict[str, Any]]: ...  # [{"id", "name"}]
    def list_test_plans(self, project_id: str) -> list[dict[str, Any]]: ...  # [{"id", "name", "root_suite_id"}]
    def list_suites(self, project_id: str, plan_id: int) -> list[dict[str, Any]]: ...  # [{"id", "name", "parent_id"}]
    def list_suite_test_cases(self, project_id: str, plan_id: int, suite_id: int) -> list[int]: ...
    def get_work_items(self, project_id: str, ids: list[int]) -> dict[int, dict[str, Any]]: ...  # {id: {"id", "rev", "title", "tags"}}
    def list_plan_test_cases(self, project_id: str, plan_id: int) -> list[dict[str, Any]]: ...  # [{"id", "title"}]
    # Execution history of one Test Case in the plan, read-only (FTD ADR): {"executed", "results", "evidence"}
    def test_case_history(self, project_id: str, plan_id: int, work_item_id: int) -> dict[str, Any]: ...


class AzureRemoteWriter(AzureRemote, Protocol):
    """The only write operations publication v1 may perform. There is deliberately no delete."""
    def create_test_case(self, project_id: str, fields: dict[str, Any]) -> dict[str, Any]: ...  # {"id", "rev"}
    def update_test_case(self, project_id: str, work_item_id: int, fields: dict[str, Any], expected_rev: int) -> dict[str, Any]: ...
    def create_suite(self, project_id: str, plan_id: int, parent_suite_id: int, name: str) -> dict[str, Any]: ...  # {"id"}
    def add_test_cases_to_suite(self, project_id: str, plan_id: int, suite_id: int, work_item_ids: list[int]) -> None: ...
    # v2.7.0, opt-in only
    def add_requirement_link(self, project_id: str, test_case_id: int, requirement_id: int) -> dict[str, Any]: ...  # {"id", "rev"}
    def create_test_plan(self, project_id: str, name: str) -> dict[str, Any]: ...  # {"id", "root_suite_id"}
    def rename_suite(self, project_id: str, plan_id: int, suite_id: int, name: str) -> None: ...


class ReadOnlyRemote:
    """Exposes only the read methods of a remote, so a preparation cannot write even by mistake."""

    def __init__(self, remote: Any):
        self._remote = remote

    def __getattr__(self, name: str) -> Any:
        if name not in READ_METHODS:
            raise PermissionError(f"{name} is not available while preparing a publication (read-only)")
        return getattr(self._remote, name)

    def supports(self, name: str) -> bool:
        return name in READ_METHODS and callable(getattr(self._remote, name, None))


class PublicationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def _pick(items: list[dict[str, Any]], wanted: Any, kind: str) -> dict[str, Any]:
    """An explicit target: an exact id, or an exact name that exactly one item has. Never the
    first item, never the last used, never a near name."""
    if wanted in (None, ""):
        raise PublicationError("TARGET_REQUIRED", f"name the {kind} explicitly; available: {sorted(i['name'] for i in items)}")
    wanted_text = str(wanted)
    by_id = [i for i in items if str(i["id"]) == wanted_text]
    if len(by_id) == 1:
        return by_id[0]
    by_name = [i for i in items if i["name"] == wanted_text]
    if len(by_name) == 1:
        return by_name[0]
    if len(by_name) > 1:
        raise PublicationError("AMBIGUOUS_TARGET", f"{len(by_name)} {kind}s are named {wanted_text!r}; select one by id: "
                               f"{sorted(str(i['id']) for i in by_name)}")
    near = sorted(i["name"] for i in items if i["name"].casefold() == wanted_text.casefold())
    hint = f" (names differing only in case: {near})" if near else ""
    raise PublicationError("TARGET_NOT_FOUND", f"no {kind} has id or exact name {wanted_text!r}{hint}")


def resolve_target(remote: Any, target: dict[str, Any]) -> dict[str, Any]:
    organization = remote.organization()
    wanted = str(target.get("organization") or "").rstrip("/")
    if not wanted:
        raise PublicationError("TARGET_REQUIRED", "name the Azure DevOps organization explicitly")
    if wanted not in {str(organization.get("url", "")).rstrip("/"), str(organization.get("name", ""))}:
        raise PublicationError("TARGET_MISMATCH", f"connected to {organization.get('url')}, not {wanted}")
    project = _pick(remote.list_projects(), target.get("project"), "project")
    plans = remote.list_test_plans(project["id"])
    if target.get("create_plan") and target.get("plan") not in (None, "") and \
            not [p for p in plans if str(p["id"]) == str(target["plan"]) or p["name"] == str(target["plan"])]:
        # FTD-I06: an explicitly requested new Test Plan, created only by an approved apply
        if target.get("root_suite") not in (None, ""):
            raise PublicationError("TARGET_REQUIRED", "a Test Plan that does not exist yet has no root suite to name")
        return {"organization": {"url": str(organization.get("url", "")).rstrip("/"), "name": organization.get("name")},
                "project": {"id": project["id"], "name": project["name"]},
                "plan": {"id": None, "name": str(target["plan"]), "root_suite_id": None, "create": True},
                "root_suite": None}
    plan = _pick(plans, target.get("plan"), "test plan")
    root = None
    if target.get("root_suite") not in (None, ""):
        root = _pick(remote.list_suites(project["id"], plan["id"]), target["root_suite"], "suite")
    return {"organization": {"url": str(organization.get("url", "")).rstrip("/"), "name": organization.get("name")},
            "project": {"id": project["id"], "name": project["name"]},
            "plan": {"id": plan["id"], "name": plan["name"], "root_suite_id": plan.get("root_suite_id")},
            "root_suite": {"id": root["id"], "name": root["name"]} if root else None}


# Portable, filterable status tags: `FTD_STATUS:NEEDS_REVIEW`. Only values the case has are tagged.
STATUS_TAGS = (("FTD_STATUS", ("status",)), ("FTD_READINESS", ("automation", "readiness")),
               ("FTD_SUITABILITY", ("automation", "suitability")), ("FTD_LAYER", ("automation", "layer")),
               ("FTD_TOOL", ("automation", "tool_hint")))


def execution_status_lines(payload: dict[str, Any]) -> list[str]:
    """The FTD execution classification a reader of the Azure Test Case needs to see why it is (not)
    runnable. Questions stay detailed in the FTD report; only their ids travel here."""
    automation = payload.get("automation") or {}
    rows = (("Status", payload.get("status")), ("Source", payload.get("source_kind")),
            ("Automation suitability", automation.get("suitability")),
            ("Automation readiness", automation.get("readiness")), ("Automation layer", automation.get("layer")),
            ("Tool hint", automation.get("tool_hint")),
            ("Readiness blockers", ", ".join(automation.get("readiness_blockers") or [])),
            ("Questions", ", ".join(payload.get("question_refs") or [])))
    return [f"{label}: {value}" for label, value in rows if value]


# Status decoration of the Azure display title. READY has none; any other status stays visible,
# so a case that is not runnable never reads as READY in a Test Plan.
TITLE_PREFIXES = {"NEEDS_REVIEW": "[REVIEW]", "EXPLORATORY": "[EXPLORATORY]"}
AZURE_TITLE_LIMIT = 255


def azure_title(payload: dict[str, Any]) -> str:
    """`[REVIEW] TC-043 — <canonical title>`: a display title for Azure only. The canonical title is
    never changed and the title is never identity (`ftd-key:` is)."""
    status = str(payload.get("status") or "")
    if status in ("", "READY"):
        prefix = ""
    elif is_blocked(status):
        prefix = "[BLOCKED]"
    else:
        prefix = TITLE_PREFIXES.get(status, f"[{status}]")
    ftd_id = payload.get("ftd_id")
    title = " ".join(part for part in (prefix, f"{ftd_id} —" if ftd_id else "", payload["title"]) if part)
    reason = title_reason(payload)
    suffix = f" ({reason})" if reason else ""
    if len(title) + len(suffix) <= AZURE_TITLE_LIMIT:
        return title + suffix
    return title[:AZURE_TITLE_LIMIT - len(suffix) - 1] + "…" + suffix  # the reason survives; the base title is cut


TITLE_REASON_LIMIT = 80
TITLE_REASON_LABELS = {
    "en": ("waits for", "needs", "see"),
    "pt": ("aguarda", "requer", "consulte"),
    "es": ("pendiente de", "requiere", "consulte"),
}
TITLE_GAP_LABELS = {
    "pt": {
        "MISSING_ORACLE": "oráculo", "AMBIGUOUS_POLICY": "esclarecimento da política",
        "UNRESOLVED_PERMISSION": "definição de permissão",
        "MISSING_EXECUTION_SURFACE": "interface de execução",
        "UNKNOWN_SETUP_PATH": "procedimento de preparação",
        "EXTERNAL_DEPENDENCY_UNAVAILABLE": "dependência externa",
    },
    "es": {
        "MISSING_ORACLE": "oráculo", "AMBIGUOUS_POLICY": "aclaración de la política",
        "UNRESOLVED_PERMISSION": "definición de permisos",
        "MISSING_EXECUTION_SURFACE": "interfaz de ejecución",
        "UNKNOWN_SETUP_PATH": "procedimiento de preparación",
        "EXTERNAL_DEPENDENCY_UNAVAILABLE": "dependencia externa",
    },
}


def title_reason(payload: dict[str, Any]) -> str:
    """PM-35, opt-in (`--title-reason`): why a case that is not READY is flagged, from what canonical
    state records, never invented: the blocking questions it waits for; else the execution gaps the
    procedure itself declared; else the questions it relates to. Nothing known, nothing shown. It
    says what is open, never that the case failed; the full wording stays in the description."""
    if not payload.get("title_reason") or str(payload.get("status") or "") in ("", "READY"):
        return ""
    language = locale_language(payload.get("title_reason_locale", "en"))
    waits_for, needs, see = TITLE_REASON_LABELS.get(language, TITLE_REASON_LABELS["en"])
    if payload.get("blocking_question_refs"):
        reason = f"{waits_for} " + ", ".join(payload["blocking_question_refs"])
    else:
        kinds = sorted({str(r.get("kind")) for r in payload.get("readiness_reasons") or []
                        if r.get("affects") == "EXECUTION" and r.get("kind")})
        if kinds:
            labels = TITLE_GAP_LABELS.get(language, {})
            reason = f"{needs} " + ", ".join(
                labels.get(kind, kind.removeprefix("MISSING_").lower().replace("_", " ")) for kind in kinds)
        elif payload.get("question_refs"):
            reason = f"{see} " + ", ".join(payload["question_refs"])
        else:
            return ""
    return reason if len(reason) <= TITLE_REASON_LIMIT else reason[:TITLE_REASON_LIMIT - 1] + "…"


def status_tags(payload: dict[str, Any]) -> list[str]:
    tags = []
    for prefix, path in STATUS_TAGS:
        value: Any = payload
        for part in path:
            value = (value or {}).get(part)
        if value:
            tags.append(f"{prefix}:{value}")
    return tags


# One versioned, machine-readable block at the end of System.Description, so a downstream executor
# recovers the FTD classification and structured contracts without parsing the human sections.
# Compact, key-sorted JSON (deterministic, whitespace-free outside strings), HTML-escaped inside <pre>.
FTD_METADATA_VERSION = "FTD_METADATA_V1"
METADATA_BLOCK = re.compile(re.escape(FTD_METADATA_VERSION) + r"(.*?)</pre>", re.S)


def metadata_text(data: dict[str, Any], payload: dict[str, Any]) -> str:
    """The JSON of a metadata block: compact by default (published bytes unchanged), or one key per
    line when the plan opted into `--wrapped-metadata` (PM-37). Any JSON reader parses both; a single
    very long value can still need scrolling."""
    if payload.get("wrapped_metadata"):
        return json.dumps(data, sort_keys=True, indent=1, ensure_ascii=False)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def ftd_metadata(payload: dict[str, Any], export_key: str) -> dict[str, Any]:
    """Values the payload has, as they are: an absent value stays null or empty, never invented.

    Two optional keys are additive within V1 and appear only when the payload has them, so every
    block written before them stays byte-identical (no content-hash change, nothing republished):
    `blocking_question_refs` (with `--question-details`) makes a blocking Question machine-visible
    to an executor, and `maintenance` (ADR rounds finalized by v2.7.0+) declares lineage —
    `change_kind`, `supersedes`, `retired_aliases` (export keys) — as FTE's re-execution planner
    reads it. A V1 reader that ignores unknown keys is unaffected."""
    automation = payload.get("automation") or {}
    trace = payload.get("trace_refs") or {}
    optional = {key: payload[key] for key in ("blocking_question_refs", "maintenance") if payload.get(key)}
    if setup_step_of(payload):  # opt-in --setup-step: runner step N is canonical step N - 1
        optional["runner_step_offset"] = 1
    if cleanup_step_of(payload):  # and the last runner step is the declared cleanup, not a canonical step
        optional["runner_trailing_steps"] = 1
    return {**optional,
        "schema": FTD_METADATA_VERSION, "export_key": export_key, "source_kind": payload.get("source_kind"),
        "status": payload.get("status"),
        "automation": {"suitability": automation.get("suitability"), "readiness": automation.get("readiness"),
                       "readiness_blockers": list(automation.get("readiness_blockers") or []),
                       "layer": automation.get("layer"), "tool_hint": automation.get("tool_hint")},
        "question_refs": list(payload.get("question_refs") or []),
        "requirement_refs": list(trace.get("requirements") or []),
        "related_test_cases": list(trace.get("related_test_cases") or []),
        "request_contract": (payload.get("execution") or {}).get("request_contract"),
    }


SETUP_STEP_EXPECTED = ("Every precondition holds and each test datum exists as described. If not, stop: the case "
                       "is blocked, not failed.")
# runner wording of the setup and cleanup steps; English is the default and stays byte-identical
RUNNER_LABELS = {
    "en": {"before": "Before running: ", "data": "Test data: ", "variants": "Variants (PM-38): ",
           "expected": SETUP_STEP_EXPECTED, "cleanup": "After running, restore the environment: ",
           "cleaned": "The environment is restored as described and ready for the next execution. Record a cleanup "
                      "problem separately; it does not change this case's verdict."},
    "pt": {"before": "Antes de executar: ", "data": "Dados de teste: ", "variants": "Variantes (PM-38): ",
           "expected": "Todas as pré-condições valem e cada dado de teste existe como descrito. Se não, pare: o caso "
                       "está bloqueado, não reprovado.",
           "cleanup": "Depois de executar, restaure o ambiente: ",
           "cleaned": "O ambiente está restaurado como descrito e pronto para a próxima execução. Registre um "
                      "problema de limpeza à parte; ele não muda o veredito deste caso."},
    "es": {"before": "Antes de ejecutar: ", "data": "Datos de prueba: ", "variants": "Variantes (PM-38): ",
           "expected": "Todas las precondiciones se cumplen y cada dato de prueba existe como se describe. Si no, "
                       "deténgase: el caso está bloqueado, no fallido.",
           "cleanup": "Después de ejecutar, restaure el entorno: ",
           "cleaned": "El entorno está restaurado como se describe y listo para la siguiente ejecución. Registre un "
                      "problema de limpieza aparte; no cambia el veredicto de este caso."},
}


def _runner_labels(payload: dict[str, Any]) -> tuple[str, dict[str, str]]:
    language = locale_language(payload.get("context_locale", "en"))
    return language, RUNNER_LABELS.get(language, RUNNER_LABELS["en"])


def cleanup_step_of(payload: dict[str, Any]) -> dict[str, str] | None:
    """PM-32, with `--setup-step`: a last runner step with the case's declared cleanup, so the
    tester who prepared the state also sees how to restore it. Only when cleanup is declared; it
    is never invented, and the oracle steps before it keep their numbers."""
    if not payload.get("setup_step") or not payload.get("cleanup"):
        return None
    _, labels = _runner_labels(payload)
    return {"action": labels["cleanup"] + "; ".join(str(c) for c in payload["cleanup"]),
            "expected_result": labels["cleaned"]}


def setup_step_of(payload: dict[str, Any]) -> dict[str, str] | None:
    """PM-32 / T07, opt-in (`--setup-step`): a first runner step that shows the preconditions and the
    definition of every fixture the steps name, because the runner does not show the description."""
    if not payload.get("setup_step"):
        return None
    language, labels = _runner_labels(payload)
    preconditions = [str(p) for p in payload.get("preconditions") or []]
    data = [f"{row.get('name')}: {row.get('description')}"
            + "".join(f" ({label}: {text})" for label, text in fixture_details(row, language))
            for row in payload.get("test_data") or []]
    questions = {q.get("id"): q.get("question") for q in payload.get("question_details") or []}
    judged = [f"{v.get('kind')}: {v.get('description')} — {variant_oracle_text(v, language, questions)}"
              for v in (payload.get("execution") or {}).get("variants", []) if v.get("oracle")]
    if not preconditions and not data and not judged:
        return None
    parts = ([labels["before"] + "; ".join(preconditions)] if preconditions else []) + \
        ([labels["data"] + "; ".join(data)] if data else []) + \
        ([labels["variants"] + "; ".join(judged)] if judged else [])
    return {"action": " ".join(parts), "expected_result": labels["expected"]}


def read_ftd_metadata(description: str) -> dict[str, Any] | None:
    """The inverse of the metadata block in `work_item_fields`: None when the description has none
    (e.g. a Test Case published before the block existed)."""
    import html as _html
    match = METADATA_BLOCK.search(description or "")
    if not match:
        return None
    return json.loads(_html.unescape(re.sub(r"<[^>]*>", "", match.group(1))).strip())


DESCRIPTION_LABELS = {
    "pt": {
        "FTD execution status": "Status de execução do FTD",
        "What is missing before execution": "Pendências para execução",
        "automation only; a tester can run the case": "somente automação, execução manual possível",
        "blocks execution or judgment": "impede a execução ou a avaliação",
        "Priority": "Prioridade", "Azure priority": "prioridade no Azure",
        "Open questions": "Perguntas em aberto", "blocking": "bloqueante",
        "Findings": "Constatações", "Evidence": "Evidências",
        "Procedure notes (context, not evidence of execution)": "Notas de procedimento (contexto para execução)",
        "Preconditions": "Pré-condições", "Test data": "Dados de teste", "Postconditions": "Pós-condições",
        "Cleanup": "Limpeza", "State contract": "Restauração de estado",
        "Request contract": "Contrato da requisição", "Execution variants": "Variantes de execução",
        "Variant matrix rows": "Linhas da matriz de variantes", "also judged by": "também avaliada por",
        "Variant source": "Fonte da variante", "Required resources": "Recursos necessários", "Environment": "Ambiente",
    },
    "es": {
        "FTD execution status": "Estado de ejecución de FTD",
        "What is missing before execution": "Pendientes antes de la ejecución",
        "automation only; a tester can run the case": "solo automatización, ejecución manual posible",
        "blocks execution or judgment": "impide la ejecución o la evaluación",
        "Priority": "Prioridad", "Azure priority": "prioridad en Azure",
        "Open questions": "Preguntas abiertas", "blocking": "bloqueante",
        "Findings": "Hallazgos", "Evidence": "Evidencias",
        "Procedure notes (context, not evidence of execution)": "Notas de procedimiento (contexto para la ejecución)",
        "Preconditions": "Precondiciones", "Test data": "Datos de prueba", "Postconditions": "Poscondiciones",
        "Cleanup": "Limpieza", "State contract": "Restauración del estado",
        "Request contract": "Contrato de la solicitud", "Execution variants": "Variantes de ejecución",
        "Variant matrix rows": "Filas de la matriz de variantes", "also judged by": "también evaluada por",
        "Variant source": "Fuente de la variante", "Required resources": "Recursos necesarios", "Environment": "Entorno",
    },
}


def work_item_fields(payload: dict[str, Any], export_key: str, *, step_text: str = "html") -> dict[str, Any]:
    """Azure Test Case fields from a mapped payload. Identity is the local mapping, never the
    title; the export key is added as a non-secret provenance tag. No custom Azure field and no
    System.State mapping: the FTD status travels in the description and as FTD_* tags.

    Step text lives in `parameterizedString isformatted="true"`, which the runner renders as HTML
    after the XML layer is decoded: it is escaped for HTML first, then for XML, so the runner shows
    the source text literally ("<b>", "&amp;"). Text without &, < or > is byte-identical to the
    earlier writer, so only cases with such text change hash (one UPDATE, reason
    STEP_TEXT_ESCAPING). `step_text="legacy"` reproduces the earlier single escape for that check."""
    import html as _html

    language = locale_language(payload.get("context_locale", "en"))
    labels = DESCRIPTION_LABELS.get(language, {})

    def display(label: str) -> str:
        return labels.get(label, label)

    def step_text_of(value: str) -> str:
        return _html.escape(value) if step_text == "legacy" else _html.escape(_html.escape(value, quote=False))

    def section(title: str, items: list[str]) -> str:
        return f"<h3>{_html.escape(display(title))}</h3><ul>" + "".join(f"<li>{_html.escape(str(i))}</li>" for i in items) + "</ul>" if items else ""

    data = [f"{row.get('name')}: {row.get('description')}"
            + "".join(f" ({label}: {text})" for label, text in fixture_details(row, language))
            for row in payload.get("test_data", [])]
    execution = payload.get("execution", {})
    contract = execution.get("request_contract") or {}
    variant_lines = []
    question_text = {q.get("id"): q.get("question") for q in payload.get("question_details") or []}
    for variant in execution.get("variants", []):
        variant_lines.append(f"{variant.get('kind')}: {variant.get('description')}")
        judged = variant_oracle_text(variant, payload.get("context_locale") or "en", question_text)
        if judged:  # PM-38: how this variant is judged; never an outcome
            variant_lines.append(judged)
        for ref in variant.get("evidence_refs", []):
            line = ref.get("line_start")
            line_range = f":{line}-{ref.get('line_end', line)}" if line is not None else ""
            variant_lines.append(f"{display('Variant source')}: {ref['source']}{line_range} ({ref['reference']})")
    automation_only = display("automation only; a tester can run the case")
    blocks_execution = display("blocks execution or judgment")
    blocking = f" ({display('blocking')})"
    description = "".join([
        section("FTD execution status", execution_status_lines(payload)),
        section("What is missing before execution", [
            f"{r['kind']} ({automation_only if r.get('affects') == 'AUTOMATION_ONLY' else blocks_execution}): {r['detail']}"
            for r in payload.get("readiness_reasons") or []]),
        section("Priority", [f"{payload.get('priority')} ({display('Azure priority')} {PRIORITY_NUMBER.get(str(payload.get('priority')), 3)}): "
                             f"{payload['priority_reason']}"] if payload.get("priority_reason") else []),
        section("Open questions", [f"{q.get('id')}{blocking if q.get('blocking') else ''}: {q.get('question')}"
                                   for q in payload.get("question_details") or []]),
        section("Findings", [f"{f.get('id')} ({f.get('type')}): {f.get('statement')}" for f in payload.get("finding_details") or []]),
        section("Evidence", payload.get("evidence") or []),
        # PM-14: the procedure's own notes, labelled as context so they never read as evidence or a result
        section("Procedure notes (context, not evidence of execution)", payload.get("procedure_notes") or []),
        section("Preconditions", payload.get("preconditions", [])), section("Test data", data),
        section("Postconditions", payload.get("postconditions", [])), section("Cleanup", payload.get("cleanup", [])),
        section("State contract", [execution.get("restoration") or execution.get("state_contract")]
                if execution.get("state_contract") else []),
        section("Request contract", [f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}"
                                     for k, v in contract.items() if v]),
        section("Execution variants", variant_lines),
        # T04: the declared variant-matrix rows this case judges; each listed case keeps its own verdict
        section("Variant matrix rows", [
            f"{r['matrix']}: " + ", ".join(f"{a}={v}" for a, v in zip(r["axes"], r["values"]))
            + (f" ({display('also judged by')} {', '.join(r['judged_with'])})" if r.get("judged_with") else "")
            + f" — {r['evidence']['source']} ({r['evidence']['reference']})"
            for r in payload.get("variant_rows") or []]),
        # front T: the runner records a result per step; each check is judged on its own step
        section("Checks judged separately (one result per step)", [
            f"Step {', '.join(str(n + (1 if setup_step_of(payload) else 0)) for n in c['step_refs'])} ({c['claim_id']}): "
            f"{c['expected']}"
            for c in (payload.get("consolidation") or {}).get("checks", [])]
            + ([f"Continue after a failed check: {'yes' if payload['consolidation']['continue_after_failure'] else 'no'}"
                f" — {payload['consolidation']['failure_note']}"] if payload.get("consolidation") else [])),
        section("Required resources", execution.get("required_resources", [])),
        section("Environment", execution.get("environment_requirements", [])),
        "<h3>FTD metadata</h3><pre>" + FTD_METADATA_VERSION + " "
        + _html.escape(metadata_text(ftd_metadata(payload, export_key), payload)) + "</pre>",
    ])
    runner_steps = ([setup_step_of(payload)] if setup_step_of(payload) else []) + list(payload.get("steps", [])) \
        + ([cleanup_step_of(payload)] if cleanup_step_of(payload) else [])
    steps = "".join(
        f'<step id="{n}" type="ValidateStep"><parameterizedString isformatted="true">{step_text_of(s["action"])}'
        f'</parameterizedString><parameterizedString isformatted="true">{step_text_of(s.get("expected_result") or "")}'
        f"</parameterizedString><description/></step>"
        for n, s in enumerate(runner_steps, 2))
    tags = [MANAGED_TAG, f"ftd-key:{export_key}", *status_tags(payload), *payload.get("tags", [])]
    return {"System.Title": azure_title(payload),
            "Microsoft.VSTS.Common.Priority": PRIORITY_NUMBER.get(str(payload.get("priority")), 3),
            "Microsoft.VSTS.TCM.Steps": f'<steps id="0" last="{len(runner_steps) + 1}">{steps}</steps>',
            "System.Description": description, "System.Tags": "; ".join(dict.fromkeys(tags))}


def build_publication_plan(
    package: dict[str, Any], mapping: dict[str, Any], remote: Any, target: dict[str, Any], source: dict[str, Any],
    *, include_needs_review: bool = True, include_blocked: bool = True, emit: Any = None,
    rebase_unmanaged: bool = False, link_requirements: bool = False, rename_suites: bool = False,
    uncertain_keys: tuple[str, ...] | list[str] = (), layout: str = "grouped", setup_step: bool = False,
    title_reason: bool = False, output_locale: str = "en", wrapped_metadata: bool = False,
) -> dict[str, Any]:
    """PREPARE: read the explicit target and decide every operation. Performs only reads.

    `layout` (v2.8.0, DF-13) is independent of what is selected: `grouped` (the compatible
    default) creates or reuses one child suite per FTD group; `root-only` creates no suite and
    places every selected case exactly once directly in the plan root, or in the explicit
    `root_suite` when one is named.

    `emit` (FTD ADR only) produces the Work Item fields of a payload instead of `work_item_fields`;
    the synchronization hash then covers exactly those fields and each operation carries them for
    apply. Without it, a mapping entry an ADR round published is a CONFLICT for the canonical
    package — the canonical definition never silently reverts an ADR update.

    v2.7.0 protected reconciliation (FTD-I08), with the v2.6.0 decisions unchanged by default:
    - an unmapped case whose `ftd-key` already exists remotely (a CREATE whose response was lost)
      is adopted without a write when it holds what FTD would write (PM-01; any difference or an
      unreadable item is a CONFLICT), never created twice; two such Work Items are a
      DUPLICATE_FTD_KEY conflict; an uncertain CREATE that cannot be looked up is never repeated;
    - a remote revision change stays a CONFLICT, now with a three-way field diagnosis (base =
      the fields FTD last wrote); with `rebase_unmanaged` an edit that touched no field FTD manages
      (state, assignee, a manual tag) is rebased instead of blocking;
    - suites keep a stable identity (FTD group id -> suite id) across label changes and reorders;
    - `link_requirements` adds missing Tests/Tested By links to mapped requirement Work Items."""
    if layout not in LAYOUTS:
        raise PublicationError("LAYOUT_UNSUPPORTED", f"layout must be one of {LAYOUTS}")
    remote = ReadOnlyRemote(remote)
    resolved = resolve_target(remote, target)
    project_id, plan_id = resolved["project"]["id"], resolved["plan"]["id"]
    entries = mapping.get("test_cases", {})
    cases = package["test_cases"]
    mapped_ids = [int(entries[c["export_key"]]["external_id"]) for c in cases
                  if c["export_key"] in entries and entries[c["export_key"]].get("project_id") == project_id]
    remote_items = remote.get_work_items(project_id, mapped_ids) if mapped_ids else {}
    unmanaged_titles: dict[str, list[int]] = {}
    for item in (remote.list_plan_test_cases(project_id, plan_id) if plan_id is not None else []):
        if int(item["id"]) not in mapped_ids:
            unmanaged_titles.setdefault(item["title"], []).append(int(item["id"]))
    unmapped = [c["export_key"] for c in cases if c["export_key"] not in entries]
    can_find = remote.supports("find_test_cases_by_key")
    by_key = remote.find_test_cases_by_key(project_id, unmapped) if (unmapped and can_find) else {}
    can_read_fields = remote.supports("get_work_item_detail")
    reconciliation = {"adopted": [], "duplicate_keys": [], "uncertain_creates": sorted(set(uncertain_keys)),
                      "rebased": [], "verify_repairs": [], "diagnosed_conflicts": 0,
                      "key_lookup": "DONE" if can_find else "UNSUPPORTED"}
    operations = []
    language = locale_language(output_locale)
    for case in cases:
        key = case["export_key"]
        payload = map_test_case({**case, "id": key, "tags": case.get("execution_tags", [])})
        if setup_step:
            payload["setup_step"] = True
        if wrapped_metadata:  # PM-37 opt-in; absent otherwise, so existing payloads and hashes are unchanged
            payload["wrapped_metadata"] = True
        if title_reason:  # PM-35 opt-in; absent otherwise, so existing payloads and hashes are unchanged
            payload["title_reason"] = True
            if language in TITLE_GAP_LABELS:
                payload["title_reason_locale"] = language
        fields = emit(case, payload) if emit is not None else None
        if fields is None:  # canonical representation (also an untouched case of an effective ADR suite)
            content_hash = publication_hash(payload, key)
            entry = {"export_key": key, "content_hash": content_hash, "payload": payload}
        else:
            content_hash = _hash({"contract_version": AZURE_WORK_ITEM_CONTRACT_VERSION, "fields": fields})
            entry = {"export_key": key, "content_hash": content_hash, "payload": payload, "fields": fields}
        prior = entries.get(key)
        reason = excluded_by_policy(case["status"], include_needs_review=include_needs_review,
                                    include_blocked=include_blocked)
        if reason:
            operations.append({**entry, "action": "SKIPPED", "reason": reason, "status": case["status"]})
        elif prior and prior.get("adr_run_id") and fields is None and emit is None:
            operations.append({**entry, "action": "CONFLICT", "reason": "MANAGED_BY_ADR_LINEAGE",
                               "work_item_id": prior.get("external_id"), "adr_run_id": prior["adr_run_id"]})
        elif prior and prior.get("project_id") not in (None, project_id):
            operations.append({**entry, "action": "CONFLICT", "reason": "MAPPED_TO_ANOTHER_PROJECT",
                               "work_item_id": prior.get("external_id")})
        elif prior:
            work_item_id = int(prior["external_id"])
            current = remote_items.get(work_item_id)
            if current is None:
                operations.append({**entry, "action": "CONFLICT", "reason": "MAPPED_WORK_ITEM_MISSING", "work_item_id": work_item_id})
            elif int(current["rev"]) != int(prior.get("last_synchronized_version", -1)):
                diagnosis = (three_way(prior, remote.get_work_item_detail(project_id, work_item_id),
                                       entry.get("fields") or work_item_fields(payload, key))
                             if can_read_fields else {"base": "UNREADABLE"})
                reconciliation["diagnosed_conflicts"] += 1
                if rebase_unmanaged and diagnosis.get("base") == "KNOWN" and not diagnosis["remote_changed_managed"]:
                    reconciliation["rebased"].append(key)
                    same = prior.get("content_hash") == content_hash
                    operations.append({**entry, "action": "UNCHANGED" if same else "UPDATE", "work_item_id": work_item_id,
                                       "expected_rev": int(current["rev"]), "rebased_from_rev": prior.get("last_synchronized_version"),
                                       "diagnosis": diagnosis,
                                       **({} if same else {"changes": update_changes(prior, entry.get("fields") or work_item_fields(payload, key))})})
                else:
                    operations.append({**entry, "action": "CONFLICT", "reason": "REMOTE_CHANGED_SINCE_LAST_SYNC",
                                       "work_item_id": work_item_id, "remote_rev": current["rev"], "diagnosis": diagnosis})
            elif unresolved_verification(prior, current) == "DUPLICATED":
                # another Work Item holds this ftd-key: rewriting ours cannot resolve it
                operations.append({**entry, "action": "CONFLICT", "reason": "VERIFIED_DUPLICATE_KEY",
                                   "work_item_id": work_item_id, "verification": prior["verification"]})
            elif unresolved_verification(prior, current) == "UNVERIFIABLE":
                # the read-back could not tell whether the remote matches; a rewrite is not
                # authorized by not knowing (it may also never converge): a person decides
                operations.append({**entry, "action": "CONFLICT", "reason": "VERIFY_UNVERIFIABLE",
                                   "work_item_id": work_item_id, "verification": prior["verification"]})
            elif unresolved_verification(prior, current):
                # PM-31: the last read-back of this very revision did not match what FTD wrote, so
                # an equal local hash does not prove convergence. Propose the approved repair.
                reconciliation["verify_repairs"].append(key)
                operations.append({**entry, "action": "UPDATE", "reason": "VERIFY_MISMATCH_REPAIR",
                                   "work_item_id": work_item_id, "expected_rev": int(current["rev"]),
                                   "verification": prior["verification"]})
            elif prior.get("content_hash") == content_hash:
                operations.append({**entry, "action": "UNCHANGED", "work_item_id": work_item_id})
            else:
                # S.4: published by the earlier step-text writer and otherwise unchanged
                escaping = fields is None and prior.get("content_hash") == publication_hash(payload, key, step_text="legacy")
                if escaping:
                    reconciliation.setdefault("step_text_escaping", []).append(key)
                operations.append({**entry, "action": "UPDATE", "work_item_id": work_item_id, "expected_rev": int(current["rev"]),
                                   **({"reason": "STEP_TEXT_ESCAPING"} if escaping else {}),
                                   "changes": update_changes(prior, entry.get("fields") or work_item_fields(payload, key))})
        elif len(by_key.get(key, [])) > 1:
            reconciliation["duplicate_keys"].append(key)
            operations.append({**entry, "action": "CONFLICT", "reason": "DUPLICATE_FTD_KEY",
                               "candidates": sorted(int(i["id"]) for i in by_key[key])})
        elif len(by_key.get(key, [])) == 1:
            # PM-01: the Work Item holding this ftd-key (a CREATE whose response was lost, or a
            # mapping that was lost) is adopted only when it holds what FTD would write. There is
            # no base to tell a person's edit from a newer local definition, so any difference is
            # a person's decision, never an overwrite; an unreadable item is never adopted.
            found = by_key[key][0]
            work_item_id = int(found["id"])
            reconciliation["adopted"].append(key)
            detail = remote.get_work_item_detail(project_id, work_item_id) if can_read_fields else None
            differences, representation = compare_fields(entry.get("fields") or work_item_fields(payload, key),
                                                         detail.get("fields") or {}) if detail else ([], [])
            if detail is None:
                operations.append({**entry, "action": "CONFLICT", "reason": "ADOPTION_UNREADABLE",
                                   "work_item_id": work_item_id})
            elif differences:
                operations.append({**entry, "action": "CONFLICT", "reason": "ADOPTION_DIFFERS",
                                   "work_item_id": work_item_id, "differences": differences})
            else:
                operations.append({**entry, "action": "UNCHANGED", "reason": "ADOPTED_BY_FTD_KEY", "adopt": True,
                                   "work_item_id": work_item_id, "expected_rev": int(detail.get("rev", found["rev"])),
                                   **({"representation_only": representation} if representation else {})})
        elif key in reconciliation["uncertain_creates"] and not can_find:
            operations.append({**entry, "action": "CONFLICT", "reason": "UNCERTAIN_CREATE",
                               "detail": "a previous CREATE has no recorded result and the remote cannot be searched by ftd-key"})
        elif {payload["title"], azure_title(payload)} & set(unmanaged_titles):
            candidates = unmanaged_titles.get(azure_title(payload), []) + unmanaged_titles.get(payload["title"], [])
            operations.append({**entry, "action": "CONFLICT", "reason": "POSSIBLE_UNMANAGED_MATCH",
                               "candidates": sorted(set(candidates))})
        else:
            operations.append({**entry, "action": "CREATE"})
    parent_id = resolved["root_suite"]["id"] if resolved["root_suite"] else resolved["plan"]["root_suite_id"]
    existing = [s for s in (remote.list_suites(project_id, plan_id) if plan_id is not None else [])
                if s.get("parent_id") == parent_id]
    known_suites = mapping.get("suites", {}).get(str(plan_id), {}) if plan_id is not None else {}
    suites, placements, membership = [], [], []
    publishable = {op["export_key"] for op in operations if op["action"] in {"CREATE", "UPDATE", "UNCHANGED"}}
    operation_of = {op["export_key"]: op for op in operations}

    def placed(key: str, present: set[int]) -> bool:
        op = operation_of.get(key)
        return bool(op and op.get("work_item_id") and int(op["work_item_id"]) in present)

    if layout == "root-only":
        name = (resolved["root_suite"] or {}).get("name") or resolved["plan"]["name"]
        present = set(remote.list_suite_test_cases(project_id, plan_id, parent_id)) \
            if plan_id is not None and parent_id is not None else set()
        suites.append({"name": name, "identity": None, "action": "ROOT", "suite_id": parent_id})
        ordered = [k for s in package.get("suites", []) for k in s["test_case_refs"]] + [c["export_key"] for c in cases]
        for order, key in enumerate(dict.fromkeys(k for k in ordered if k in publishable), 1):
            membership.append({"suite": name, "export_key": key})
            if not placed(key, present):
                placements.append({"suite": name, "export_key": key, "order": order})
    for suite in package.get("suites", []) if layout == "grouped" else []:
        identity = suite_identity(suite)
        mapped = [s for s in existing if str(s["id"]) == str(known_suites.get(identity))]
        same = mapped or [s for s in existing if s["name"] == suite["suite_name"]]
        if len(same) > 1:
            suites.append({"name": suite["suite_name"], "identity": identity, "action": "CONFLICT",
                           "reason": "AMBIGUOUS_SUITE", "candidates": [s["id"] for s in same]})
            continue
        present = set(remote.list_suite_test_cases(project_id, plan_id, same[0]["id"])) if same else set()
        renamed = bool(mapped) and mapped[0]["name"] != suite["suite_name"]
        action = "CREATE" if not same else ("RENAME" if renamed and rename_suites else "REUSE")
        suites.append({"name": suite["suite_name"], "identity": identity, "action": action,
                       "suite_id": same[0]["id"] if same else None, "suite_type": suite.get("suite_type"),
                       **({"remote_name": mapped[0]["name"]} if renamed else {})})
        for order, key in enumerate(suite["test_case_refs"], 1):
            if key in publishable:
                membership.append({"suite": suite["suite_name"], "export_key": key})
            if key in publishable and not placed(key, present):
                placements.append({"suite": suite["suite_name"], "export_key": key, "order": order})
    summary = {
        "create_test_cases": sum(o["action"] == "CREATE" for o in operations),
        "update_test_cases": sum(o["action"] == "UPDATE" for o in operations),
        "unchanged": sum(o["action"] == "UNCHANGED" for o in operations),
        "conflicts": sum(o["action"] == "CONFLICT" for o in operations) + sum(s["action"] == "CONFLICT" for s in suites),
        "skipped": sum(o["action"] == "SKIPPED" for o in operations),
        "create_suites": sum(s["action"] == "CREATE" for s in suites),
        "reuse_suites": sum(s["action"] == "REUSE" for s in suites),
        "add_suite_placements": len(placements), "delete_operations": 0,
    }
    resolved = {**resolved, "layout": layout}
    links = requirement_links(package, operations, remote, project_id, can_read_fields) if link_requirements else []
    reconciliation.update(links=len(links), create_plan=bool(resolved["plan"].get("create")),
                          rename_suites=sum(s["action"] == "RENAME" for s in suites))
    return {
        "schema_version": "1", "operation": "PUBLICATION_PLAN", "source": source, "target": resolved,
        "generated_at": _now(), "remote_versions": {str(k): v["rev"] for k, v in remote_items.items()},
        "operations": {"test_cases": operations, "suites": suites, "placements": placements, "links": links},
        # every membership the publication must leave in place, new or pre-existing (read-back)
        "expected_membership": membership,
        "summary": summary, "reconciliation": reconciliation,
    }


LAYOUTS = ("grouped", "root-only")
VERIFY_FAILURES = ("MISMATCH", "UNVERIFIABLE", "DUPLICATED")

# PM-29: fields compared by structure and rendered text instead of raw string equality. A provider
# may re-serialize them (re-escaped quotes, padding before closing tags, <P> wrappers) without any
# change a runner would show. Equivalence is claimed only when the canonical structure matches:
# every tag, every attribute (link targets, styles, sources), <pre> whitespace and every XML child.
# Same visible text with a different structure is UNVERIFIABLE, never verified. Everything else
# stays exact.
STRUCTURED_FIELDS = ("Microsoft.VSTS.TCM.Steps", "System.Description")
MAX_STRUCTURED_FIELD = 1_000_000
_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "tr", "table"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_WRAPPERS = {"p", "div"}


class _RenderedText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _feed(parser: HTMLParser, fragment: str) -> str:
    """Feed a whole fragment and return the markup the parser could not finish (an unterminated
    "<word ..." or comment at the end), or "". close() is called only when nothing of that kind is
    left: what close() does with it changed between CPython patch releases (older ones drop it,
    newer ones emit it as text), and a canonical form must not depend on the interpreter."""
    parser.feed(fragment)
    leftover = parser.rawdata
    if "<" in leftover:
        return leftover
    parser.close()
    return ""


def rendered_text(fragment: str) -> str:
    """What a reader sees of an HTML fragment: exactly one decoding layer, block tags as line
    breaks. Whitespace at a line boundary is representation; whitespace inside a line is kept.
    Lossy on purpose (no attributes, no structure): use it to say *that* text differs, never to
    certify that two fragments are equivalent - that is html_structure's job."""
    parser = _RenderedText()
    _feed(parser, fragment)  # unfinished markup at the end shows nothing (HTML5: EOF in a tag)
    lines = "".join(parser.parts).replace("\r\n", "\n").split("\n")
    return "\n".join(line.strip() for line in lines if line.strip())


class _Structure(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tokens: list[tuple[Any, ...]] = []
        self.pre = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        self.tokens.append(("<", tag, tuple(sorted((k, v or "") for k, v in attrs))))
        self.pre += tag == "pre" and tag not in _VOID_TAGS

    def handle_startendtag(self, tag: str, attrs: Any) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS:  # </br> and <br/> are the same element as <br>
            return
        self.tokens.append((">", tag))
        self.pre -= tag == "pre" and self.pre > 0

    def handle_data(self, data: str) -> None:
        self.tokens.append(("#", data, bool(self.pre)))


def html_structure(fragment: str) -> tuple[tuple[Any, ...], ...]:
    """The canonical form of an HTML fragment: tags with all their attributes, and text with
    one decoding layer. Representation only: tag case, attribute order and quoting, character
    references, the void-tag spelling, whitespace that touches a block boundary (never inside
    <pre>) and one attribute-free <p>/<div> around the whole fragment. Comments are dropped;
    unfinished markup at the end is kept verbatim, so text a parser would lose still counts."""
    parser = _Structure()
    leftover = _feed(parser, fragment)  # unfinished markup: kept verbatim, so changed text inside counts
    tokens = parser.tokens + ([("!", leftover)] if leftover else [])
    merged: list[Any] = []
    for token in tokens:  # adjacent text (split by a dropped comment) is one text
        if token[0] == "#" and merged and merged[-1][0] == "#" and merged[-1][2] == token[2]:
            merged[-1] = ("#", merged[-1][1] + token[1], token[2])
        else:
            merged.append(token)
    out: list[tuple[Any, ...]] = []
    for i, token in enumerate(merged):
        if token[0] != "#":
            out.append(token)
            continue
        text, in_pre = token[1].replace("\r\n", "\n"), token[2]
        if not in_pre:
            before = merged[i - 1] if i else None
            after = merged[i + 1] if i + 1 < len(merged) else None
            if before is None or before[1] in _BLOCK_TAGS:
                text = text.lstrip()
            if after is None or after[1] in _BLOCK_TAGS:
                text = text.rstrip()
        if text:
            out.append(("#", text, in_pre))
    while len(out) >= 2 and out[0][0] == "<" and out[0][1] in _WRAPPERS and not out[0][2] \
            and out[-1] == (">", out[0][1]) and _closes_at_end(out):
        out = out[1:-1]
    return tuple(out)


def _closes_at_end(tokens: list[tuple[Any, ...]]) -> bool:
    """True when the first tag's matching end tag is the last token (it wraps everything)."""
    depth, tag = 0, tokens[0][1]
    for index, token in enumerate(tokens):
        if token[1] == tag and token[0] in "<>":
            depth += 1 if token[0] == "<" else -1
            if depth == 0:
                return index == len(tokens) - 1
    return False


def _unsafe_xml(text: str) -> bool:
    return len(text) > MAX_STRUCTURED_FIELD or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper()


def parse_steps(value: Any) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]] | None:
    """(rendered, structure) of the steps document FTD writes, or None when it is not one
    (malformed, a DOCTYPE or entity declaration, oversized, a child element inside a step text).
    rendered: the order, type and action/expected pair of every step as a reader sees it.
    structure: the same with every step attribute but its number, every child, the isformatted
    flag and the canonical HTML of each formatted text. Step numbering is representation."""
    text = str(value or "")
    if _unsafe_xml(text):
        return None
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None
    if root.tag != "steps" or (root.text or "").strip():
        return None
    rendered, structure = [], []
    for step in root:
        strings = [s for s in step if s.tag == "parameterizedString"]
        if step.tag != "step" or len(strings) != 2:
            return None
        if any(len(s) for s in strings):  # FTD writes escaped text, never elements inside a string
            return None
        texts = [s.text or "" for s in strings]
        formatted = [s.get("isformatted") == "true" for s in strings]
        rendered.append((step.get("type"), *(rendered_text(t) if f else t for t, f in zip(texts, formatted))))
        structure.append((
            tuple(sorted((k, v) for k, v in step.attrib.items() if k != "id")),
            tuple((tuple(sorted(s.attrib.items())), html_structure(t) if f else t)
                  for s, t, f in zip(strings, texts, formatted)),
            tuple(ElementTree.tostring(c, encoding="unicode") for c in step if c.tag != "parameterizedString"),
            (step.tail or "").strip()))
    return rendered, structure


def compare_field(name: str, expected: Any, actual: Any) -> str:
    """EQUAL, REPRESENTATION_ONLY, MATERIAL_MISMATCH or UNVERIFIABLE (PM-29). Steps compare by
    structure (count, order, type, action/expected pairing, attributes, children) and rendered
    text; Description by canonical HTML structure and rendered text. Inner whitespace, numbers,
    wording, order, link targets and any other attribute are material. When the visible text is
    the same but the structure is not, equivalence cannot be claimed: UNVERIFIABLE."""
    if name == "Microsoft.VSTS.TCM.Steps":  # equal bytes prove nothing if a runner cannot read them
        wanted = parse_steps(expected)
        if expected == actual:
            return "EQUAL" if wanted is not None else "UNVERIFIABLE"
        found = parse_steps(actual)
        if wanted is None or found is None:
            return "UNVERIFIABLE"
        if wanted[1] == found[1]:
            return "REPRESENTATION_ONLY"
        return "MATERIAL_MISMATCH" if wanted[0] != found[0] else "UNVERIFIABLE"
    if expected == actual:
        return "EQUAL"
    if name == "System.Description":
        if any(len(str(v or "")) > MAX_STRUCTURED_FIELD for v in (expected, actual)):
            return "UNVERIFIABLE"
        wanted_text, found_text = (str(v or "") for v in (expected, actual))
        if html_structure(wanted_text) == html_structure(found_text):
            return "REPRESENTATION_ONLY"
        return "MATERIAL_MISMATCH" if rendered_text(wanted_text) != rendered_text(found_text) else "UNVERIFIABLE"
    return "MATERIAL_MISMATCH"


def field_evidence(expected: Any, actual: Any) -> dict[str, str]:
    """Hashes of the raw values a structured verdict was drawn from, so the evidence can be
    matched later without copying the field into the report."""
    digest = lambda v: hashlib.sha256(str(v or "").encode("utf-8")).hexdigest()  # noqa: E731
    return {"expected_sha256": digest(expected), "actual_sha256": digest(actual)}


def compare_fields(expected: dict[str, Any], actual: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Every managed field FTD would write against a remote Work Item's fields: (differences,
    representation_only). One comparator for read-back (Verify) and adoption (PM-01). Tags: every
    desired tag present and no stale FTD-owned tag (a person's manual tag is not a difference).
    Steps/Description: compare_field. Everything else: exact."""
    differences, representation = [], []
    for name, value in expected.items():
        if name == "System.Tags":
            wanted, remote_tags = set(split_tags(value)), set(split_tags(actual.get(name)))
            missing = sorted(wanted - remote_tags)
            stale = sorted(t for t in remote_tags - wanted if ftd_owned_tag(t))  # an FTD tag no longer true
            if missing or stale:
                differences.append({"field": name, **({"missing_tags": missing} if missing else {}),
                                    **({"stale_managed_tags": stale} if stale else {})})
        elif name in STRUCTURED_FIELDS:
            verdict = compare_field(name, value, actual.get(name))
            if verdict == "REPRESENTATION_ONLY":
                representation.append(name)
            elif verdict != "EQUAL":
                differences.append({"field": name, "class": verdict,
                                    "evidence": field_evidence(value, actual.get(name))})
        elif actual.get(name) != value:
            differences.append({"field": name})
    return differences, representation


RECOVERY_KINDS = ("create_test_case", "update_test_case", "adopt_test_case")


def recovery_preview(plan: dict[str, Any], remote: Any, mapping: dict[str, Any],
                     receipts: list[dict[str, Any]]) -> dict[str, Any]:
    """PM-39, read-only: which journaled Test Case operations of *this* plan (receipts already
    filtered by its digest) the local mapping does not reflect, and whether each one is proven
    complete. RECOVERABLE needs identity (journaled Work Item id), the exact revision the write
    produced (the acknowledged one, or expected + 1 for an UPDATE whose response was lost, or the
    unchanged one for an adopt) and the intended content read back (compare_fields). A later
    revision or other content is a CONFLICT (a person's edit is never absorbed); a CREATE with no
    recorded id is PENDING_UNKNOWN (prepare adopts it by ftd-key, PM-01). Nothing is written."""
    remote = ReadOnlyRemote(remote)
    project_id = plan["target"]["project"]["id"]
    operations = {op["export_key"]: op for op in plan["operations"]["test_cases"]}
    entries = mapping.get("test_cases", {})
    journaled: dict[str, dict[str, Any]] = {}
    for event in receipts:
        key = event.get("export_key")
        if event.get("kind") not in RECOVERY_KINDS or key not in operations:
            continue
        if event["event"] == "INTENT":
            journaled[key] = {"intent": event, "done": None}
        elif event["event"] == "DONE" and key in journaled:
            journaled[key]["done"] = event
    can_read = remote.supports("get_work_item_detail")
    cases = []
    for key in sorted(journaled):
        op, intent, done = operations[key], journaled[key]["intent"], journaled[key]["done"]
        kind = intent["kind"]
        work_item_id = (done or {}).get("work_item_id") or intent.get("work_item_id")
        entry = entries.get(key) or {}
        case: dict[str, Any] = {"export_key": key, "kind": kind, "work_item_id": work_item_id,
                                "acknowledged_rev": (done or {}).get("rev")}
        if done and str(entry.get("external_id")) == str(work_item_id) and \
                int(entry.get("last_synchronized_version", -1)) >= int(done["rev"]) and \
                entry.get("content_hash") == op.get("content_hash"):
            cases.append({**case, "outcome": "CONVERGED"})
            continue
        if work_item_id is None:
            cases.append({**case, "outcome": "PENDING_UNKNOWN",
                          "reason": "a CREATE was started with no recorded result; prepare again to adopt it by ftd-key"})
            continue
        if not can_read:
            cases.append({**case, "outcome": "UNKNOWN", "reason": "the remote cannot be read field by field"})
            continue
        detail = remote.get_work_item_detail(project_id, int(work_item_id))
        rev = int(detail.get("rev", -1))
        case["remote_rev"] = rev
        if done:
            produced = int(done["rev"])
        elif kind == "update_test_case":
            if rev == int(intent["expected_rev"]):
                cases.append({**case, "outcome": "NOT_APPLIED", "reason": "the remote is still at the expected revision"})
                continue
            produced = int(intent["expected_rev"]) + 1
        else:  # an adopt writes nothing remotely
            produced = int(intent["expected_rev"])
        if rev != produced:
            cases.append({**case, "outcome": "CONFLICT", "reason": "REMOTE_CHANGED_AFTER_WRITE", "expected_rev": produced})
            continue
        expected = written_fields(op, key)
        differences, representation = compare_fields(expected, detail.get("fields") or {})
        if differences:
            cases.append({**case, "outcome": "CONFLICT", "reason": "WRITTEN_CONTENT_DIFFERS", "differences": differences})
            continue
        cases.append({**case, "outcome": "RECOVERABLE", **({"representation_only": representation} if representation else {}),
                      "entry": {"external_id": str(work_item_id), "project_id": project_id,
                                "last_synchronized_version": rev, "content_hash": op["content_hash"],
                                "field_hashes": field_hashes(expected), "structure_hashes": structure_hashes(expected),
                                "step_hashes": step_hashes(expected),
                                "tags": split_tags(expected.get("System.Tags"))}})
    summary: dict[str, int] = {}
    for case in cases:
        summary[case["outcome"]] = summary.get(case["outcome"], 0) + 1
    return {"schema_version": "1", "operation": "RECOVERY_PREVIEW", "generated_at": _now(),
            "target": plan["target"], "cases": cases, "summary": summary}


def written_fields(op: dict[str, Any], key: str) -> dict[str, Any]:
    """The fields an applied operation wrote, from the writer that produced its content hash: a
    plan prepared by v2.8.0 wrote step text with the earlier single escaping, so its read-back and
    recovery compare with that, not with what today's writer would emit."""
    if op.get("fields"):
        return op["fields"]
    for step_text in ("html", "legacy"):
        if op.get("content_hash") == publication_hash(op["payload"], key, step_text=step_text):
            return work_item_fields(op["payload"], key, step_text=step_text)
    return work_item_fields(op["payload"], key)


def unresolved_verification(prior: dict[str, Any], current: dict[str, Any]) -> str | None:
    """The recorded read-back failure that still describes the remote (same revision, nothing
    written since), or None."""
    verification = prior.get("verification") or {}
    if verification.get("status") in VERIFY_FAILURES and verification.get("rev") is not None \
            and int(verification["rev"]) == int(current["rev"]):
        return verification["status"]
    return None


def record_verification(mapping: dict[str, Any], report: dict[str, Any], plan: dict[str, Any],
                        plan_digest: str) -> dict[str, Any]:
    """Keep each case's read-back outcome in the mapping (PM-31), so a later Prepare cannot call an
    unverified definition UNCHANGED. Only a plan describing the currently mapped definition (same
    content hash) records anything; any later successful write replaces the entry and clears it."""
    entries = mapping.get("test_cases", {})
    planned = {op["export_key"]: op.get("content_hash") for op in plan["operations"]["test_cases"]}
    for case in report["test_cases"]:
        entry = entries.get(case["export_key"])
        if entry is None or case["status"] == "NOT_PUBLISHED" or case.get("work_item_id") is None:
            continue
        if int(entry["external_id"]) != int(case["work_item_id"]) or \
                planned.get(case["export_key"]) != entry.get("content_hash"):
            continue
        entry["verification"] = {"status": case["status"], "rev": case.get("rev"), "plan_digest": plan_digest,
                                 "fields": sorted(d["field"] for d in case.get("differences", []))}
    return mapping


def verify_publication(plan: dict[str, Any], remote: Any, mapping: dict[str, Any]) -> dict[str, Any]:
    """READ-BACK (DF-15): compare every managed field of every published case of the plan with
    the remote Work Item, and every planned placement with the suite's members. Reads only. A
    matching Test Case is a synchronized definition, never an executed test."""
    remote = ReadOnlyRemote(remote)
    target = plan["target"]
    project_id = target["project"]["id"]
    plan_id, root_suite_id = target["plan"]["id"], target["plan"].get("root_suite_id")
    if plan_id is None:  # the plan was created by apply: find it again by its exact name
        named = [p for p in remote.list_test_plans(project_id) if p["name"] == target["plan"]["name"]]
        if len(named) != 1:
            raise PublicationError("TARGET_MISMATCH", f"{len(named)} Test Plans are named {target['plan']['name']!r}")
        plan_id, root_suite_id = named[0]["id"], named[0]["root_suite_id"]
    entries = mapping.get("test_cases", {})
    cases, mismatched = [], 0
    for op in plan["operations"]["test_cases"]:
        key = op["export_key"]
        if op["action"] not in {"CREATE", "UPDATE", "UNCHANGED"}:
            cases.append({"export_key": key, "status": "NOT_PUBLISHED", "action": op["action"]})
            continue
        entry = entries.get(key)
        if not entry:
            cases.append({"export_key": key, "status": "MISSING", "reason": "no mapping entry after apply"})
            mismatched += 1
            continue
        expected = written_fields(op, key)
        detail = remote.get_work_item_detail(project_id, int(entry["external_id"]))
        actual = detail.get("fields") or {}
        differences, representation = compare_fields(expected, actual)
        mismatched += bool(differences)
        unverifiable = differences and all(d.get("class") == "UNVERIFIABLE" for d in differences)
        cases.append({"export_key": key, "work_item_id": int(entry["external_id"]), "rev": detail.get("rev"),
                      "status": "UNVERIFIABLE" if unverifiable else ("MISMATCH" if differences else "VERIFIED"),
                      "differences": differences,
                      **({"representation_only": representation} if representation else {})})
    published = [c["export_key"] for c in cases if c.get("work_item_id")]
    if published and remote.supports("find_test_cases_by_key"):  # a second item claiming the key
        for key, found in remote.find_test_cases_by_key(project_id, published).items():
            others = sorted(int(i["id"]) for i in found if int(i["id"]) != next(
                c["work_item_id"] for c in cases if c["export_key"] == key))
            if others:
                case = next(c for c in cases if c["export_key"] == key)
                if case["status"] == "VERIFIED":
                    mismatched += 1
                case.update(status="DUPLICATED", duplicate_work_items=others)
    work_item = {c["export_key"]: c.get("work_item_id") for c in cases}
    suite_ids = {s["name"]: s.get("suite_id") for s in plan["operations"]["suites"]}
    known = (mapping.get("suites") or {}).get(str(plan_id), {})
    for suite in plan["operations"]["suites"]:
        if suite.get("identity") in known:
            suite_ids[suite["name"]] = known[suite["identity"]]
    suite_ids.update({s["name"]: (target.get("root_suite") or {}).get("id") or root_suite_id
                      for s in plan["operations"]["suites"] if s["action"] == "ROOT"})
    members: dict[Any, list[int]] = {}
    placements = []
    expected_membership = plan.get("expected_membership")  # plans prepared before v2.8.0 lack it
    for placement in plan["operations"]["placements"] if expected_membership is None else expected_membership:
        suite_id = suite_ids.get(placement["suite"])
        if suite_id not in members:
            members[suite_id] = list(remote.list_suite_test_cases(project_id, plan_id, suite_id)) if suite_id else []
        wanted = work_item.get(placement["export_key"])
        count = members[suite_id].count(wanted) if wanted else 0
        status = "VERIFIED" if count == 1 else ("DUPLICATED" if count > 1 else "MISSING")
        mismatched += status != "VERIFIED"
        placements.append({**placement, "suite_id": suite_id, "status": status})
    # PM-12 layout audit, from the members already read (no extra call): an extra member is either
    # an FTD case this plan does not place in that suite (a stale managed placement) or an item
    # FTD does not manage. Both are reported, neither changes the status, and nothing is removed.
    managed = {int(e["external_id"]): key for key, e in (mapping.get("test_cases") or {}).items()
               if e.get("external_id") is not None}
    expected: dict[Any, set[int]] = {}
    for placement in placements:
        if work_item.get(placement["export_key"]):
            expected.setdefault(placement["suite_id"], set()).add(int(work_item[placement["export_key"]]))
    layout = []
    for suite_id, ids in members.items():
        if suite_id is None:
            continue
        extras = [int(i) for i in ids if int(i) not in expected.get(suite_id, set())]
        layout.append({"suite_id": suite_id, "expected": len(expected.get(suite_id, set())), "members": len(ids),
                       "managed_extra": sorted({managed[i] for i in extras if i in managed}),
                       "unrelated_extra": sum(i not in managed for i in extras)})
    statuses = [c["status"] for c in cases]
    unpublished = [c["export_key"] for c in cases if c["status"] == "NOT_PUBLISHED"]
    status = "MISMATCH" if mismatched else ("INCOMPLETE" if unpublished else "VERIFIED")  # UNVERIFIABLE counts as mismatch
    return {"status": status, "remote_writes": 0, "unpublished": unpublished,
            "summary": {"verified": statuses.count("VERIFIED"), "mismatch": statuses.count("MISMATCH"),
                        "unverifiable": statuses.count("UNVERIFIABLE"),
                        "representation_only": sum(bool(c.get("representation_only")) for c in cases),
                        "missing": statuses.count("MISSING"), "not_published": statuses.count("NOT_PUBLISHED"),
                        "duplicated": statuses.count("DUPLICATED"),
                        "placements_verified": sum(p["status"] == "VERIFIED" for p in placements),
                        "placements_failed": sum(p["status"] != "VERIFIED" for p in placements),
                        "managed_extra_placements": sum(len(s["managed_extra"]) for s in layout),
                        "unrelated_extra_members": sum(s["unrelated_extra"] for s in layout)},
            "test_cases": cases, "placements": placements, "layout": layout,
            "note": "read-back of the synchronized definitions; no Test Case was executed"}


def suite_identity(suite: dict[str, Any]) -> str:
    """FTD's stable group id, never the display label (FTD-I05): a renamed or reordered group keeps
    its Azure suite."""
    return str(suite.get("group") or suite.get("identifier") or suite["suite_name"])


def ftd_owned_tag(tag: str) -> bool:
    prefix, separator, _ = tag.partition(":")  # FTD always writes PREFIX:value; a bare prefix is not FTD's
    return tag == MANAGED_TAG or tag.startswith("ftd-key:") or bool(separator and prefix in {p for p, _ in STATUS_TAGS})


def split_tags(value: Any) -> list[str]:
    return [t.strip() for t in str(value or "").split(";") if t.strip()]


def field_hashes(fields: dict[str, Any]) -> dict[str, str]:
    """The base of a later three-way comparison: what FTD wrote, per field (tags as a set)."""
    return {name: _hash({"v": sorted(split_tags(value)) if name == "System.Tags" else value})
            for name, value in fields.items()}


def step_hashes(fields: dict[str, Any]) -> list[str] | None:
    """PM-03: what each step FTD wrote reads as (type, action, expected), one hash per step, so
    the next prepare can name the steps an update changes without reading the remote."""
    parsed = parse_steps(fields.get("Microsoft.VSTS.TCM.Steps"))
    return [_hash({"v": list(step)}) for step in parsed[0]] if parsed else None


def update_changes(prior: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any] | None:
    """PM-03: the managed fields an UPDATE rewrites, against what FTD last wrote, and for Steps
    each step that changes (positionally: an inserted step shifts the later ones), with the text
    it will have. None when the mapping predates field hashes (the preview then says so)."""
    base = prior.get("field_hashes")
    if not base:
        return None
    now = field_hashes(fields)
    changes: dict[str, Any] = {"fields": sorted(n for n in set(now) | set(base) if now.get(n) != base.get(n))}
    old = prior.get("step_hashes")
    if "Microsoft.VSTS.TCM.Steps" in changes["fields"] and old is not None:
        parsed = parse_steps(fields.get("Microsoft.VSTS.TCM.Steps"))
        rendered = parsed[0] if parsed else []
        new = [_hash({"v": list(step)}) for step in rendered]
        steps = []
        for index in range(max(len(old), len(new))):
            kind = ("ADDED" if index >= len(old) else "REMOVED" if index >= len(new)
                    else "CHANGED" if old[index] != new[index] else None)
            if kind:
                steps.append({"step": index + 1, "change": kind,
                              **({"action": rendered[index][1], "expected": rendered[index][2]} if kind != "REMOVED" else {})})
        changes["steps"] = steps
    return changes


# PM-29 in the three-way base: the canonical structure FTD wrote, per structured field, so a
# provider re-serialization after an unrelated revision is not read as a managed edit. Versioned:
# another normalization version falls back to the raw hash (conservative, never a looser match).
STRUCTURE_VERSION = "pm29-1"


def structure_digest(name: str, value: Any) -> str | None:
    """The hash of a structured field's canonical structure (what compare_field calls
    REPRESENTATION_ONLY maps to one digest), or None when it cannot be read."""
    text = str(value or "")
    if len(text) > MAX_STRUCTURED_FIELD:
        return None
    if name == "Microsoft.VSTS.TCM.Steps":
        parsed = parse_steps(text)
        return None if parsed is None else _hash({"v": parsed[1]})
    if name == "System.Description":
        return _hash({"v": html_structure(text)})
    return None


def structure_hashes(fields: dict[str, Any]) -> dict[str, Any]:
    digests = {name: structure_digest(name, fields[name]) for name in STRUCTURED_FIELDS if name in fields}
    return {"version": STRUCTURE_VERSION, "fields": {k: v for k, v in digests.items() if v is not None}}


def three_way(prior: dict[str, Any], detail: dict[str, Any], local_fields: dict[str, Any]) -> dict[str, Any]:
    """Which fields changed remotely since FTD last wrote them (base), and which FTD would change now.
    A manual tag added remotely is not a change of a managed field: FTD keeps it on update."""
    base = prior.get("field_hashes")
    if not base:
        return {"base": "UNKNOWN", "note": "published before v2.7.0; base field values were not recorded"}
    remote_fields = detail.get("fields") or {}
    structure = prior.get("structure_hashes") or {}
    structure = structure.get("fields", {}) if structure.get("version") == STRUCTURE_VERSION else {}
    changed, representation = [], []
    for name, hashed in base.items():
        value = remote_fields.get(name)
        if name == "System.Tags":
            written = set(prior.get("tags") or [])
            if not written <= set(split_tags(value)):
                changed.append(name)  # an FTD-written tag was removed remotely
        elif _hash({"v": value}) != hashed:
            if name in structure and structure_digest(name, value) == structure[name]:
                representation.append(name)  # re-serialized by the provider, same structure
            else:
                changed.append(name)
    local = [name for name, value in field_hashes(local_fields).items() if base.get(name) != value]
    return {"base": "KNOWN", "remote_changed_managed": sorted(changed), "local_changes": sorted(local),
            "both_changed": sorted(set(changed) & set(local)),
            **({"representation_only": sorted(representation)} if representation else {}),
            "remote_rev": detail.get("rev")}


def merge_manual_tags(fields: dict[str, Any], remote_tags: Any, written: list[str] | None) -> dict[str, Any]:
    """Keep tags a person added in Azure (I06): every remote tag FTD did not write is preserved.
    A tag in FTD's own namespaces (`ftd_owned_tag`: exactly `ftd-managed`, `ftd-key:`, `FTD_STATUS:`
    and the other status prefixes) is FTD's whether or not the mapping recorded writing it — the
    same rule Verify uses to report it stale (PM-30) — so the desired set replaces it. Look-alikes
    outside those exact namespaces stay, as manual tags."""
    ours = set(split_tags(fields.get("System.Tags")))
    previous = set(written or [])
    manual = [t for t in split_tags(remote_tags)
              if t not in ours and t not in previous and not ftd_owned_tag(t)]
    if not manual:
        return fields
    return {**fields, "System.Tags": "; ".join(dict.fromkeys([*split_tags(fields.get("System.Tags")), *manual]))}


def requirement_links(package: dict[str, Any], operations: list[dict[str, Any]], remote: Any, project_id: str,
                      can_read: bool) -> list[dict[str, Any]]:
    """Tests/Tested By links (I06) from each published case to the requirement Work Items the user
    mapped (`requirement_mapping` external ids). FTD never guesses a requirement Work Item; an
    existing link is not added again."""
    targets: dict[str, list[int]] = {}
    for requirement in package.get("requirements", []):
        if requirement.get("external_id"):
            for key in requirement.get("test_case_refs", []):
                targets.setdefault(key, []).append(int(requirement["external_id"]))
    links = []
    for op in operations:
        if op["action"] not in {"CREATE", "UPDATE", "UNCHANGED"} or op["export_key"] not in targets:
            continue
        present: set[int] = set()
        if op.get("work_item_id") and can_read:
            detail = remote.get_work_item_detail(project_id, int(op["work_item_id"]))
            present = {int(r["target_id"]) for r in detail.get("relations", []) if r.get("rel") == TESTS_LINK}
        for requirement_id in sorted(set(targets[op["export_key"]]) - present):
            links.append({"export_key": op["export_key"], "requirement_id": requirement_id, "action": "LINK", "rel": TESTS_LINK})
    return links


def publication_preview(plan: dict[str, Any]) -> str:
    """What will be written, and where. The destination must be obvious before any approval."""
    t, s = plan["target"], plan["summary"]
    root = f"{t['root_suite']['name']} ({t['root_suite']['id']})" if t.get("root_suite") else "none (plan root)"
    lines = [
        f"Organization: {t['organization'].get('name') or ''} ({t['organization']['url']})",
        f"Project: {t['project']['name']} ({t['project']['id']})",
        f"Test Plan: {t['plan']['name']} ({t['plan']['id']})",
        f"Root Suite: {root}",
        f"Layout: {t.get('layout', 'grouped')}",
        f"Source: {plan['source'].get('run_id')} + {str(plan['source'].get('package_digest'))[:12]}",
        f"Canonical digest: {plan['source'].get('canonical_digest')}",
        "",
        f"CREATE test cases       {s['create_test_cases']}",
        f"UPDATE test cases       {s['update_test_cases']}",
        f"UNCHANGED               {s['unchanged']}",
        f"CONFLICT                {s['conflicts']}",
        f"SKIPPED                 {s['skipped']}",
        f"CREATE suites           {s['create_suites']}",
        f"REUSE suites            {s['reuse_suites']}",
        f"ADD suite placements    {s['add_suite_placements']}",
        f"DELETE operations       {s['delete_operations']}",
    ]
    lines += reconciliation_lines(plan)
    if t["plan"].get("create"):
        lines[2] = f"Test Plan: {t['plan']['name']} (NEW — created on approval)"
    return "\n".join(lines)


def reconciliation_lines(plan: dict[str, Any]) -> list[str]:
    """The opt-in operations and recoveries of a plan, shown before approval by every preview."""
    r = plan.get("reconciliation") or {}
    extra = [("CREATE test plan", int(bool(r.get("create_plan")))), ("ADOPT by ftd-key", len(r.get("adopted", []))),
             ("REBASE unmanaged edit", len(r.get("rebased", []))), ("RENAME suites", r.get("rename_suites", 0)),
             ("REPAIR failed read-back", len(r.get("verify_repairs", []))),
             ("UPDATE step-text escaping", len(r.get("step_text_escaping", []))),
             ("RUNNER setup step", sum(bool(setup_step_of(op["payload"])) for op in plan["operations"]["test_cases"]
                                       if op["action"] in {"CREATE", "UPDATE"})),
             ("ADD Tests links", r.get("links", 0)), ("DUPLICATE ftd-key", len(r.get("duplicate_keys", []))),
             ("UNCERTAIN previous CREATE", len(r.get("uncertain_creates", [])))]
    return [f"{label:<24}{count}" for label, count in extra if count] + change_lines(plan)


def change_lines(plan: dict[str, Any]) -> list[str]:
    """PM-03: what each UPDATE rewrites, so approval is of the content, not of a count."""
    lines = []
    for op in plan["operations"]["test_cases"]:
        if op["action"] != "UPDATE":
            continue
        changes = op.get("changes")
        where = f"  {op['export_key']} (#{op.get('work_item_id')})"
        if op.get("reason") == "VERIFY_MISMATCH_REPAIR":
            lines.append(f"{where}: rewrite what the last read-back found different")
        elif not changes:
            lines.append(f"{where}: changed fields unknown (mapped before field hashes; see the plan payload)")
        else:
            names = []
            for name in changes["fields"]:
                short = name.rsplit(".", 1)[-1]
                if name == "Microsoft.VSTS.TCM.Steps" and "steps" in changes:
                    detail = ", ".join(f"{s['step']} {s['change'].lower()}" for s in changes["steps"]) or "markup only"
                    short = f"{short} [{detail}]"
                names.append(short)
            lines.append(f"{where}: {', '.join(names) or 'no managed field (writer contract)'}")
    return (["", "UPDATE changes (step texts in the plan):"] + lines) if lines else []


PLAN_SEAL = "plan_digest"


def plan_seal(plan: dict[str, Any]) -> str:
    """PM-03: the digest of everything a plan would do (target, selection, every operation and
    payload). Prepare stores it in the plan; the approval phrase quotes it."""
    return stable_digest({key: value for key, value in plan.items() if key != PLAN_SEAL})


def seal_plan(plan: dict[str, Any]) -> dict[str, Any]:
    plan[PLAN_SEAL] = plan_seal(plan)
    return plan


def check_plan_seal(plan: dict[str, Any]) -> None:
    """Fail closed when the plan on disk is not the one prepare wrote and the preview showed."""
    if not plan.get(PLAN_SEAL):
        raise PublicationError("PLAN_UNBOUND", "this plan carries no digest (prepared by an older FTD); prepare again")
    if plan[PLAN_SEAL] != plan_seal(plan):
        raise PublicationError("PLAN_CHANGED", "the plan changed after prepare, so it is not the plan that was "
                                               "previewed and approved; prepare again")


def approval_phrase(plan: dict[str, Any]) -> str:
    """The typed approval names the destination and the exact plan (its digest prefix): approving
    one preview never approves another plan for the same destination."""
    phrase = f"PUBLISH {plan['target']['project']['name']} / {plan['target']['plan']['name']}"
    return f"{phrase} #{plan[PLAN_SEAL][:12]}" if plan.get(PLAN_SEAL) else phrase


def apply_publication_plan(
    plan: dict[str, Any], remote: Any, mapping: dict[str, Any], *,
    confirmation: str | None = None, approved: bool = False,
    journal: Any = None, checkpoint: Any = None, snapshot: Any = None,
) -> dict[str, Any]:
    """APPLY: revalidate the exact target and remote versions, then write only after explicit
    approval. Any mismatch or new conflict stops before the first write.

    `journal(event)` receives an INTENT before and a DONE after every remote write (durable
    receipts, FTD-I08) and `checkpoint(mapping)` persists the mapping after every write, so an
    interruption leaves a record of what was written and nothing is created twice on retry."""
    result = {"status": "NOT_APPLIED", "writes": 0, "preview": publication_preview(plan)}
    target = plan["target"]
    creating_plan = bool(target["plan"].get("create"))
    current = resolve_target(ReadOnlyRemote(remote), {
        "organization": target["organization"]["url"], "project": target["project"]["id"],
        "plan": target["plan"]["name"] if creating_plan else target["plan"]["id"],
        "root_suite": (target.get("root_suite") or {}).get("id"), "create_plan": creating_plan})
    if creating_plan and not current["plan"].get("create"):
        raise PublicationError("TARGET_MISMATCH", f"a Test Plan named {target['plan']['name']!r} appeared since prepare; "
                                                  "prepare again")
    if (current["project"]["id"], current["plan"]["id"]) != (target["project"]["id"], target["plan"]["id"]):
        raise PublicationError("TARGET_MISMATCH", "the remote target differs from the one this plan was prepared for")
    if plan["summary"]["conflicts"]:
        return {**result, "status": "CONFLICTS", "reason": "resolve the plan's conflicts and prepare again"}
    project_id, plan_id = target["project"]["id"], target["plan"]["id"]
    # every operation that relies on a remote revision: updates, and the no-write adopt/rebase
    updates = [op for op in plan["operations"]["test_cases"]
               if op["action"] == "UPDATE" or (op["action"] == "UNCHANGED" and op.get("expected_rev") is not None)]
    now_items = remote.get_work_items(project_id, [int(op["work_item_id"]) for op in updates]) if updates else {}
    changed = [op["export_key"] for op in updates
               if int(now_items.get(int(op["work_item_id"]), {}).get("rev", -1)) != int(op["expected_rev"])]
    if changed:
        return {**result, "status": "CONFLICTS", "reason": f"remote Test Cases changed since prepare: {changed}"}
    if not (approved or confirmation == approval_phrase(plan)):
        return {**result, "status": "APPROVAL_REQUIRED",
                "reason": f"type {approval_phrase(plan)!r} to confirm, or pass the explicit approval flag"}
    if snapshot is not None:
        # PM-11: what each Work Item held before FTD rewrites it, and the placements FTD adds, kept
        # before the first write so a person can restore or undo them; FTD itself never deletes
        snapshot({"plan_digest": plan.get(PLAN_SEAL), "project_id": project_id, "plan_id": plan_id,
                  "test_cases": [{"export_key": op["export_key"], "work_item_id": int(op["work_item_id"]),
                                  "rev": int(now_items[int(op["work_item_id"])]["rev"]),
                                  "fields": now_items[int(op["work_item_id"])].get("fields")}
                                 for op in updates if op["action"] == "UPDATE" or op.get("adopt")],
                  "placements_added": plan["operations"]["placements"]})
    record = journal or (lambda event: None)
    save = checkpoint or (lambda value: None)
    entries = mapping.setdefault("test_cases", {})
    work_item_of: dict[str, int] = {}
    writes = 0
    parent_id = (target.get("root_suite") or {}).get("id") or target["plan"].get("root_suite_id")
    if creating_plan:
        record({"event": "INTENT", "kind": "create_test_plan", "name": target["plan"]["name"]})
        created_plan = remote.create_test_plan(project_id, target["plan"]["name"])
        writes += 1
        plan_id, parent_id = int(created_plan["id"]), int(created_plan["root_suite_id"])
        record({"event": "DONE", "kind": "create_test_plan", "plan_id": plan_id, "root_suite_id": parent_id})
    for op in plan["operations"]["test_cases"]:
        key = op["export_key"]
        writing = op["action"] in {"CREATE", "UPDATE"} or op.get("adopt")
        fields = op.get("fields") or (work_item_fields(op["payload"], key) if writing else None)
        if op["action"] == "CREATE":
            record({"event": "INTENT", "kind": "create_test_case", "export_key": key})
            created = remote.create_test_case(project_id, fields)
            writes += 1
            work_item_of[key] = int(created["id"])
            entries[key] = {"external_id": str(created["id"]), "project_id": project_id,
                            "last_synchronized_version": created["rev"], "content_hash": op["content_hash"],
                            "field_hashes": field_hashes(fields), "structure_hashes": structure_hashes(fields),
                            "step_hashes": step_hashes(fields),
                            "tags": split_tags(fields.get("System.Tags"))}
            record({"event": "DONE", "kind": "create_test_case", "export_key": key, "work_item_id": int(created["id"]),
                    "rev": created["rev"]})
            save(mapping)
        elif op["action"] == "UPDATE":
            prior = entries.get(key) or {}
            remote_tags = now_items.get(int(op["work_item_id"]), {}).get("tags")
            written = merge_manual_tags(fields, remote_tags, prior.get("tags") if prior else None)
            record({"event": "INTENT", "kind": "update_test_case", "export_key": key, "work_item_id": int(op["work_item_id"]),
                    "expected_rev": int(op["expected_rev"]), "reason": op.get("reason")})
            updated = remote.update_test_case(project_id, int(op["work_item_id"]), written, int(op["expected_rev"]))
            writes += 1
            work_item_of[key] = int(op["work_item_id"])
            entries[key] = {"external_id": str(op["work_item_id"]), "project_id": project_id,
                            "last_synchronized_version": updated["rev"], "content_hash": op["content_hash"],
                            "field_hashes": field_hashes(fields), "structure_hashes": structure_hashes(fields),
                            "step_hashes": step_hashes(fields),
                            "tags": split_tags(fields.get("System.Tags"))}
            record({"event": "DONE", "kind": "update_test_case", "export_key": key, "rev": updated["rev"]})
            save(mapping)
        elif op["action"] == "UNCHANGED" and op.get("adopt"):  # PM-01: adopt without a remote write
            record({"event": "INTENT", "kind": "adopt_test_case", "export_key": key, "work_item_id": int(op["work_item_id"]),
                    "expected_rev": int(op["expected_rev"])})
            work_item_of[key] = int(op["work_item_id"])
            entries[key] = {"external_id": str(op["work_item_id"]), "project_id": project_id,
                            "last_synchronized_version": int(op["expected_rev"]), "content_hash": op["content_hash"],
                            "field_hashes": field_hashes(fields), "structure_hashes": structure_hashes(fields),
                            "step_hashes": step_hashes(fields),
                            "tags": split_tags(fields.get("System.Tags"))}
            save(mapping)
            record({"event": "DONE", "kind": "adopt_test_case", "export_key": key, "rev": int(op["expected_rev"])})
        elif op["action"] == "UNCHANGED":
            work_item_of[key] = int(op["work_item_id"])
            if op.get("rebased_from_rev") is not None:  # unmanaged remote edit accepted: no write
                entries[key]["last_synchronized_version"] = int(op["expected_rev"])
                save(mapping)
    suite_of: dict[str, int] = {}
    known = mapping.setdefault("suites", {})
    for suite in plan["operations"]["suites"]:
        if suite["action"] == "CREATE":
            record({"event": "INTENT", "kind": "create_suite", "name": suite["name"]})
            suite_of[suite["name"]] = int(remote.create_suite(project_id, plan_id, parent_id, suite["name"])["id"])
            writes += 1
            record({"event": "DONE", "kind": "create_suite", "name": suite["name"], "suite_id": suite_of[suite["name"]]})
        elif suite["action"] == "ROOT":  # root-only layout: the plan root (known only now when created)
            suite_of[suite["name"]] = int(parent_id)
        elif suite["action"] in {"REUSE", "RENAME"}:
            suite_of[suite["name"]] = int(suite["suite_id"])
            if suite["action"] == "RENAME":
                record({"event": "INTENT", "kind": "rename_suite", "suite_id": int(suite["suite_id"]), "name": suite["name"]})
                remote.rename_suite(project_id, plan_id, int(suite["suite_id"]), suite["name"])
                writes += 1
                record({"event": "DONE", "kind": "rename_suite", "suite_id": int(suite["suite_id"])})
        if suite["name"] in suite_of and suite.get("identity"):
            known.setdefault(str(plan_id), {})[suite["identity"]] = suite_of[suite["name"]]
    save(mapping)
    for name, suite_id in suite_of.items():
        ids = [work_item_of[p["export_key"]] for p in sorted(plan["operations"]["placements"], key=lambda p: p["order"])
               if p["suite"] == name and p["export_key"] in work_item_of]
        if ids:
            record({"event": "INTENT", "kind": "add_test_cases_to_suite", "suite_id": suite_id, "work_item_ids": ids})
            remote.add_test_cases_to_suite(project_id, plan_id, suite_id, ids)
            writes += 1
            record({"event": "DONE", "kind": "add_test_cases_to_suite", "suite_id": suite_id})
    for link in plan["operations"].get("links", []):
        test_case_id = work_item_of.get(link["export_key"])
        if test_case_id is None:
            continue
        record({"event": "INTENT", "kind": "add_requirement_link", "export_key": link["export_key"],
                "requirement_id": link["requirement_id"]})
        linked = remote.add_requirement_link(project_id, test_case_id, int(link["requirement_id"]))
        writes += 1
        entries[link["export_key"]]["last_synchronized_version"] = linked["rev"]  # a link is a new revision
        record({"event": "DONE", "kind": "add_requirement_link", "export_key": link["export_key"], "rev": linked["rev"]})
        save(mapping)
    return {**result, "status": "APPLIED", "writes": writes, "mapping": mapping}


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


# --- credentials and the REST remote (runtime only; never persisted) ------------------------

class CredentialProvider(Protocol):
    def authorization_header(self) -> str: ...


class EnvironmentCredential:
    """A short-lived credential the user put in an environment variable they name explicitly."""

    def __init__(self, variable: str):
        self.variable = variable

    def authorization_header(self) -> str:
        import base64
        import os
        value = os.environ.get(self.variable, "")
        if not value:
            raise PublicationError("CREDENTIAL_MISSING", f"environment variable {self.variable} is empty")
        return "Basic " + base64.b64encode(f":{value}".encode()).decode()

    def __repr__(self) -> str:
        return f"EnvironmentCredential({self.variable!r})"


AZURE_DEVOPS_RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"  # Azure DevOps application id (public)


def _find_azure_cli() -> str:
    """Locate the installed Azure CLI executable/shim for this platform.

    On Windows the CLI is installed as `az.cmd` (a batch shim), not `az.exe`. A bare
    `subprocess.run(["az", ...])` fails there with `[WinError 2] The system cannot find the
    file specified`, because `CreateProcess` does not apply `PATHEXT` resolution the way a
    shell does. `shutil.which` performs that same resolution (checking `PATHEXT` on Windows)
    without a shell and without building a command string, so every platform resolves the
    real executable path through it before it is placed in a structured argument list.
    """
    import shutil
    executable = shutil.which("az")
    if not executable:
        raise PublicationError(
            "AZURE_CLI_UNAVAILABLE",
            "the Azure CLI ('az') was not found on PATH. Install it "
            "(https://learn.microsoft.com/cli/azure/install-azure-cli) or use --auth interactive "
            "or --auth env:<VARIABLE> instead."
        )
    return executable


class AzureCliCredential:
    """The user's existing Azure CLI session (`az login`).

    The executable is resolved once per token fetch with `shutil.which` — never a shell,
    never a concatenated command string — and the resulting access token is cached in memory
    for a short, conservative window so repeated REST calls do not each spawn a new `az`
    process. Nothing is written to disk or logged.
    """

    RESOURCE = AZURE_DEVOPS_RESOURCE
    _CACHE_SECONDS = 300  # conservative; az itself also caches/refreshes independently

    def __init__(self) -> None:
        self._token: str | None = None
        self._token_until: float = 0.0

    def authorization_header(self) -> str:
        import time
        now = time.monotonic()
        if self._token is None or now >= self._token_until:
            self._token = self._fetch_token()
            self._token_until = now + self._CACHE_SECONDS
        return "Bearer " + self._token

    def _fetch_token(self) -> str:
        import subprocess
        executable = _find_azure_cli()
        try:
            result = subprocess.run(
                [executable, "account", "get-access-token", "--resource", self.RESOURCE,
                 "--query", "accessToken", "-o", "tsv"],
                capture_output=True, text=True, check=False,
            )
        except OSError as exc:
            raise PublicationError("AZURE_CLI_UNAVAILABLE", f"could not run the Azure CLI ({executable}): {exc}") from exc
        token = result.stdout.strip()
        if result.returncode != 0 or not token:
            detail = (result.stderr or result.stdout or "").strip()
            raise PublicationError(
                "AZURE_CLI_NOT_AUTHENTICATED",
                "the Azure CLI has no usable session for Azure DevOps. Run `az login` (Azure "
                "DevOps-only accounts without an Azure subscription: `az login "
                "--allow-no-subscriptions`)." + (f" Detail: {detail[:300]}" if detail else "")
            )
        return token

    def __repr__(self) -> str:
        return "AzureCliCredential()"


class InteractiveCredential:
    """Microsoft Entra interactive sign-in through the optional azure-identity package.

    One `InteractiveBrowserCredential` is created lazily and kept for the lifetime of this
    object; azure-identity's own token cache then serves later `get_token` calls, refreshing
    silently only when a token nears expiry. `RestAzureRemote` asks for a fresh Authorization
    header on every REST call, so without this reuse each of those calls built a brand new
    credential and forced a fresh interactive browser sign-in — the browser opens at most
    once per publisher session instead. The token itself is never written anywhere.
    """

    def __init__(self) -> None:
        self._credential: Any = None  # the real InteractiveBrowserCredential, built once

    def _browser_credential(self) -> Any:
        if self._credential is None:
            try:
                from azure.identity import InteractiveBrowserCredential  # type: ignore
            except ImportError as exc:
                raise PublicationError("CREDENTIAL_UNAVAILABLE", "install azure-identity for interactive sign-in") from exc
            self._credential = InteractiveBrowserCredential()
        return self._credential

    def authorization_header(self) -> str:
        credential = self._browser_credential()
        try:
            token = credential.get_token(f"{AZURE_DEVOPS_RESOURCE}/.default")
        except Exception as exc:  # azure.core.exceptions.ClientAuthenticationError and friends
            raise PublicationError("INTERACTIVE_AUTH_FAILED", f"interactive sign-in failed or was cancelled: {exc}") from exc
        return "Bearer " + token.token

    def __repr__(self) -> str:
        return "InteractiveCredential()"


class RestAzureRemote:
    """Azure DevOps REST calls for publication v1. The credential header is computed per
    request and never stored; there is no delete method and no generic request method."""

    API = "api-version=7.1"

    def __init__(self, organization_url: str, credential: CredentialProvider, opener: Any = None):
        self.url = organization_url.rstrip("/")
        self._credential = credential
        self._opener = opener

    def _call(self, method: str, path: str, body: Any = None, content_type: str = "application/json") -> Any:
        import urllib.request
        if method not in {"GET", "POST", "PATCH"}:
            raise PublicationError("FORBIDDEN_OPERATION", f"{method} is not allowed by publication v1")
        separator = "&" if "?" in path else "?"
        request = urllib.request.Request(f"{self.url}/{path}{separator}{self.API}", method=method,
                                         data=None if body is None else json.dumps(body).encode("utf-8"))
        request.add_header("Authorization", self._credential.authorization_header())
        request.add_header("Content-Type", content_type)
        opener = self._opener or urllib.request.urlopen
        with opener(request) as response:
            raw = response.read()
        return json.loads(raw) if raw else None

    def organization(self) -> dict[str, Any]:
        return {"url": self.url, "name": self.url.rsplit("/", 1)[-1]}

    def list_projects(self) -> list[dict[str, Any]]:
        return [{"id": p["id"], "name": p["name"]} for p in self._call("GET", "_apis/projects")["value"]]

    def list_test_plans(self, project_id: str) -> list[dict[str, Any]]:
        return [{"id": p["id"], "name": p["name"], "root_suite_id": (p.get("rootSuite") or {}).get("id")}
                for p in self._call("GET", f"{project_id}/_apis/testplan/plans")["value"]]

    def list_suites(self, project_id: str, plan_id: int) -> list[dict[str, Any]]:
        return [{"id": s["id"], "name": s["name"], "parent_id": (s.get("parentSuite") or {}).get("id")}
                for s in self._call("GET", f"{project_id}/_apis/testplan/Plans/{plan_id}/suites")["value"]]

    def list_suite_test_cases(self, project_id: str, plan_id: int, suite_id: int) -> list[int]:
        items = self._call("GET", f"{project_id}/_apis/testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase")["value"]
        return [int(i["workItem"]["id"]) for i in items]

    def list_plan_test_cases(self, project_id: str, plan_id: int) -> list[dict[str, Any]]:
        found = []
        for suite in self.list_suites(project_id, plan_id):
            items = self._call("GET", f"{project_id}/_apis/testplan/Plans/{plan_id}/Suites/{suite['id']}/TestCase")["value"]
            found += [{"id": int(i["workItem"]["id"]), "title": i["workItem"].get("name", "")} for i in items]
        return found

    def test_case_history(self, project_id: str, plan_id: int, work_item_id: int) -> dict[str, Any]:
        """Read-only: the test points of this Test Case in the plan and whether any was ever run.
        Execution results and their evidence are only read, never written."""
        results = 0
        for suite in self.list_suites(project_id, plan_id):
            points = self._call("GET", f"{project_id}/_apis/testplan/Plans/{plan_id}/Suites/{suite['id']}"
                                       f"/TestPoint?testCaseId={int(work_item_id)}")["value"]
            for point in points:
                last = point.get("results") or {}
                outcome = str(last.get("outcome") or "").casefold()
                if last.get("lastTestRunId") or outcome not in {"", "unspecified", "none", "notapplicable"}:
                    results += 1
        return {"executed": results > 0, "results": results, "evidence": "NOT_QUERIED"}

    def get_work_items(self, project_id: str, ids: list[int]) -> dict[int, dict[str, Any]]:
        if not ids:
            return {}
        items = self._call("GET", f"{project_id}/_apis/wit/workitems?ids={','.join(map(str, ids))}&errorPolicy=omit")["value"]
        return {int(i["id"]): {"id": int(i["id"]), "rev": int(i["rev"]), "title": i["fields"].get("System.Title"),
                               "tags": i["fields"].get("System.Tags", ""), "fields": i["fields"]} for i in items if i}

    def create_test_case(self, project_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        patch = [{"op": "add", "path": f"/fields/{k}", "value": v} for k, v in fields.items()]
        item = self._call("POST", f"{project_id}/_apis/wit/workitems/$Test%20Case", patch, "application/json-patch+json")
        return {"id": int(item["id"]), "rev": int(item["rev"])}

    def update_test_case(self, project_id: str, work_item_id: int, fields: dict[str, Any], expected_rev: int) -> dict[str, Any]:
        patch = [{"op": "test", "path": "/rev", "value": expected_rev},
                 *({"op": "add", "path": f"/fields/{k}", "value": v} for k, v in fields.items())]
        item = self._call("PATCH", f"{project_id}/_apis/wit/workitems/{work_item_id}", patch, "application/json-patch+json")
        return {"id": int(item["id"]), "rev": int(item["rev"])}

    def find_test_cases_by_key(self, project_id: str, keys: list[str]) -> dict[str, list[dict[str, Any]]]:
        """Read-only WIQL lookup of FTD-managed Test Cases by their `ftd-key:` tag (recovers a CREATE
        whose response was lost). WIQL is a POST but never writes."""
        wanted = set(keys)
        query = ("SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project "
                 f"AND [System.WorkItemType] = 'Test Case' AND [System.Tags] CONTAINS '{MANAGED_TAG}'")
        ids = [int(w["id"]) for w in (self._call("POST", f"{project_id}/_apis/wit/wiql", {"query": query}) or {})
               .get("workItems", [])]
        found: dict[str, list[dict[str, Any]]] = {}
        for start in range(0, len(ids), 200):
            for item in self.get_work_items(project_id, ids[start:start + 200]).values():
                for tag in split_tags(item.get("tags")):
                    if tag.startswith("ftd-key:") and tag[8:] in wanted:
                        found.setdefault(tag[8:], []).append({"id": item["id"], "rev": item["rev"]})
        return found

    def get_work_item_detail(self, project_id: str, work_item_id: int) -> dict[str, Any]:
        item = self._call("GET", f"{project_id}/_apis/wit/workitems/{int(work_item_id)}?$expand=relations")
        relations = [{"rel": r.get("rel"), "target_id": int(str(r.get("url", "")).rstrip("/").rsplit("/", 1)[-1])}
                     for r in item.get("relations") or [] if str(r.get("url", "")).rstrip("/").rsplit("/", 1)[-1].isdigit()]
        return {"id": int(item["id"]), "rev": int(item["rev"]), "fields": item.get("fields", {}), "relations": relations}

    def add_requirement_link(self, project_id: str, test_case_id: int, requirement_id: int) -> dict[str, Any]:
        patch = [{"op": "add", "path": "/relations/-",
                  "value": {"rel": TESTS_LINK, "url": f"{self.url}/_apis/wit/workItems/{int(requirement_id)}"}}]
        item = self._call("PATCH", f"{project_id}/_apis/wit/workitems/{int(test_case_id)}", patch, "application/json-patch+json")
        return {"id": int(item["id"]), "rev": int(item["rev"])}

    def create_test_plan(self, project_id: str, name: str) -> dict[str, Any]:
        plan = self._call("POST", f"{project_id}/_apis/testplan/plans", {"name": name})
        return {"id": int(plan["id"]), "root_suite_id": int((plan.get("rootSuite") or {})["id"])}

    def rename_suite(self, project_id: str, plan_id: int, suite_id: int, name: str) -> None:
        self._call("PATCH", f"{project_id}/_apis/testplan/Plans/{plan_id}/suites/{suite_id}", {"name": name})

    def create_suite(self, project_id: str, plan_id: int, parent_suite_id: int, name: str) -> dict[str, Any]:
        body = {"suiteType": "staticTestSuite", "name": name, "parentSuite": {"id": parent_suite_id}}
        return {"id": int(self._call("POST", f"{project_id}/_apis/testplan/Plans/{plan_id}/suites", body)["id"])}

    def add_test_cases_to_suite(self, project_id: str, plan_id: int, suite_id: int, work_item_ids: list[int]) -> None:
        body = [{"workItem": {"id": work_item_id}} for work_item_id in work_item_ids]
        self._call("POST", f"{project_id}/_apis/testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase", body)

    def __repr__(self) -> str:
        return f"RestAzureRemote({self.url!r})"
