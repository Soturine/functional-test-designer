# ADR maintenance hardening — dogfood findings

**Status:** investigation and corrective design, not a released fix. Scope: FTD 2.7.0 and the incremental ADR workflow. This report contains only generalized engineering findings and synthetic examples. No external project artifacts are required to reproduce the proposed regression tests.

Companion: [implementation plan and qualification matrix](adr-maintenance-hardening-plan.md).

## Executive summary

The incremental workflow is valuable: it preserves identities, separates an approved product change from a test-definition correction, rejects invalid submissions before recording them, and produces a reviewable offline publication delta. Those properties must survive hardening.

However, a successful finalize is not a proof of isolation, semantic coverage, executability or actual test execution. The following findings distinguish direct source inspection from workflow observations and proposed experiments. The examples are newly constructed synthetic reproductions, not captured customer data.

## Evidence classification

- **Source-confirmed mechanism:** a relevant implementation path was inspected on develop (VERSION 2.7.0). The proposed end-to-end regression still needs to be executed.
- **Observed workflow defect:** a failure pattern was observed during incremental maintenance; reproduce it with synthetic fixtures before changing the runtime.
- **Qualification gap:** a missing or insufficient guarantee; establish a failing test or a documented unsupported boundary before claiming a defect.
- **Proposal:** design option, not an existing feature or verified fix.

## DF-01 — P0: artifact-root isolation

**Observed workflow defect; source-confirmed mechanism.** [scripts/adr.py](../../scripts/adr.py) resolves the pointer location from the persisted run.json artifact_root (around lines 174–175). A copied run can still point outside its own destination. Starting or finalizing an ADR in the copy can write reports or current pointers in the original. Rewriting metadata after start is not a safe recovery because parent integrity is part of the round contract. The related current-run pointer may also persist a machine-specific run_dir (DF-02).

Synthetic reproduction:
1. Create and validate a small fictional lending-library suite in temporary root A.
2. Copy A byte-for-byte to B. Retain the persisted absolute paths.
3. Take a full file inventory and hash manifest of A; make A read-only where feasible.
4. Resolve B through explicit output dir, run ID and pointer paths, then try ADR start, rejected submission, successful submission and finalize using B.
5. Every operation must either write only within B or fail before any write. A must remain byte-identical, with no extra files, pointer changes or modified timestamps from writes.
6. Repeat across nested paths, symlinks/junctions, relative paths, Windows drive paths, moved directories and a stale pointer. Reject ambiguous containment and destinations outside the selected root.

Preferred direction: a supported clone/relocate workflow with an explicit authorized destination, normalized containment checks and verified lineage. Use relative or root-bound references where compatible; refuse mismatches fail-closed. Do not silently repair an original or rewrite a finalized history. Document safe migration of legacy metadata and preserve compatibility for existing runs. Every filesystem write path, not just the ADR pointer, must obey the boundary.

## DF-02 — P1: portable current-run and current-ADR resolution

**Qualification gap / related observed risk.** Check the persisted current-run run_dir and all resolution paths. An explicit run ID may hide a stale pointer without correcting it. Define the precedence of explicit paths, run IDs and pointers, verify manifests and reject cross-root traversal. Reopening a moved artifact must not resolve the old root or silently fall back to an unrelated canonical run. Reuse the isolation invariant in DF-01.

## DF-03 — P0: lost claim exercise can strand coverage

**Observed workflow defect; source-confirmed mechanism.** In [scripts/adr.py](../../scripts/adr.py), the effective-document builder removes a target when its exercise is STALE_REMOVED or NO_LONGER_EXERCISED (around lines 774–785). round_metrics counts removals (around lines 981–983), but a metric is not an acceptance gate. Verify the finalization paths for a coverage point whose last active target disappears.

Synthetic reproduction: a requirement states that an overdue book cannot be renewed. One atomic test is the only active witness. Correct its procedure to use a different observable, omit claim_exercises, and submit a valid-looking maintenance payload. Inspect both the active coverage point and its exercise map. The system must not finalize a green, fully covered suite with no witness.

