#!/usr/bin/env python3
"""The FTD ADR analysis contract: what the model submits after reading the ADR material, and the
deterministic checks that protect it. Ids are runtime-owned: decisions keep an official id the
document states (never a pretended one), new Test Cases, Questions, Findings, requirements,
coverage points and scenarios continue the project-wide numbering of the effective suite.

Reuses the canonical primitives (`design.validate_test_intent`, `design.compound_signals`,
`check_locale`, the expansion dimensions, Question impacts and Finding types) — it never
weakens them and never forks the canonical stages.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from design import (FINDING_TYPES, PRIORITIES, QUESTION_IMPACTS, check_locale, compound_signals,
                    mechanical_templates, unknown_keys, validate_test_intent)
from common import text
from expansion import DIMENSIONS
from procedures import ABSTRACT_OBSERVATION, semantically_empty

CLASSIFICATIONS = ("APPROVED_DECISION", "DRAFT_DECISION", "SUPPORTING_CONTEXT", "REFERENCE_STANDARD",
                   "SUPERSEDED_DOCUMENT", "UNKNOWN_STATUS")
# A file's overall status; the authority of each statement inside it is tracked separately.
DOCUMENT_STATUSES = (*CLASSIFICATIONS, "MIXED_CONTENT", "NO_MATERIAL_CONTENT")
# What a material statement of the change corpus is. Not a closed ontology of prose: only what
# matters for the project's behavior is cataloged, and a statement may touch several concerns.
STATEMENT_KINDS = (
    "DECISION", "OBSERVATION", "REQUIREMENT_CHANGE", "BUSINESS_RULE", "CONSTRAINT", "ASSUMPTION", "OPEN_QUESTION",
    "RISK", "MIGRATION_CONCERN", "IMPLEMENTATION_FACT", "OPERATIONAL_FACT", "INTEGRATION_CHANGE",
    "ACTOR_OR_PERMISSION_CHANGE", "STATE_OR_WORKFLOW_CHANGE", "DATA_CHANGE", "PHYSICAL_OR_DEVICE_CHANGE",
    "NON_FUNCTIONAL_CHANGE", "PROPOSAL", "DRAFT_IDEA", "REJECTED_IDEA", "FUTURE_IDEA", "REFERENCE_INFORMATION",
    "TEST_MAINTENANCE",
)
STATEMENT_STATUSES = ("APPROVED", "DRAFT", "PROPOSED", "REJECTED", "FUTURE", "OBSERVED", "UNCERTAIN", "REFERENCE")
STATEMENT_DISPOSITIONS = ("DECISION", "QUESTION", "FINDING", "CONTEXT", "NO_TEST_IMPACT")
CONFIDENCE = ("HIGH", "MEDIUM", "LOW")
CLAIM_DISPOSITIONS = ("COVERED_BY_EXISTING", "COVERED_BY_UPDATE", "NEW_TEST", "QUESTION", "NOT_TESTABLE")
DECISION_STATUSES = ("APPROVED", "DRAFT", "SUPPORTING", "REFERENCE", "SUPERSEDED", "UNKNOWN")
RELATIONSHIPS = ("CONFIRMS", "CLARIFIES", "ADDS_BEHAVIOR", "CHANGES", "SUPERSEDES", "REMOVES_BEHAVIOR",
                 "CONFLICTS_WITH", "NO_TEST_IMPACT", "UNCLEAR", "ALREADY_INCORPORATED", "REVOKES_DECISION",
                 "MAINTAINS_TEST_SUITE")
BEHAVIOR_CHANGING = {"ADDS_BEHAVIOR", "CHANGES", "SUPERSEDES", "REMOVES_BEHAVIOR"}
NEEDS_PREVIOUS = {"CHANGES", "SUPERSEDES", "REMOVES_BEHAVIOR", "CONFLICTS_WITH"}
# MAINTAINS_TEST_SUITE: an approved maintenance of the suite itself (a defective Test Case, a wrong
# trace, a duplicate, a readiness or fixture update). It never changes product behavior and can
# never back UPDATE / CREATE / SUPERSEDE; only CORRECT / RETRACE / CONSOLIDATE.
MAINTENANCE = "MAINTAINS_TEST_SUITE"
ACTIONS = ("AFFECTED_NO_CHANGE", "UPDATE", "CREATE", "SUPERSEDE", "REVIEW_ONLY", "CONFLICT",
           "CORRECT", "RETRACE", "CONSOLIDATE")
WRITES_DEFINITION = {"UPDATE", "CREATE"}
DEFINES = {"UPDATE", "CREATE", "CORRECT"}        # a procedure is (re)validated by the gate
MAINTENANCE_ACTIONS = {"CORRECT", "RETRACE", "CONSOLIDATE"}
UNCHANGED_DEFINITION = {"AFFECTED_NO_CHANGE", "REVIEW_ONLY", "CONFLICT", "SUPERSEDE", "CONSOLIDATE"}
CORRECTION_INTENTS = ("TEST_DEFINITION_CORRECTION", "READINESS_UPDATE", "FIXTURE_OR_ENVIRONMENT_UPDATE",
                      "IMPLEMENTATION_EVIDENCE")
DEFECT_KINDS = ("FALSE_PASS_RISK", "REJECTED_BEFORE_TARGET", "WRONG_ACTOR_OR_AUTHORIZATION", "UNREACHABLE_BRANCH",
                "STALE_STATE", "GENERIC_ERROR_ACCEPTED", "WRONG_OR_UNAPPROVED_ORACLE", "OVERLY_BROAD_ORACLE",
                "ACTION_ORACLE_MISMATCH", "COMPOUND_STEP", "TRANSIENT_OBSERVATION", "FIXTURE_NOT_WORKFLOW",
                "INCOMPLETE_E2E", "NOT_CONCURRENT", "MISSING_POSITIVE_CONTROL", "SETUP_OR_CLEANUP", "OTHER")
CLAIM_EXERCISE = ("STILL_EXERCISED", "NO_LONGER_EXERCISED")
IMPACTS = ("DIRECT", "INDIRECT")
BASES = ("ACCEPTANCE", "DERIVED", "CHARACTERIZATION", "EXPLORATORY", "E2E")
DIMENSION_DISPOSITIONS = ("MATERIALIZED", "ALREADY_COVERED", "QUESTION_REQUIRED", "NOT_APPLICABLE")
QUESTION_DISPOSITIONS = ("RESOLVED_BY_ADR", "PARTIALLY_ANSWERED_BY_ADR", "STILL_OPEN")
FINDING_DISPOSITIONS = ("RESOLVED_BY_ADR", "STILL_APPLIES", "SUPERSEDED_BY_ADR")
ANALYSIS_KEYS = {"sources", "statements", "decisions", "test_cases", "dimension_reviews", "questions", "findings",
                 "question_dispositions", "finding_dispositions"}
DESIGN_FIELDS = {"title", "objective", "family", "actor", "state", "trigger", "expected", "failure_domain",
                 "priority", "priority_reason", "primary_type", "basis", "dimension"}
MINTED_DECISION = "ADR-DEC-"


_text = text  # one shared helper (common.text)


def _list(value: Any) -> list[str]:
    return [_text(v) for v in value or [] if _text(v)]


def _quoted(excerpt: str, text: str) -> bool:
    """A verbatim excerpt (whitespace and case normalized): the evidence, not a paraphrase."""
    squash = lambda value: " ".join(value.split()).casefold()  # noqa: E731
    return bool(excerpt) and squash(excerpt) in squash(text)


def _number(value: str, prefix: str) -> int:
    match = re.fullmatch(rf"{re.escape(prefix)}(\d+)", value)
    return int(match.group(1)) if match else 0


def next_ids(prefix: str, existing: list[str], count: int, width: int = 3) -> list[str]:
    start = max((_number(value, prefix) for value in existing), default=0)
    return [f"{prefix}{start + n:0{width}d}" for n in range(1, count + 1)]


def derive_status(statuses: list[str]) -> str:
    """A decision is APPROVED only when a statement it is built from is approved by its source."""
    if "APPROVED" in statuses:
        return "APPROVED"
    for status, derived in (("DRAFT", "DRAFT"), ("PROPOSED", "DRAFT"), ("REFERENCE", "REFERENCE"),
                            ("OBSERVED", "SUPPORTING")):
        if status in statuses:
            return derived
    return "UNKNOWN"


def validate_analysis(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """`context`: base (effective state), entries (inventory), texts ({path: text} for readable
    files), parent_sources (paths of the parent's evidence). Every problem is reported at once."""
    errors = unknown_keys(payload, ANALYSIS_KEYS, "ADR analysis")
    base, texts = context["base"], context["texts"]
    locale = base["output_locale"]
    active = {cid for cid, s in base["case_states"].items() if s["state"] == "ACTIVE"}
    known_cases = set(base["case_states"])
    requirement_ids = {r["id"] for r in base["requirements"]} | {r["id"] for r in base["adr_requirements"]}
    ledger = {d["id"]: d for d in base["decisions"]}
    question_ids = {q["id"] for q in base["questions"]}
    finding_ids = {f["id"] for f in base["findings"]}
    adr_paths = set(base["sources"]) | set(texts)
    cases_by_id = {c["id"]: c for c in base["cases"]}
    prior_definitions = context.get("previous") or {}

    # 1. every file read in this round is semantically reviewed; its document status is not the
    #    authority of each statement inside it (a file may mix decisions, notes, ideas, questions)
    document_status: dict[str, str] = {}
    for item in payload.get("sources", []) or []:
        path = _text(item.get("path"))
        label = f"ADR source {path or '<missing>'}"
        if path not in texts:
            errors.append(f"{label} is not a file read in this round (NEW_READ / CHANGED_READ)")
            continue
        if path in document_status:
            errors.append(f"{label} is reviewed twice")
        value = _text(item.get("document_status"))
        if value not in DOCUMENT_STATUSES:
            errors.append(f"{label} document_status must be one of {DOCUMENT_STATUSES}")
        if not _text(item.get("summary")):
            errors.append(f"{label} requires summary (what the file says, in the run's language)")
        check_locale(f"{label}.summary", item.get("summary"), locale, errors)
        document_status[path] = value
    for path in sorted(set(texts) - set(document_status)):
        errors.append(f"ADR source {path} was read but not reviewed")

    # 2. the ADR evidence catalog: material statements, each with its own status and disposition
    statements: dict[str, dict[str, Any]] = {}
    for number, item in enumerate(payload.get("statements", []) or [], 1):
        key = _text(item.get("key")) or f"S{number}"
        label = f"statement {key}"
        if key in statements:
            errors.append(f"{label} key is supplied twice")
        source = _text(item.get("source"))
        if source not in texts:
            errors.append(f"{label} source {source!r} is not a file read in this round")
        excerpt = _text(item.get("excerpt"))
        if not _quoted(excerpt, texts.get(source, "")):
            errors.append(f"{label} excerpt must be a verbatim quote of {source}")
        if not _text(item.get("reference")):
            errors.append(f"{label} requires reference (where in the file it is)")
        kind, statement_status = _text(item.get("kind")), _text(item.get("status"))
        if kind not in STATEMENT_KINDS:
            errors.append(f"{label} kind must be one of {STATEMENT_KINDS}")
        if statement_status not in STATEMENT_STATUSES:
            errors.append(f"{label} status must be one of {STATEMENT_STATUSES}")
        authority = _text(item.get("authority_evidence"))
        if statement_status == "APPROVED" and not _quoted(authority, texts.get(source, "")):
            errors.append(f"{label} is APPROVED: quote in authority_evidence the words of {source} that show the "
                          "approval — approval is never assumed or inferred from the folder")
        if _text(item.get("confidence")) not in CONFIDENCE:
            errors.append(f"{label} confidence must be one of {CONFIDENCE}")
        if not _text(item.get("meaning")):
            errors.append(f"{label} requires meaning (what it means for the project's behavior)")
        check_locale(f"{label}.meaning", item.get("meaning"), locale, errors)
        disposition = _text(item.get("disposition"))
        if disposition not in STATEMENT_DISPOSITIONS:
            errors.append(f"{label} disposition must be one of {STATEMENT_DISPOSITIONS}")
        if disposition in {"CONTEXT", "NO_TEST_IMPACT"} and len(_text(item.get("reason")).split()) < 3:
            errors.append(f"{label} {disposition} requires a reason (why it does not change any Test Case)")
        statements[key] = {
            "key": key, "source": source, "digest": context.get("digests", {}).get(source),
            "reference": _text(item.get("reference")), "excerpt": excerpt, "kind": kind, "status": statement_status,
            "authority_evidence": authority or None, "meaning": _text(item.get("meaning")),
            "concepts": _list(item.get("concepts")), "candidate_concepts": _list(item.get("candidate_concepts")),
            "confidence": _text(item.get("confidence")), "disposition": disposition,
            "reason": _text(item.get("reason")) or None}
    for path in sorted(set(texts) - {s["source"] for s in statements.values()}):
        if document_status.get(path) not in {"NO_MATERIAL_CONTENT"}:
            errors.append(f"ADR source {path} contributes no statement; catalog its material content or mark it "
                          "NO_MATERIAL_CONTENT with a summary")

    # 3. decisions: effective changes synthesized from statements (possibly across files); their
    #    authority is derived from the statements, never asserted
    decisions: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}
    for number, item in enumerate(payload.get("decisions", []) or [], 1):
        key = _text(item.get("key")) or f"D{number}"
        label = f"decision {key}"
        if key in by_key or key in statements:
            errors.append(f"{label} key is not unique")
        supporting = _list(item.get("statements"))
        if not supporting:
            errors.append(f"{label} must name the statement(s) it is built from")
        unknown = [s for s in supporting if s not in statements]
        if unknown:
            errors.append(f"{label} names unknown statements {unknown}")
        backing = [statements[s] for s in supporting if s in statements]
        decision_status = derive_status([s["status"] for s in backing])
        official = _text(item.get("official_id")) or None
        if official and not any(official in texts.get(s["source"], "") for s in backing):
            errors.append(f"{label} official_id {official!r} appears in none of its sources; never pretend an id")
        relationship = _text(item.get("relationship"))
        if relationship not in RELATIONSHIPS:
            errors.append(f"{label} relationship must be one of {RELATIONSHIPS}")
        for field in ("statement", "affected_behavior"):
            if not _text(item.get(field)):
                errors.append(f"{label} requires {field}")
        check_locale(f"{label}.statement", item.get("statement"), locale, errors)
        if relationship in {"NO_TEST_IMPACT", "CONFIRMS", "CLARIFIES", "ALREADY_INCORPORATED", MAINTENANCE} and \
                len(_text(item.get("reason")).split()) < 3:
            errors.append(f"{label} {relationship} requires a reason")
        conflicting = _list(item.get("conflicting_statements"))
        for ref in conflicting:
            if ref not in statements:
                errors.append(f"{label} conflicting_statements names unknown statement {ref}")
        previous = item.get("previous_authority") if isinstance(item.get("previous_authority"), dict) else {}
        prev_reqs, prev_decisions = _list(previous.get("requirements")), _list(previous.get("decisions"))
        for ref in prev_reqs:
            if ref not in requirement_ids:
                errors.append(f"{label} previous_authority names unknown requirement {ref}")
        for ref in prev_decisions:
            if ref not in ledger:
                errors.append(f"{label} previous_authority names unknown earlier decision {ref}")
        if relationship in NEEDS_PREVIOUS and (not (prev_reqs or prev_decisions) or not _text(previous.get("statement"))):
            errors.append(f"{label} {relationship} requires previous_authority with the requirement(s) or earlier "
                          "decision(s) and the statement of the previous rule, which stays historically visible")
        if relationship in {"ALREADY_INCORPORATED", "REVOKES_DECISION"} and not prev_decisions:
            errors.append(f"{label} {relationship} requires previous_authority.decisions naming the earlier decision")
        if relationship == "REVOKES_DECISION" and decision_status != "APPROVED":
            errors.append(f"{label} only an APPROVED decision can revoke an earlier one")
        related_reqs = _list(item.get("related_requirements"))
        for ref in related_reqs:
            if ref not in requirement_ids:
                errors.append(f"{label} related_requirements names unknown requirement {ref}")
        related_tcs = _list(item.get("related_test_cases"))
        for ref in related_tcs:
            if ref not in known_cases:
                errors.append(f"{label} related_test_cases names unknown Test Case {ref}")
        for field, known in (("related_questions", question_ids), ("related_findings", finding_ids)):
            for ref in _list(item.get(field)):
                if ref not in known:
                    errors.append(f"{label} {field} names unknown {ref}")
        claims = []
        for index, claim in enumerate(item.get("claims", []) or [], 1):
            text, disposition = _text(claim.get("claim")), _text(claim.get("disposition"))
            if not text:
                errors.append(f"{label} claim {index} requires claim (the testable behavior)")
            if disposition not in CLAIM_DISPOSITIONS:
                errors.append(f"{label} claim {index} disposition must be one of {CLAIM_DISPOSITIONS}")
            claims.append({"claim": text, "disposition": disposition, "cases": _list(claim.get("cases")),
                           "question": _text(claim.get("question")) or None, "reason": _text(claim.get("reason")) or None})
        first = backing[0] if backing else {"source": "", "reference": "", "excerpt": ""}
        record = {
            "key": key, "official_id": official, "statements": supporting,
            "source": first["source"], "reference": first["reference"], "excerpt": first["excerpt"],
            "provenance": [{k: s[k] for k in ("key", "source", "digest", "reference", "excerpt", "status", "kind")}
                           for s in backing],
            "status": decision_status, "statement": _text(item.get("statement")),
            "affected_behavior": _text(item.get("affected_behavior")), "relationship": relationship,
            "reason": _text(item.get("reason")) or None, "conflicting_statements": conflicting,
            "authority_resolution": _text(item.get("authority_resolution")) or None,
            "previous_authority": {"requirements": prev_reqs, "decisions": prev_decisions,
                                   "statement": _text(previous.get("statement")) or None},
            "related_requirements": related_reqs, "related_test_cases": related_tcs,
            "related_questions": _list(item.get("related_questions")),
            "related_findings": _list(item.get("related_findings")), "claims": claims,
        }
        by_key[key] = record
        decisions.append(record)
    officials = [d["official_id"] for d in decisions if d["official_id"]]
    for official in {o for o in officials if officials.count(o) > 1}:
        errors.append(f"official decision id {official} is recorded twice in this round")
    for decision in decisions:
        earlier = ledger.get(decision["official_id"] or "")
        if earlier and earlier["source"] != decision["source"]:
            errors.append(f"decision {decision['key']} official id {decision['official_id']} already belongs to "
                          f"{earlier['source']}")
    for statement in statements.values():
        if statement["disposition"] == "DECISION" and not any(statement["key"] in d["statements"] for d in decisions):
            errors.append(f"statement {statement['key']} is dispositioned DECISION but no decision is built from it")
    classification = document_status

    # 4. Test Case actions
    entries: list[dict[str, Any]] = []
    refs: dict[str, dict[str, Any]] = {}
    for number, item in enumerate(payload.get("test_cases", []) or [], 1):
        action = _text(item.get("action"))
        existing, key = _text(item.get("test")), _text(item.get("key"))
        ref = existing or key or f"<entry {number}>"
        label = f"test case {ref}"
        if action not in ACTIONS:
            errors.append(f"{label} action must be one of {ACTIONS}")
        if action == "CREATE":
            if existing or not key:
                errors.append(f"{label} CREATE names a new `key`, never an existing Test Case")
            if key in known_cases or key in by_key:
                errors.append(f"{label} key collides with an existing id")
        else:
            if not existing or existing not in known_cases:
                errors.append(f"{label} names unknown Test Case {existing!r}")
            elif existing not in active:
                errors.append(f"{label} is already superseded; act on its successor instead")
        if ref in refs:
            errors.append(f"{label} is listed twice")
        if _text(item.get("impact")) not in IMPACTS:
            errors.append(f"{label} impact must be DIRECT or INDIRECT")
        cited = _list(item.get("decisions"))
        if not cited:
            errors.append(f"{label} must cite the decision(s) of this round behind it")
        for decision_key in cited:
            if decision_key not in by_key:
                errors.append(f"{label} cites unknown decision {decision_key}")
        approved = [k for k in cited if by_key.get(k, {}).get("status") == "APPROVED"
                    and by_key[k]["relationship"] not in {"ALREADY_INCORPORATED", "NO_TEST_IMPACT", MAINTENANCE}]
        maintenance = [k for k in cited if by_key.get(k, {}).get("status") == "APPROVED"
                       and by_key[k]["relationship"] == MAINTENANCE]
        if action in WRITES_DEFINITION | {"SUPERSEDE"} and not approved:
            errors.append(f"{label} {action} needs an APPROVED decision that changes behavior; drafts, supporting "
                          "material and unclear authority become REVIEW_ONLY with a Question (an approved suite "
                          "maintenance is CORRECT / RETRACE / CONSOLIDATE, never a behavior change)")
        if action in MAINTENANCE_ACTIONS and not maintenance:
            errors.append(f"{label} {action} needs an APPROVED {MAINTENANCE} decision (the approval of this suite "
                          "maintenance, quoted from its source); an unapproved request stays REVIEW_ONLY")
        reason = _text(item.get("reason"))
        if not reason:
            errors.append(f"{label} requires reason")
        check_locale(f"{label}.reason", reason, locale, errors)
        previous_case = cases_by_id.get(existing)
        prior = prior_definitions.get(existing or "", {})
        design = item.get("design") if isinstance(item.get("design"), dict) else None
        patch = item.get("design_patch") if isinstance(item.get("design_patch"), dict) else None
        if design is not None and patch is not None:
            errors.append(f"{label} gives both design and design_patch; give the complete design or a patch")
        if patch is not None:
            if action not in {"UPDATE", "CORRECT"}:
                errors.append(f"{label} {action} cannot carry a design_patch")
            elif not prior.get("design"):
                errors.append(f"{label} design_patch needs the case's last validated design, which is not available; "
                              "give the complete design")
            else:
                extra = sorted(set(patch) - DESIGN_FIELDS)
                if extra:
                    errors.append(f"{label} design_patch contains runtime-owned or unknown fields {extra}")
                design = {**{k: v for k, v in prior["design"].items() if v not in (None, "")}, **patch}
        if action == "CORRECT" and design is None and prior.get("design"):
            design = copy.deepcopy(prior["design"])
        if action in DEFINES:
            if design is None:
                errors.append(f"{label} {action} requires the complete resulting design (or a design_patch)")
            else:
                # fields a patch leaves untouched already passed their own stage's gates: they are
                # carried, not re-judged; only what changes is validated again
                base_design = prior.get("design") if (patch is not None or item.get("design") is None) else None
                same = {f for f in DESIGN_FIELDS if base_design and _text(design.get(f)) == _text(base_design.get(f))}
                if not base_design or same != DESIGN_FIELDS:
                    _validate_design(design, label, locale, errors, unchanged=same)
        elif design is not None:
            errors.append(f"{label} {action} must not carry a design; only UPDATE / CREATE / CORRECT change a definition")
        # E2E parity with the canonical stages: an E2E journey keeps its classification and composition
        previous_basis = (previous_case or {}).get("test_basis")
        new_basis = _text((design or {}).get("basis")) or "ACCEPTANCE"
        composes = _list(item.get("composes"))
        if design is not None and action in {"UPDATE", "CORRECT"} and previous_basis:
            if (previous_basis == "E2E") != (new_basis == "E2E"):
                errors.append(f"{label} would change the case's basis from {previous_basis} to {new_basis}; an E2E "
                              "journey stays E2E (a different kind of case is SUPERSEDE + CREATE)")
        if action == "CREATE" and new_basis == "E2E" and len(composes) < 2:
            errors.append(f"{label} an E2E journey composes at least two atomic Test Cases (`composes`)")
        if composes and not (action == "CREATE" and new_basis == "E2E"):
            errors.append(f"{label} `composes` is only for a new E2E journey; an existing journey keeps its composition")
        intent = _text(item.get("intent")) or None
        defects = _list(item.get("defects"))
        authority_refs = _list(item.get("authority_refs"))
        if action == "CORRECT":
            if intent not in CORRECTION_INTENTS:
                errors.append(f"{label} CORRECT intent must be one of {CORRECTION_INTENTS}")
            if intent == "TEST_DEFINITION_CORRECTION" and not defects:
                errors.append(f"{label} TEST_DEFINITION_CORRECTION names the defect kind(s) it corrects")
            for kind in defects:
                if kind not in DEFECT_KINDS:
                    errors.append(f"{label} defect {kind!r} must be one of {DEFECT_KINDS}")
            changed = {f for f in ("expected", "actor", "state", "trigger") if prior.get("design") and design
                       and _text(design.get(f)) != _text(prior["design"].get(f))}
            if changed and intent != "TEST_DEFINITION_CORRECTION":
                errors.append(f"{label} {intent} cannot change {sorted(changed)}; that is a TEST_DEFINITION_CORRECTION")
            if "expected" in changed:
                own = set((previous_case or {}).get("requirement_refs", []))
                if not authority_refs or not set(authority_refs) <= own:
                    errors.append(f"{label} corrects the oracle: authority_refs must name the case's own requirement(s) "
                                  "whose existing authority defines the corrected expected result — approval to "
                                  "correct a Test Case is never authority to change product behavior")
        elif intent or defects or authority_refs:
            errors.append(f"{label} intent / defects / authority_refs belong to CORRECT only")
        # explicit, case-level traceability (never every related requirement on every case)
        explicit = item.get("requirements")
        requirements = _list(explicit) if explicit is not None else None
        removals = []
        for removal in item.get("remove_requirements", []) or []:
            removal = removal if isinstance(removal, dict) else {"requirement": removal}
            removals.append({"requirement": _text(removal.get("requirement")), "reason": _text(removal.get("reason"))})
        for ref_id in requirements or []:
            if ref_id not in requirement_ids:
                errors.append(f"{label} requirements names unknown requirement {ref_id}")
        if requirements is not None and action not in {"UPDATE", "CREATE", "CORRECT", "RETRACE"}:
            errors.append(f"{label} {action} cannot change requirement traceability")
        if removals and action not in {"UPDATE", "CORRECT", "RETRACE"}:
            errors.append(f"{label} {action} cannot remove requirement traceability")
        for removal in removals:
            if removal["requirement"] not in (previous_case or {}).get("requirement_refs", []):
                errors.append(f"{label} removes {removal['requirement']!r}, which the case does not reference")
            if len(removal["reason"].split()) < 3:
                errors.append(f"{label} removing {removal['requirement']} requires a reason (why the trace is wrong)")
            if removal["requirement"] in (requirements or []):
                errors.append(f"{label} both adds and removes {removal['requirement']}")
        # PM-16: an explicit, reasoned attach / detach of a Question or Finding, whatever its disposition
        associations, blocking_ids = [], {q["id"] for q in base["questions"] if q.get("blocking")}
        resolved_ids = {q for q, items in base["question_dispositions"].items()
                        if items and items[-1]["disposition"] == "RESOLVED_BY_ADR"}
        resolved_ids |= {_text(d.get("question")) for d in payload.get("question_dispositions", []) or []
                         if isinstance(d, dict) and _text(d.get("disposition")) == "RESOLVED_BY_ADR"}
        for raw in item.get("associations", []) or []:
            raw = raw if isinstance(raw, dict) else {}
            op, target, why = _text(raw.get("op")).upper(), _text(raw.get("ref")), _text(raw.get("reason"))
            kind = "question" if target in question_ids else "finding" if target in finding_ids else None
            associations.append({"op": op, "ref": target, "kind": kind, "reason": why})
            held = set((previous_case or {}).get(f"{kind}_refs", [])) if kind else set()
            if op not in {"ATTACH", "DETACH"}:
                errors.append(f"{label} association op must be ATTACH or DETACH (got {op!r})")
            if kind is None:
                errors.append(f"{label} associates {target!r}, which is neither a Question nor a Finding of the suite")
            elif op == "DETACH" and target not in held:
                errors.append(f"{label} detaches {target}, which the case is not linked to")
            elif op == "ATTACH" and target in held:
                errors.append(f"{label} attaches {target}, which the case is already linked to")
            elif op == "ATTACH" and target in resolved_ids:
                errors.append(f"{label} attaches {target}, which is resolved; a resolved Question gates nothing")
            if len(why.split()) < 3:
                errors.append(f"{label} {op.lower() or 'association'} of {target or '<missing>'} needs a reason "
                              "(why the link is right or wrong)")
            if target in blocking_ids and action == "RETRACE":
                errors.append(f"{label} {target} is blocking, so linking or unlinking it changes the case's readiness; "
                              "use UPDATE or CORRECT so the procedure is validated again")
        if len({a["ref"] for a in associations}) < len(associations):
            errors.append(f"{label} names the same Question or Finding twice in associations")
        if associations and action not in {"UPDATE", "CORRECT", "RETRACE"}:
            errors.append(f"{label} {action} cannot change Question or Finding associations")
        if action == "RETRACE" and not (requirements or removals or associations):
            errors.append(f"{label} RETRACE adds (`requirements`) or removes (`remove_requirements`) a trace, "
                          "or attaches / detaches a Question or Finding (`associations`)")
        if action == "CORRECT" and requirements:
            errors.append(f"{label} CORRECT keeps the case's requirements; a missing trace is a RETRACE")
        claim_exercises = []
        for decl in item.get("claim_exercises", []) or []:
            decl = decl if isinstance(decl, dict) else {}
            record = {"claim": _text(decl.get("claim")), "disposition": _text(decl.get("disposition")),
                      "step": decl.get("step"), "reason": _text(decl.get("reason")) or None}
            known_claims = {m.get("claim_id") for m in (previous_case or {}).get("claim_exercise_map", []) or []}
            restorable = withdrawn_claims(base, ref) if previous_case else {}
            if record["claim"] in restorable and record["disposition"] != "STILL_EXERCISED":
                errors.append(f"{label} claim_exercises {record['claim']} was already withdrawn; only "
                              "STILL_EXERCISED (with the observing step) restores it")
            known_claims |= set(restorable)
            if action not in {"UPDATE", "CORRECT"}:
                errors.append(f"{label} {action} cannot revalidate claim exercises")
            if record["claim"] not in known_claims:
                errors.append(f"{label} claim_exercises names {record['claim']!r}, which the case does not exercise")
            if record["disposition"] not in CLAIM_EXERCISE:
                errors.append(f"{label} claim_exercises {record['claim']} disposition must be one of {CLAIM_EXERCISE}")
            if record["disposition"] == "STILL_EXERCISED" and not isinstance(record["step"], int):
                errors.append(f"{label} claim_exercises {record['claim']} STILL_EXERCISED names the step that observes it")
            if record["disposition"] == "NO_LONGER_EXERCISED" and len((record["reason"] or "").split()) < 3:
                errors.append(f"{label} claim_exercises {record['claim']} NO_LONGER_EXERCISED requires a reason")
            claim_exercises.append(record)
        stage_reviews = []
        stages = [m.get("atomic_test_ref") for m in (previous_case or {}).get("e2e_stage_map", []) or []]
        for decl in item.get("stage_reviews", []) or []:
            decl = decl if isinstance(decl, dict) else {}
            review = {"component": _text(decl.get("component")), "journey_step": decl.get("journey_step"),
                      "reason": _text(decl.get("reason"))}
            where = f"{label} stage_reviews {review['component'] or '?'}"
            if action not in {"REVIEW_ONLY", "AFFECTED_NO_CHANGE"}:
                errors.append(f"{label} {action} rewrites the journey; stage_reviews belong to REVIEW_ONLY / "
                              "AFFECTED_NO_CHANGE")
            if review["component"] not in stages:
                errors.append(f"{where} is not a stage of the journey (stages {stages})")
            steps = len((previous_case or {}).get("steps", []))
            if not (isinstance(review["journey_step"], int) and 1 <= review["journey_step"] <= steps):
                errors.append(f"{where} names journey_step {review['journey_step']!r}: the journey step (1-{steps}) "
                              "whose trigger and observation still hold for the changed component")
            if len(review["reason"].split()) < 3:
                errors.append(f"{where} requires the reason the stage still holds")
            stage_reviews.append(review)
        survivor = _text(item.get("survivor")) or None
        if action == "CONSOLIDATE":
            if not survivor or survivor not in active:
                errors.append(f"{label} CONSOLIDATE names an active `survivor` Test Case")
            elif survivor == existing:
                errors.append(f"{label} cannot be consolidated into itself")
            else:
                mine, theirs = previous_case or {}, cases_by_id.get(survivor, {})
                for field in ("test_basis", "primary_type"):
                    if mine.get(field) != theirs.get(field):
                        errors.append(f"{label} and {survivor} differ in {field} ({mine.get(field)} vs "
                                      f"{theirs.get(field)}); only equivalent cases are consolidated")
            if len(_text(item.get("equivalence")).split()) < 6:
                errors.append(f"{label} CONSOLIDATE explains in `equivalence` why actor, state, trigger and expected "
                              "result are the same behavior — similar wording is not equivalence")
            composers = [c["id"] for c in base["cases"] if c["id"] in active and existing in c.get("composes", [])]
            if composers:
                errors.append(f"{label} is composed by the E2E journey(s) {composers}; consolidating it would "
                              "leave a dangling stage")
        elif survivor:
            errors.append(f"{label} `survivor` belongs to CONSOLIDATE only")
        entry = {"ref": ref, "test": existing or None, "key": key or None, "action": action,
                 "impact": _text(item.get("impact")), "decisions": cited, "reason": reason,
                 "design": _design(design) if design is not None and action in DEFINES else None,
                 "design_patch": sorted(patch) if patch is not None else None,
                 "supersedes": _text(item.get("supersedes")) or None,
                 "superseded_by": _text(item.get("superseded_by")) or None,
                 "requirements": requirements, "remove_requirements": removals, "associations": associations,
                 "claim_exercises": claim_exercises, "composes": composes, "stage_reviews": stage_reviews,
                 "intent": intent, "defects": defects, "authority_refs": authority_refs,
                 "survivor": survivor, "equivalence": _text(item.get("equivalence")) or None,
                 "keeps_literals": [{"literal": _text(k.get("literal")), "reason": _text(k.get("reason"))}
                                    for k in item.get("keeps_literals") or [] if isinstance(k, dict)]}
        refs[ref] = entry
        entries.append(entry)
    creates = {e["key"]: e for e in entries if e["action"] == "CREATE"}
    for entry in entries:
        if entry["action"] == "SUPERSEDE":
            successor = creates.get(entry["superseded_by"] or "")
            if successor is None:
                errors.append(f"test case {entry['ref']} SUPERSEDE requires superseded_by naming a CREATE key")
            elif successor["supersedes"] != entry["test"]:
                errors.append(f"test case {successor['ref']} must declare supersedes {entry['test']}")
        if entry["action"] == "CREATE" and entry["supersedes"]:
            if refs.get(entry["supersedes"], {}).get("action") != "SUPERSEDE":
                errors.append(f"test case {entry['ref']} supersedes {entry['supersedes']}, which needs its own "
                              "SUPERSEDE entry")
    for entry in entries:
        for ref in entry["composes"]:
            if ref not in active and refs.get(ref, {}).get("action") != "CREATE":
                errors.append(f"test case {entry['ref']} composes {ref!r}, which is neither active nor created here")
        if entry["action"] == "CONSOLIDATE" and entry["survivor"]:
            fate = refs.get(entry["survivor"], {}).get("action")
            if fate in {"CONSOLIDATE", "SUPERSEDE"}:
                errors.append(f"test case {entry['ref']} is consolidated into {entry['survivor']}, which this round "
                              f"also retires ({fate}); no chains or cycles")
    retired = {e["test"] for e in entries if e["action"] in {"SUPERSEDE", "CONSOLIDATE"}}
    removed_from: dict[str, set[str]] = {}
    for entry in entries:
        for removal in entry["remove_requirements"]:
            removed_from.setdefault(removal["requirement"], set()).add(entry["test"])
    for requirement, cases_out in sorted(removed_from.items()):
        still = [c["id"] for c in base["cases"] if c["id"] in active and c["id"] not in retired
                 and c["id"] not in cases_out and requirement in c.get("requirement_refs", [])]
        still += [e["ref"] for e in entries if requirement in (e["requirements"] or [])]
        asked = any(requirement in _list(q.get("requirements")) for q in payload.get("questions", []) or [])
        removed_rule = any(requirement in by_key[k]["previous_authority"]["requirements"]
                           and by_key[k]["status"] == "APPROVED" and by_key[k]["relationship"] in
                           {"REMOVES_BEHAVIOR", "SUPERSEDES"} for e in entries for k in e["decisions"] if k in by_key)
        if not (still or asked or removed_rule):
            errors.append(f"removing {requirement} from {sorted(cases_out)} leaves it with no Test Case: cover it "
                          "elsewhere, raise a Question naming it, or cite the approved decision that removes the rule")
    designs = [e["design"] for e in entries if e["design"]]
    errors.extend(mechanical_templates(designs, ("title", "state", "trigger", "expected"), "ADR test designs"))

    # 5. targeted expansion: every behavior-changing approved decision reviews every dimension once
    reviews = []
    for item in payload.get("dimension_reviews", []) or []:
        decision_key, dimension = _text(item.get("decision")), _text(item.get("dimension"))
        disposition, cases = _text(item.get("disposition")), _list(item.get("cases"))
        label = f"dimension review {decision_key}/{dimension}"
        if decision_key not in by_key:
            errors.append(f"{label} names unknown decision")
        if dimension not in DIMENSIONS:
            errors.append(f"{label} dimension must be one of the expansion dimensions")
        if disposition not in DIMENSION_DISPOSITIONS:
            errors.append(f"{label} disposition must be one of {DIMENSION_DISPOSITIONS}")
        if disposition == "MATERIALIZED" and not (cases and all(
                refs.get(c, {}).get("action") in WRITES_DEFINITION and decision_key in refs[c]["decisions"] for c in cases)):
            errors.append(f"{label} MATERIALIZED must name the UPDATE / CREATE entries of this decision")
        if disposition == "ALREADY_COVERED" and not (cases and all(c in active for c in cases)):
            errors.append(f"{label} ALREADY_COVERED must name the existing Test Cases that cover it")
        if disposition == "QUESTION_REQUIRED" and not _text(item.get("question")):
            errors.append(f"{label} QUESTION_REQUIRED must name the Question key")
        if disposition == "NOT_APPLICABLE" and len(_text(item.get("reason")).split()) < 3:
            errors.append(f"{label} NOT_APPLICABLE requires a reason")
        reviews.append({"decision": decision_key, "dimension": dimension, "disposition": disposition, "cases": cases,
                        "question": _text(item.get("question")) or None, "reason": _text(item.get("reason")) or None})

    # 6. Questions and Findings: linked to this round's decisions and statements, and to affected Test Cases only
    affected_refs = set(refs)
    questions = []
    for number, item in enumerate(payload.get("questions", []) or [], 1):
        key = _text(item.get("key")) or f"AQ{number}"
        label = f"question {key}"
        for field in ("question", "reason"):
            if not _text(item.get(field)):
                errors.append(f"{label} requires {field}")
            check_locale(f"{label}.{field}", item.get(field), locale, errors)
        impact = _text(item.get("impact")) or "REQUIREMENT_AMBIGUITY"
        if impact not in QUESTION_IMPACTS:
            errors.append(f"{label} impact must be one of {sorted(QUESTION_IMPACTS)}")
        linked = _list(item.get("decisions"))
        if not linked or not set(linked) <= set(by_key):
            errors.append(f"{label} must name the decision(s) of this round it is about")
        for ref in _list(item.get("requirements")):
            if ref not in requirement_ids:
                errors.append(f"{label} names unknown requirement {ref}")
        for ref in _list(item.get("tests")):
            if ref not in affected_refs:
                errors.append(f"{label} links {ref}, which is not an affected Test Case of this round; list it in "
                              "test_cases (an unaffected Test Case is never changed)")
        for ref in _list(item.get("statements")):
            if ref not in statements:
                errors.append(f"{label} names unknown statement {ref}")
        questions.append({"key": key, "question": _text(item.get("question")), "reason": _text(item.get("reason")),
                          "impact": impact, "blocking": bool(item.get("blocking", False)), "decisions": linked,
                          "statements": _list(item.get("statements")),
                          "requirements": _list(item.get("requirements")), "tests": _list(item.get("tests"))})
    question_keys = {q["key"] for q in questions}
    findings = []
    for number, item in enumerate(payload.get("findings", []) or [], 1):
        key = _text(item.get("key")) or f"AF{number}"
        label = f"finding {key}"
        if _text(item.get("type")) not in FINDING_TYPES:
            errors.append(f"{label} type must be one of {sorted(FINDING_TYPES)}")
        if not _text(item.get("statement")):
            errors.append(f"{label} requires statement")
        check_locale(f"{label}.statement", item.get("statement"), locale, errors)
        linked = _list(item.get("decisions"))
        if not linked or not set(linked) <= set(by_key):
            errors.append(f"{label} must name the decision(s) of this round it is about")
        for ref in _list(item.get("statements")):
            if ref not in statements:
                errors.append(f"{label} names unknown statement {ref}")
        for ref in _list(item.get("tests")):
            if ref not in affected_refs:
                errors.append(f"{label} links {ref}, which is not an affected Test Case of this round")
        for ref in _list(item.get("questions")):
            if ref not in question_keys and ref not in question_ids:
                errors.append(f"{label} links unknown Question {ref}")
        source_refs = [r for r in item.get("source_refs", []) or [] if isinstance(r, dict)]
        if not source_refs:
            errors.append(f"{label} requires source_refs to the evidence that shows it")
        for ref in source_refs:
            if _text(ref.get("source")) not in adr_paths | set(context["parent_sources"]) or not _text(ref.get("reference")):
                errors.append(f"{label} source_ref {ref.get('source')!r} is not an ADR file or a parent source with a locator")
        findings.append({"key": key, "type": _text(item.get("type")), "statement": _text(item.get("statement")),
                         "decisions": linked, "statements": _list(item.get("statements")),
                         "requirements": _list(item.get("requirements")),
                         "tests": _list(item.get("tests")), "questions": _list(item.get("questions")),
                         "source_refs": [{"source": _text(r.get("source")), "reference": _text(r.get("reference"))}
                                         for r in source_refs]})
    for review in reviews:
        if review["disposition"] == "QUESTION_REQUIRED" and review["question"] not in question_keys:
            errors.append(f"dimension review {review['decision']}/{review['dimension']} names unknown Question "
                          f"{review['question']}")

    # 7. dispositions of existing Questions and Findings
    question_dispositions = _dispositions(payload.get("question_dispositions"), question_ids, QUESTION_DISPOSITIONS,
                                          "question", by_key, errors)
    finding_dispositions = _dispositions(payload.get("finding_dispositions"), finding_ids, FINDING_DISPOSITIONS,
                                         "finding", by_key, errors)

    # 8. no silent supersession, no unexplained statement, decision or change
    questioned = {d for q in questions for d in q["decisions"]}
    cited = {d for e in entries for d in e["decisions"]}
    for decision in decisions:
        label = f"decision {decision['key']}"
        if decision["relationship"] in {"UNCLEAR", "CONFLICTS_WITH"} and decision["key"] not in questioned:
            errors.append(f"{label} is {decision['relationship']}: raise the Question that resolves it")
        if decision["status"] != "APPROVED" and decision["relationship"] in BEHAVIOR_CHANGING and \
                decision["key"] not in questioned:
            errors.append(f"{label} would change behavior but is {decision['status']}, not APPROVED; it never "
                          "supersedes the existing authority silently — raise a Question")
        if decision["status"] == "APPROVED" and decision["relationship"] in BEHAVIOR_CHANGING:
            if decision["key"] not in cited and decision["key"] not in questioned:
                errors.append(f"{label} changes behavior: map the Test Cases it affects (or raise a Question)")
            covered = {r["dimension"] for r in reviews if r["decision"] == decision["key"]}
            listed = [r["dimension"] for r in reviews if r["decision"] == decision["key"]]
            missing = [d for d in DIMENSIONS if d not in covered]
            if missing:
                errors.append(f"{label} changes behavior: review every expansion dimension for the affected slice "
                              f"(missing {missing})")
            if len(listed) != len(set(listed)):
                errors.append(f"{label} reviews a dimension twice")
    for statement in statements.values():
        for disposition, items in (("QUESTION", questions), ("FINDING", findings)):
            if statement["disposition"] == disposition and not any(statement["key"] in i["statements"] for i in items):
                errors.append(f"statement {statement['key']} is dispositioned {disposition} but no "
                              f"{disposition.lower()} names it")
    for decision in decisions:
        label = f"decision {decision['key']}"
        if decision["conflicting_statements"]:
            settled = decision["status"] == "APPROVED" and decision["authority_resolution"] and all(
                statements.get(s, {}).get("status") != "APPROVED" for s in decision["conflicting_statements"])
            if not settled and decision["key"] not in questioned:
                errors.append(f"{label} has conflicting statements that authority does not settle; never vote or pick "
                              "one: raise a Question (or state authority_resolution when an approved statement "
                              "overrides non-approved ones)")
        behavior = decision["status"] == "APPROVED" and decision["relationship"] in BEHAVIOR_CHANGING
        if behavior and not decision["claims"]:
            errors.append(f"{label} changes behavior: list its testable claims and how each is covered (existing, "
                          "updated, new Test Case, Question or not testable)")
        for index, claim in enumerate(decision["claims"], 1):
            where, cases = f"{label} claim {index}", claim["cases"]
            if claim["disposition"] == "COVERED_BY_EXISTING" and not (cases and all(c in active for c in cases)):
                errors.append(f"{where} COVERED_BY_EXISTING must name the existing Test Cases covering it")
            if claim["disposition"] in {"COVERED_BY_UPDATE", "NEW_TEST"}:
                wanted = "UPDATE" if claim["disposition"] == "COVERED_BY_UPDATE" else "CREATE"
                if not cases or not all(refs.get(c, {}).get("action") == wanted and decision["key"] in refs[c]["decisions"]
                                        for c in cases):
                    errors.append(f"{where} {claim['disposition']} must name the {wanted} entries of this decision")
            if claim["disposition"] == "QUESTION" and claim["question"] not in question_keys:
                errors.append(f"{where} QUESTION must name a Question key of this analysis")
            if claim["disposition"] == "NOT_TESTABLE" and len((claim["reason"] or "").split()) < 3:
                errors.append(f"{where} NOT_TESTABLE requires a reason")
    for entry in entries:
        if entry["action"] in WRITES_DEFINITION and not any(
                entry["ref"] in claim["cases"] for d in entry["decisions"] if d in by_key for claim in by_key[d]["claims"]):
            errors.append(f"test case {entry['ref']} {entry['action']} is not traced to a claim of its decisions "
                          "(COVERED_BY_UPDATE / NEW_TEST)")
    errors += stale_literals(base, decisions, entries)
    return {"errors": errors, "classification": classification, "statements": list(statements.values()),
            "decisions": decisions, "test_cases": entries,
            "dimension_reviews": reviews, "questions": questions, "findings": findings,
            "question_dispositions": question_dispositions, "finding_dispositions": finding_dispositions}


