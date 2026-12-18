#!/usr/bin/env python3
"""Generation profiles (addendum rev. 2, front T): how a run materializes its design, as separate
axes, with presets over them. The single owner of the vocabulary and its rules.

The semantic authority never changes with a profile: every claim with destination TEST is still
exercised, witnessed by the step that observes it, traced and judged. A profile only decides how
those checks are *materialized* into Test Cases, and it is applied directly by the model while it
designs (no atomic suite is generated first and compacted afterwards).

- granularity LEGACY (the default) is the pre-profile contract, byte-identical: one claim per Test
  Case unless the case explains an indivisible contract. ATOMIC is the same runtime rule, stated
  explicitly. BALANCED lets one case carry several claims observed after one shared action
  (SAME_ACTION_OBSERVATIONS). CONSOLIDATED also allows a sequence that shares its setup
  (SHARED_SETUP_SEQUENCE). Either way the model declares the consolidation and why; the runtime
  checks that each claim is observed by its own step, so every check keeps its own verdict.
- modality states who will run the suite (a preference carried to the model; it never changes
  what is true, and never makes anything PASS).
- design_scope FULL (the default) materializes every expansion candidate it accepts. RISK_FOCUSED
  keeps every authority obligation, but it may leave a lower-risk expansion candidate OUT_OF_SCOPE
  with a stated reason. Each exclusion is listed in the index and the reports, so the suite never
  claims full coverage silently. IMPACTED needs an inventory of what a change touches; until that
  exists it is refused instead of silently narrowing coverage.

Nothing here reads meaning from wording: the runtime checks presence, consistency and structure.
"""
from __future__ import annotations

from typing import Any

GRANULARITIES = ("LEGACY", "ATOMIC", "BALANCED", "CONSOLIDATED")
MODALITIES = ("UNSPECIFIED", "MANUAL", "ASSISTED", "AUTOMATED", "MIXED")
DESIGN_SCOPES = ("FULL", "RISK_FOCUSED")
NOT_YET = {"design_scope": ("IMPACTED",)}
CONSOLIDATION_KINDS = {"BALANCED": ("SAME_ACTION_OBSERVATIONS",),
                       "CONSOLIDATED": ("SAME_ACTION_OBSERVATIONS", "SHARED_SETUP_SEQUENCE")}
DEFAULT = {"granularity": "LEGACY", "modality": "UNSPECIFIED", "design_scope": "FULL"}
PRESETS = {
    "legacy": {}, "standard": {},
    "atomic": {"granularity": "ATOMIC"},
    "balanced": {"granularity": "BALANCED"},
    "manual-compact": {"granularity": "CONSOLIDATED", "modality": "MANUAL"},
    # one canonical design; consolidated cases are the manual view, the handoff's per-claim checks the FTE view
    "hybrid": {"granularity": "BALANCED", "modality": "MIXED"},
    # every authority obligation stays covered; only expansion candidates may be declared OUT_OF_SCOPE
    "risk-focused": {"design_scope": "RISK_FOCUSED"},
}
PRESETS_NOT_YET: dict[str, str] = {}
AXES = tuple(DEFAULT)
# modalities where people execute cases: their fixtures must say how to find or prepare them (T07)
HUMAN_MODALITIES = ("MANUAL", "ASSISTED", "MIXED")


class ProfileError(ValueError):
    """A profile request that is unknown, not implemented yet, or contradictory."""


def _value(axis: str, raw: Any) -> str:
    value = str(raw).strip().upper().replace("-", "_")
    allowed = {"granularity": GRANULARITIES, "modality": MODALITIES, "design_scope": DESIGN_SCOPES}[axis]
    if value in NOT_YET.get(axis, ()):
        raise ProfileError(f"{axis} {value} is not implemented yet; FULL or RISK_FOCUSED (declared exclusions)")
    if value not in allowed:
        raise ProfileError(f"{axis} must be one of {list(allowed)} (got {raw!r})")
    return value


def from_preset(name: Any) -> dict[str, str]:
    key = str(name).strip().lower()
    if key in PRESETS_NOT_YET:
        raise ProfileError(f"profile {key!r} is not available yet: {PRESETS_NOT_YET[key]}")
    if key not in PRESETS:
        raise ProfileError(f"profile must be one of {sorted(PRESETS)} (got {name!r})")
    return dict(PRESETS[key])


def validate(request: Any) -> list[str]:
    """Errors of a `profile` object from a normalized instructions request: {preset?, granularity?,
    modality?, design_scope?}."""
    if request is None:
        return []
    if not isinstance(request, dict):
        return ["profile must be an object {preset?, granularity?, modality?, design_scope?}"]
    errors = [f"profile has unknown keys {sorted(set(request) - {'preset', *AXES})}"] \
        if set(request) - {"preset", *AXES} else []
    try:
        if request.get("preset") is not None:
            from_preset(request["preset"])
        for axis in AXES:
            if request.get(axis) is not None:
                _value(axis, request[axis])
    except ProfileError as exc:
        errors.append(str(exc))
    return errors