Corrective direction:
- Make at-risk claims visible in the work order before authoring.
- Require explicit per-claim disposition when a changed procedure affects its observable step.
- Validate target activity, claim identity, step bounds, semantic witness and bidirectional links.
- Reject accidental last-witness loss or require an explicit authorized disposition (replacement, requirement withdrawal, unresolved Question with honest coverage state). An out-of-scope point already dispositioned must not cause a spurious failure.
- Allow authorized recovery of a previously withdrawn claim in a later round, preserving prior withdrawal history and stable IDs. Review the current RETRACE contract; do not simply bypass requirement authority.
- Handle consolidation, supersession and new claims; a retired case cannot count as an active witness.
- Reject invalid analysis/procedures transactionally; do not advance pointers or leave partial artifacts.

## DF-04 — P1: stale E2E stage map

**Observed workflow defect.** Updating a journey's steps or a component case can leave copied stage metadata with obsolete triggers, expected results or observation locations. A syntactically valid composition may then mislead an executor.

Synthetic example: checkout → payment → receipt. A revised checkout uses a confirmation panel instead of the old receipt screen. The stage map still refers to the deleted screen. Test both journey-only and component-only revisions, reordering, removed steps, changed oracle_step, and superseded components. Recompute or explicitly revalidate stage bindings from current effective definitions. Enforce valid active composition, step indices, order, provenance and observability; preserve unchanged definitions. When semantic binding cannot be established, block readiness or finalization with a precise review item. Do not use text overlap as proof.

## DF-05 — P1: action–oracle mismatch and false green

**Observed workflow defect; semantic qualification gap.** The procedure gate in [scripts/procedures.py](../../scripts/procedures.py) validates oracle_step, designed oracle and literals (around lines 471–485). Those are useful structural checks, not sufficient causal evidence. A step changing a destination shelf can incorrectly expect both origin and destination shelves to change even though no action changes the origin.

Require a semantic review of changed procedures against the design, authoritative evidence, and state transitions. Include:
- each asserted mutation is caused by an action or justified setup;
- expected observations are accessible on the chosen surface;
- negative scenarios reach the intended rejection instead of failing at an unrelated guard;
- positive controls prove prerequisites, access and functionality work;
- transient notifications are observed before navigation/reload, persistent state independently afterward;
- a downloaded file is opened and its required contents verified, not just its existence;
- data-preservation tests check identities, values and relationships, not counts alone;
- compare old and new fixture values to ensure a genuine mutation;
- concurrent or reordered events are actually controlled (barriers, retained requests, independent sessions), not inferred from two tabs or generic throttling.

Use native semantic reviewer output plus deterministic validation of its evidence/coverage contract. Do not add a brittle keyword-only semantic classifier or require artificially long procedures. Keep uncertainty visible. Include known-bad and valid controls in evaluation fixtures. Never claim that passing a schema gate proves software correctness.

## DF-06 — P1: cleanup semantics and fixture isolation