CHANGING = {"CHANGES", "SUPERSEDES"}
REWRITING = {"UPDATE", "CREATE", "CORRECT", "SUPERSEDE", "CONSOLIDATE"}
WORDING_FIELDS = ("title", "objective", "expected_result")


def stale_literals(base: dict[str, Any], decisions: list[dict[str, Any]], entries: list[dict[str, Any]]) -> list[str]:
    """A kept case may still be right after a rule changes, yet repeat a value of the old rule in its
    title, objective or expected results ("cancel with less than 24 hours" after 24 h became 12 h).
    A literal (number, quoted message, code) of the previous rule that the new rule no longer states
    is checked in every active case on the changed requirements that the round does not rewrite.
    The agent rewrites the case, or keeps the value with keeps_literals and the reason it still holds."""
    from procedures import ORACLE_LITERAL
    active = {cid for cid, s in base["case_states"].items() if s["state"] == "ACTIVE"}
    rewritten = {e["test"] for e in entries if e["action"] in REWRITING}
    kept = {(e["test"], k["literal"]) for e in entries for k in e.get("keeps_literals", []) if len(k["reason"].split()) >= 3}
    errors = []
    for decision in decisions:
        old = decision["previous_authority"].get("statement") or ""
        if decision["status"] != "APPROVED" or decision["relationship"] not in CHANGING or not old:
            continue
        gone = {v.strip('"“”') for v in ORACLE_LITERAL.findall(old)} - \
               {v.strip('"“”') for v in ORACLE_LITERAL.findall(decision["statement"])}
        requirements = set(decision["previous_authority"]["requirements"])
        for case in base["cases"]:
            if case["id"] not in active or case["id"] in rewritten or not requirements & set(case.get("requirement_refs", [])):
                continue
            text = " ".join([str(case.get("title", "")), str(case.get("objective", "")),
                             *(str(step.get("expected_result", "")) for step in case.get("steps", []))])
            stale = sorted(v for v in gone if re.search(rf"(?<![\w.]){re.escape(v)}(?![\w])", text)
                           and (case["id"], v) not in kept)
            if stale:
                errors.append(f"{case['id']} still states {stale} from the rule {decision['key']} changes "
                              f"({old!r}); UPDATE its design, or list it with keeps_literals "
                              "[{literal, reason}] saying why the value still holds")
    return errors