def layer(explicit: dict[str, Any], from_file: dict[str, Any] | None) -> tuple[dict[str, str], dict[str, str]]:
    """The effective profile and the provenance of each axis. Per axis: an explicit axis > the
    explicit preset > the file's axis > the file's preset > the default. An ambiguous or missing
    request never narrows anything: the default is the full legacy contract."""
    from_file = from_file or {}
    explicit_preset = from_preset(explicit["preset"]) if explicit.get("preset") else {}
    file_preset = from_preset(from_file["preset"]) if from_file.get("preset") else {}
    effective, provenance = {}, {}
    for axis in AXES:
        for value, origin in ((explicit.get(axis), "EXPLICIT"), (explicit_preset.get(axis), "EXPLICIT_PRESET"),
                              (from_file.get(axis), "INSTRUCTIONS"), (file_preset.get(axis), "INSTRUCTIONS_PRESET"),
                              (DEFAULT[axis], "DEFAULT")):
            if value not in (None, ""):
                effective[axis], provenance[f"profile.{axis}"] = _value(axis, value), origin
                break
    return effective, provenance


def effective(profile: dict[str, Any] | None) -> dict[str, str]:
    """A profile as a run records it: every axis present and valid. A partial request (one axis, or
    a preset such as `risk-focused`) is completed from the default, never left half-specified."""
    if not profile:
        return dict(DEFAULT)
    if not isinstance(profile, dict):
        raise ProfileError("profile must be an object {preset?, granularity?, modality?, design_scope?}")
    unknown = set(profile) - {"preset", *AXES}
    if unknown:
        raise ProfileError(f"profile has unknown keys {sorted(unknown)}")
    return layer(profile, None)[0]


def is_default(profile: dict[str, Any] | None) -> bool:
    return not profile or all(profile.get(axis, DEFAULT[axis]) == DEFAULT[axis] for axis in AXES)


# T09: the first model stage each axis changes, so a run derived with another profile redoes only that
# stage and the ones after it. Granularity shapes the designed cases, design scope the expansion
# dispositions, modality the procedures (data and steps for that executor).
MODEL_STAGE_ORDER = ("design", "expansion", "procedures")
AXIS_FIRST_STAGE = {"granularity": "design", "design_scope": "expansion", "modality": "procedures"}


def first_affected_stage(previous: dict[str, Any] | None, current: dict[str, Any] | None) -> tuple[str | None, list[str]]:
    """The earliest model stage a profile change invalidates, and the axes that changed. The hybrid
    rule (MIXED with a consolidating granularity) asks design for checks that stand alone, so moving
    into or out of MIXED there reaches design."""
    before, after = effective(previous), effective(current)
    changed = [axis for axis in AXES if before[axis] != after[axis]]
    stages = [AXIS_FIRST_STAGE[axis] for axis in changed]
    if "modality" in changed and consolidates(after) and "MIXED" in (before["modality"], after["modality"]):
        stages.append("design")
    first = min(stages, key=MODEL_STAGE_ORDER.index) if stages else None
    return first, changed


def consolidates(profile: dict[str, Any] | None) -> bool:
    return bool(profile) and profile.get("granularity") in CONSOLIDATION_KINDS