**Source-confirmed mechanism.** [scripts/procedures.py](../../scripts/procedures.py#L119-L122) derives SELF_CLEANING from a nonempty cleanup list. An instruction such as “restore the shared seed database” is not a case-owned cleanup. A read-only case may need no cleanup, and a destructive case may need an isolated database.

Separate a typed restoration strategy from free-text cleanup, with compatibility for existing schema readers. Candidate strategies: READ_ONLY, SELF_CLEANING, REQUIRES_FIXTURE_RESET, ISOLATED_DATABASE, EXTERNAL_STATE. Validate the relationship between actual effects, ownership, setup and restoration. For example, a checkout that consumes a copy must either restore only its own changes or declare the harness reset. A case that requires a reset cannot claim self-contained cleanup. Avoid enforcing a new enum until adapters, migration and export compatibility are qualified.

## DF-07 — P1: readiness versus execution and fixture truth

**Observed reporting/qualification gap.** Functional READY, automation readiness, actual fixture availability and execution verdict are different axes. A design can be structurally ready while its data, hardware, policy or execution surface is unavailable. A fixture catalog is not proof of seeding or reachability.

Keep case-local aliases namespaced or explicitly mapped to shared fixture IDs. Record provenance, availability state (planned / verified / external / runtime), expected state, preparation, verification and cleanup/reset. Validate conflicting reuse of consumed data. Avoid relying on another case's execution order unless a real journey declares it. Make manual and automated readiness distinct; preserve existing statuses and consumers where possible. Require evidence for a claimed available fixture, never fabricate production data or credentials.

## DF-08 — P2: oracle_step patch ergonomics

**Observed workflow friction.** An otherwise small procedure correction may require resubmitting a whole procedure just to move the oracle. Inspect the actual patch schema and add oracle_step only if compatible with the typed patch contract. Validate final merged procedure exactly as a full submission, reject out-of-range and nonobserving steps, revalidate affected claim and E2E bindings. Preserve the previous definition when a patch is rejected. Compare patched and full-procedure outcomes for equivalence.

## DF-09 — P2: work-order clarity and early validation

**Observed workflow friction.** Some rules (compound designed expectations, named fixture references, evidence-backed execution variants) are discovered through repeated rejected submissions. Surface the exact current vocabulary and field obligations in generated work orders, with valid and invalid synthetic examples. Offer an official side-effect-free validation/preflight entry point for batches if not already supported. Return precise paths, all errors, machine-readable diagnostics and nonzero exit on failure. Do not create a second divergent validation implementation or rely on internal APIs and hardcoded paths.

## DF-10 — P1: scope-correct reporting and reproducibility

**Source-confirmed distinction / qualification gap.** round_metrics in scripts/adr.py uses built cases for some status counts, while the effective suite includes carried-over definitions. Delta counts and effective totals are intentionally different populations; consumer-facing reports must label the denominator. Reconcile totals against effective active/retired case sets, status distributions, automation readiness, affected/new/unchanged counts and artifact hashes. Reports and export previews should not silently omit unchanged cases from suite totals. Distinguish procedures submitted, procedures materially changed, and actual execution. Check JSON/HTML/Markdown parity. Provide checkpointable review with completed/remaining IDs and evidence, without claiming an interrupted review finished.

## DF-11 — P1: first publication of an effective suite

**Qualification gap, not an asserted Azure defect.** The ADR delta is appropriate when an existing managed canonical suite is already published. Verify the supported workflow when an effective suite includes unchanged canonical cases, updated cases and new ADR cases but no original Test Cases have been published. A delta alone cannot be assumed to publish everything.

Use mocked Azure API and synthetic cases to qualify complete first-publication planning, stable export keys, no duplicate Work Items, correct suite links, conflict detection, execution history, idempotency and remote-revision checks. No live calls in dogfood. If not supported, document a safe explicit workflow or fail closed; do not silently publish obsolete definitions first. Existing authorization and prepare/apply separation must remain intact.

## DF-12 — P2: maintainability, review cost and trace precision

**Observed workflow friction / proposals.** Large incremental rounds can consume a substantial agent budget. Support resumable semantic review with small batches, hashes, explicit decisions and independent evidence. Risk-based prioritization may schedule the review but must not be described as full coverage when it samples. Distinguish a second pass by the same model from independent review. Map native automated tests to functional claims only when their assertions and context actually support them; no credit based on a similar name. Avoid broad inherited requirement references that inflate coverage. Investigate approved maintenance of a missing test for an unchanged requirement without fabricating a behavior-changing decision; if unsupported, expose a clear proposal/review path.

## What should be preserved

- Stable IDs and export keys, immutable finalized overlays and explicit authority.
- Existing CORRECT / RETRACE / CONSOLIDATE semantics; product behavior changes remain separate.
- Rejected submissions record no partial changes.
- Unaffected cases remain byte-equivalent.
- Offline reports and local publication preview; explicit authorization for remote writes.
- Native agent reading and deterministic validation complement each other; neither substitutes for the other.
- Existing local-first, portable CLI and canonical schema compatibility.

## Scope of this PR

Documentation and implementation/qualification plan only. No runtime changes, no version bump, no claim that any proposed regression has passed. Follow the linked plan for corrective implementation in a subsequent reviewed change. Prioritize isolation and coverage invariants before using a maintenance candidate on a valuable baseline.