def _validate_design(design: dict[str, Any], label: str, locale: str, errors: list[str],
                     unchanged: set[str] | None = None) -> None:
    extra = sorted(set(design) - DESIGN_FIELDS)
    if extra:
        errors.append(f"{label} design contains runtime-owned or unknown fields {extra}")
    validate_test_intent(design, f"{label} design", locale, errors)
    if _text(design.get("basis") or "ACCEPTANCE") not in BASES:
        errors.append(f"{label} design basis must be one of {BASES}")
    if _text(design.get("dimension")) and _text(design.get("dimension")) not in DIMENSIONS:
        errors.append(f"{label} design dimension must be one of the expansion dimensions")
    expected = "" if "expected" in (unchanged or set()) else _text(design.get("expected"))
    if expected and (ABSTRACT_OBSERVATION.search(expected) or semantically_empty(expected, set())):
        errors.append(f"{label} design expected result names nothing observable ({expected!r})")
    if expected and _text(design.get("basis") or "ACCEPTANCE") == "ACCEPTANCE" and compound_signals(expected):
        errors.append(f"{label} design expected result joins independently diagnosable outcomes; one failure "
                      "domain per Test Case")


def _design(design: dict[str, Any]) -> dict[str, Any]:
    result = {field: _text(design.get(field)) for field in sorted(DESIGN_FIELDS)}
    result["basis"] = result["basis"] or "ACCEPTANCE"
    result["priority"] = result["priority"] if result["priority"] in PRIORITIES else result["priority"]
    result["dimension"] = result["dimension"] or None
    return result