def guidance(profile: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the work order tells the model about a non-default profile (None for the default)."""
    if is_default(profile):
        return None
    granularity = profile["granularity"]
    rules = ["Every claim with destination TEST is still exercised and witnessed: a profile changes how checks are "
             "grouped into Test Cases, never which obligations exist, and never makes a check PASS."]
    if granularity in CONSOLIDATION_KINDS:
        kinds = CONSOLIDATION_KINDS[granularity]
        rules += [
            "Design the consolidated cases directly; do not write one case per claim and merge them afterwards.",
            "A case may exercise several claims only when they are judged after a shared action or setup that is "
            "really the same for all of them (same actor, starting state and environment, safe reset between checks). "
            "Declare it on the test: consolidation = {kind: one of %s, rationale: why one execution serves all these "
            "checks, continue_after_failure: true|false, failure_note: what a failed check means for the next ones, "
            "checks: [{claim: <claim key>, failure_domain, expected}] — one per claim, in the run locale}."
            % list(kinds),
            "In procedures, claim_steps maps every claim of a consolidated case to its own step with its own expected "
            "result: each check keeps an independent verdict.",
            "Keep separate any check that changes or destroys data another check relies on, any permission or security "
            "check, concurrency, retries, recovery, and any failure that would hide the following checks, unless the "
            "case keeps independence and diagnosis (and says how).",
            "Never group by similar titles, the same screen or endpoint, or to reach a number of cases: different input "
            "channels, permissions, states, rules or oracles stay explicit variants.",
        ]
    else:
        rules.append("ATOMIC: one claim per Test Case unless the case explains an indivisible contract (the legacy rule).")
    if profile.get("design_scope") == "RISK_FOCUSED":
        rules.append("RISK_FOCUSED scope: every claim of the authority is still covered and all 17 dimensions are "
                     "evaluated. An expansion candidate you decide not to materialize for risk reasons gets the "
                     "disposition OUT_OF_SCOPE with a reason (at least five words, saying which risk makes it "
                     "lower priority). It is listed in the suite and the reports: the suite does not claim full coverage.")
    if profile["modality"] == "MIXED" and granularity in CONSOLIDATION_KINDS:
        rules.append("Hybrid views: a person runs each consolidated case once; an automated executor (FTE) runs each "
                     "check of it on its own from the handoff. Write every check so it stands alone for that executor.")
    if profile["modality"] != "UNSPECIFIED":
        rules.append(f"Modality {profile['modality']}: write steps and data so that executor can run them; it changes "
                     "ergonomics, never the oracle.")
    if profile["modality"] in HUMAN_MODALITIES:
        rules.append("People run these cases, often without knowing the system. In procedures, each test_data row keeps "
                     "its fixture name (automation and the FTE rely on it) and adds, from the sources: entity (what kind "
                     "of existing record, actor or device it is, when it must be found rather than typed), eligibility "
                     "(the conditions it must satisfy to be usable), how_to_obtain (where and how a tester finds or "
                     "prepares one: screen, filter, query or setup action; never a credential or personal data) and "
                     "differs_from (how it differs from the case's other fixtures of the same entity). When no source "
                     "says how to obtain it, declare a MISSING_FIXTURE unknown naming it instead of inventing a path. "
                     "Say each thing once: do not repeat these details in steps.")
    return {"profile": dict(profile), "rules": rules}


def check_consolidation(test: dict[str, Any], claim_keys: list[str], profile: dict[str, Any] | None, label: str,
                        errors: list[str]) -> dict[str, Any] | None:
    """The declared consolidation of a multi-claim test under a consolidating profile, or None.
    Structure only: the kind must be allowed by the granularity, the rationale and the failure note
    must be stated, continue_after_failure must be an explicit boolean, and `checks` must describe
    every claim of the case exactly once with its own failure domain and expected observation (a
    consolidated case judges several checks; one summary field cannot describe them)."""
    linked_claims = len(claim_keys)
    raw = test.get("consolidation")
    if raw is None:
        return None
    if not consolidates(profile):
        errors.append(f"{label} declares a consolidation, but the run's granularity "
                      f"{(profile or DEFAULT).get('granularity', 'LEGACY')} does not consolidate")
        return None
    if not isinstance(raw, dict):
        errors.append(f"{label} consolidation must be an object")
        return None
    allowed = CONSOLIDATION_KINDS[profile["granularity"]]
    kind = str(raw.get("kind", "")).upper()
    if kind not in allowed:
        errors.append(f"{label} consolidation.kind must be one of {list(allowed)} under {profile['granularity']}")
    for field in ("rationale", "failure_note"):
        if len(str(raw.get(field) or "").split()) < 5:
            errors.append(f"{label} consolidation.{field} must say why (at least five words)")
    if not isinstance(raw.get("continue_after_failure"), bool):
        errors.append(f"{label} consolidation.continue_after_failure must be true or false")
    if linked_claims < 2:
        errors.append(f"{label} declares a consolidation but exercises {linked_claims} claim")
    checks = raw.get("checks")
    described = [str(c.get("claim", "")) for c in checks if isinstance(c, dict)] if isinstance(checks, list) else []
    if sorted(described) != sorted(claim_keys) or len(described) != len(set(described)):
        errors.append(f"{label} consolidation.checks must describe each claim of the case exactly once "
                      f"({claim_keys}) with its failure_domain and expected observation")
        checks = []
    for check in checks:
        for field in ("failure_domain", "expected"):
            if not str(check.get(field) or "").strip():
                errors.append(f"{label} consolidation check {check.get('claim')} requires {field}")
    return {"kind": kind, "rationale": str(raw.get("rationale") or "").strip(),
            "continue_after_failure": raw.get("continue_after_failure"),
            "failure_note": str(raw.get("failure_note") or "").strip(),
            "checks": [{"claim": str(c["claim"]), "failure_domain": str(c.get("failure_domain") or "").strip(),
                        "expected": str(c.get("expected") or "").strip()} for c in checks]}


def check_views(test: dict[str, Any]) -> list[dict[str, Any]]:
    """A test as its checks: one view per check of a consolidated case (its own failure domain and
    expected observation), or the test itself. Coverage is judged against what a check observes."""
    checks = (test.get("consolidation") or {}).get("checks") or []
    return [{**test, "failure_domain": c["failure_domain"], "expected": c["expected"]} for c in checks] or [test]