def withdrawn_claims(document: dict[str, Any], cid: str) -> dict[str, str]:
    """Claims an earlier round withdrew from this Test Case and nothing gave back: {claim: point}.
    A later round may restore one by naming the step that observes it again."""
    found = {}
    for point in document.get("coverage_points", []):
        if cid in point.get("target_refs", []):
            continue
        for item in point.get("withdrawn_targets", []):
            if item["test_case"] == cid and item.get("claim"):
                found[item["claim"]] = point["id"]
    return found


def _dispositions(raw: Any, known: set[str], allowed: tuple[str, ...], kind: str, decisions: dict[str, Any],
                  errors: list[str]) -> list[dict[str, Any]]:
    result, seen = [], set()
    for item in raw or []:
        ref, disposition, decision = _text(item.get(kind)), _text(item.get("disposition")), _text(item.get("decision"))
        label = f"{kind} disposition {ref}"
        if ref not in known:
            errors.append(f"{label} names an unknown existing {kind}")
        if ref in seen:
            errors.append(f"{label} is given twice")
        seen.add(ref)
        if disposition not in allowed:
            errors.append(f"{label} must be one of {allowed}")
        if decision not in decisions:
            errors.append(f"{label} must name the decision of this round behind it")
        elif disposition in {"RESOLVED_BY_ADR", "SUPERSEDED_BY_ADR"} and decisions[decision]["status"] != "APPROVED":
            errors.append(f"{label} {disposition} needs an APPROVED decision")
        if not _text(item.get("reason")):
            errors.append(f"{label} requires reason")
        result.append({kind: ref, "disposition": disposition, "decision": decision, "reason": _text(item.get("reason"))})
    return result

