# ADR maintenance and Azure publication — follow-up qualification

Companions: [dogfood findings](adr-maintenance-dogfood-findings.md) and [hardening plan](adr-maintenance-hardening-plan.md).

Status: documentation and synthetic regression design only. This extends DF-01 through DF-12; it does not claim that the public runtime has been fixed. All example identities, cases, quantities and targets below are fictional. No external artifacts or live service calls are required to implement the tests.

## Follow-up priorities

| ID | Priority | Existing work package | Additional scope |
| --- | --- | --- | --- |
| DF-13 | P1 | H08 / DF-11 | Explicit flat/root-only Azure placement |
| DF-14 | P1 | H08 / DF-11 | Complete effective-suite export across multiple ADRs |
| DF-15 | P1 | H08 / DF-11 | Resumable publication, read-back and safe adoption |
| DF-16 | P1 | H08 / DF-10 | Preserve ADR provenance and status metadata |
| DF-17 | P1 | H02 / DF-03 | Repair coverage without fictitious decisions or orphan cases |
| DF-18 | P1 | H03 / H06 | Avoid inherited stale oracle indices and stage anchors |
| DF-19 | P0 | H01 / DF-01 | Qualify isolation beyond an opt-in guard |
| DF-20 | P2 | H07 / H08 | Bounded resource usage, checkpoints and publication gates |

## DF-13 — Explicit layout selection

The current root-suite destination option is not the same as a flat layout. Child-suite generation and placement topology must be independently selectable. Add an explicit layout choice (for example, grouped vs root-only; final CLI naming subject to review). Preserve grouped as the compatible default. Flat mode must create no child suites and place each selected active case exactly once into the explicitly resolved root/destination. If no named plan exists, create it only when separately authorized. Reuse an existing exact target; reject ambiguity. Preview topology and exact write counts before apply. Never delete, move or reorganize an existing suite to simulate flat layout.

Synthetic regression: a suite has four active cases and three overlapping groups. Select flat layout: plan creation at most once, zero child-suite creation, four unique placements; second prepare/apply is a no-op. Grouped control preserves existing grouping and deduplication. With both layouts, deny unauthorized creation or requirement linking.

## DF-14 — First publication of the full effective suite

A canonical export plus the latest round's delta is not equivalent to the current effective suite. Example: baseline A, B, C; first maintenance round changes A and adds D; second round changes B and leaves A and D untouched. First publication must create A', B', C and D, with current definitions and stable keys. It must not create outdated A or omit D. Include cases introduced by earlier overlays, exclude retired cases according to explicit policy, preserve unchanged canonical identities, and use verified finalized lineage and manifest digests. Distinguish canonical, delta and effective selection in CLI and plan contracts; no silent fallback. Retired remote records must not be deleted. Validate export/package consistency, exact selected case keys, scope and payload hashes. Test both grouped and flat layouts and manual export compatibility.

## DF-15 — Recoverable publication and independent verification

A one-shot driver that refuses every existing key avoids some duplicates but cannot resume a partial publication. A local after-create receipt alone does not cover a lost response or a failed write before receipt persistence. Reuse the public publisher's existing protected prepare/apply, journal and conflict mechanisms rather than introducing a second publisher.

Acceptance matrix: crash before create; remote create succeeds but response lost; local receipt write fails; placement fails midway; duplicate key; unmapped similar title; conflicting remote revision; plan already created; same request repeated; no authorized permission. After restart, resolve confirmed keys and revisions using explicit managed-ownership evidence, reconcile missing placements only and stop on ambiguous writes. Journal must distinguish intent, committed, verified, uncertain and failed operations. No automatic deletion or overwrite of unrelated work items.

Read-back should compare the complete selected set of remote managed fields (including ordered action/expected pairs, title, priority, descriptions, tags, identity and status metadata), not only membership counts or a sample. Normalize only documented server representations; report actual mismatches and verify existing memberships, no extra placements and no unauthorized writes. A field check or a published case is not a successful functional test execution.

## DF-16 — ADR lineage and publication metadata

Full effective publication must retain the existing portable execution metadata AND applicable ADR lineage (stable export key, source definition/overlay, effective digest, relevant change history). Qualify existing FTD_METADATA_V1 and FTD_ADR_METADATA_V1 readers, synchronization hash and downstream executor compatibility; avoid embedding sensitive source content or machine-local paths. An unchanged case must not be falsely attributed to the latest correction. A new case from an earlier round retains its creation identity.

Make requirement links opt-in and separate from layout. Tags are not equivalent to formal Tests/Tested By links. If links are not requested, preview zero link writes and do not modify existing requirement work items. Preserve functional readiness and automation readiness as distinct metadata and never synthesize an execution verdict or advance a work item lifecycle state merely because it was published. Validate READY, NEEDS_REVIEW, EXPLORATORY and external-blocker cases.

## DF-17 — Explicit coverage repair and honest orphan handling

The schema may require every case to reference a coverage point, even when the old point is no longer exercised. Neither assigning every claim to a single oracle nor inventing an approved change just to satisfy the schema is acceptable.

Support explicit claim-by-claim observation bindings with authority and reason. Preserve superseded historical statements and lineage; add a new point only with real source-backed authority, distinguishing a correction of an incomplete test design from a product behavior change. If no legitimate witness remains, provide a review-required disposition that preserves identity and does not award coverage (or a supported retirement proposal requiring approval). Do not relax the active coverage invariant.

Synthetic cases: replace an approved rule with a new rule; remove one of two claims; remove the last claim of a case while its purpose remains valid; remove the last witness of a required point; restore an authorized prior claim; reject automatic broad binding. Verify bidirectional coverage and step-level evidence, historical immutability and rejection atomicity. Keep unresolved items visible rather than blocking unrelated valid cases or asking for unnecessary human decisions. Existing sources must answer a Question when sufficient; missing detail is characterization, not a fabricated normative requirement.

## DF-18 — Oracle index inheritance and E2E repair

A patch that changes the step list may inherit an old oracle_step that now points to a different observation. Verify full replacement and typed partial patch paths, including changed step count, moved oracles, inherited fields and omitted oracle updates. Require explicit revalidation when the observing step changes; do not silently remap all claims to the new index. Reject out-of-range or ungrounded bindings; unchanged definitions must remain byte-equivalent. E2E stage anchors need current effective actions and expected results for both journey and component changes. A matching string alone is not semantic proof. Revalidate composed stages against their actual active cases and authority.

## DF-19 — Isolation qualification

An opt-in runtime guard that checks configured root, stored artifact root, current pointers and filesystem links is a useful containment measure, but not a complete public clone/relocate design. Qualify all writer entry points, guard absence or invalid configuration, relative path normalization, symlinks, hard links, Windows junctions and stale metadata. Evaluate the cost of scanning a large tree on every write and ensure optimization cannot weaken containment. Validate root before writes; reject mismatches safely; preserve original file inventory and hashes including pointers. Add a supported relocation entry point and explicit legacy compatibility policy. Do not publish implementation-specific local workarounds or imply an opt-in check alone closes DF-01.

## DF-20 — Bounded workflow and release evidence

Keep preparation, qualification, approval, apply and read-back separately checkpointable. Resume an interrupted review or test run from verified evidence tied to code/configuration/manifest hashes, without regenerating the suite. Report actual completed tests, skips and running/failed gates. A passing targeted suite is not a completed full regression, and an in-progress suite is not a green publication gate. For an already published target, offer read-only reconciliation against the final qualified package; do not re-create records. Use side-effect-free preflight to detect unsupported combinations (effective selection, layout, link policy) before authentication or long validation. Expose precise diagnostics and avoid repeated full-suite execution when a valid result for the identical candidate already exists. Preserve local-first operation and authorization controls.

## Implementation sequencing

1. Extend H01/H02 and H03/H06 with DF-17 through DF-19. Keep the baseline, valid controls and false-green regression pairs.
2. Extend H08 with DF-13 through DF-16: one official effective-suite exporter and publisher, explicit layout and link policies, mocked REST tests, stable ownership and resume. Do not copy a one-shot driver into the runtime.
3. Extend H07 with DF-20: checkpointing, full read-back reporting and gating.
4. Verify old canonical, delta, grouped and manual export paths, existing FTE consumers, Windows/Linux and all native CI checks. Document compatible contract changes and migration strategy before release.
5. Reuse the original semantic procedure, fixture, cleanup, readiness and reporting acceptance matrix. No keyword-only semantic validator or arbitrary minimum step count.

No source code, private identifiers, external records or external logs are included. No runtime changes or CI qualification are claimed by this addendum. The synthetic acceptance matrix is proposed and must be executed on the future implementation before declaring these findings resolved.

## DF-21 — P1: self-contained reviewer context in the published Test Case

Extends DF-07, DF-10, DF-16 and H08. Status prefixes and generic readiness blocker codes alone do not tell a tester why a case needs review, what to prepare, or whether a finding is a confirmed defect. The portable canonical mapping includes question references and blocker codes but omits free-text case notes. The existing optional attach_question_details mechanism in [azure_export.py](../../scripts/azure_export.py) and the Open questions section in [integrations/azure_devops.py](../../scripts/integrations/azure_devops.py) are useful foundations; qualify their use for full effective-suite publication, including current dispositions rather than stale question text. Do not build a parallel publisher.

Provide a localized, human-readable summary for every non-ready case: reason, actual missing fixture/evidence/policy, whether the issue is execution readiness or product behavior, affected observation, authorized next action, and linked question/finding with current disposition when available. Distinguish exploratory characterization without a normative verdict from a deterministic acceptance case. Never invent a blocker where the evidence is missing; flag inconsistent classifications (e.g. exploratory with no blocker and a controlled repeatable procedure) for review rather than promoting automatically. Avoid requiring a local HTML report or parsing a machine-readable JSON block to understand the case. Preserve useful setup and fixture descriptions for READY cases too. Filter/redact notes using an explicit publication policy; do not export arbitrary internal evidence, sensitive paths or secrets. Respect existing revision checks and publication consent for metadata-only synchronization; do not recreate cases or alter unrelated fields, requirement work items, lifecycle states or test results.

Synthetic acceptance: publish a fictional suite with one review case missing a seeded account, one review case with unresolved policy, one exploratory race, one external-equipment blocker and one READY control. Read back each remote description through mock REST and prove that a tester can identify the specific reason and next action without a local HTML artifact; verify localized rendering, current resolved/partially resolved question dispositions, sanitized notes, stable keys, no duplicates, no implicit status changes and no sensitive content. Verify unchanged canonical/delta exports and machine-readable metadata compatibility. Offer a read-only preview/diff for already published cases before authorized metadata-only updates.

## DF-22 — P1: risk-based priority and localized rationale

Extend DF-07/10/21: test priority, product defect severity, readiness and automation suitability are independent. Preserve the existing priority_reason and authorized priority mapping in human-readable exports; distinguish proposed priorities from approved ones. Discover the target scale, report any lossy mapping and never silently change a human-approved priority. A blocked critical test remains critical. Prioritize impact on data integrity, authorization, operational correctness and acceptance dependencies rather than step count, layer or ease of automation. No arbitrary fixed priority distribution.

Synthetic controls: a harmless cosmetic variation, cross-account data exposure, corrupt exported identifiers, a delayed response overwriting a newer selection and an unavailable equipment fixture. Review severity and priority independently against stated policy; verify rationale, numeric ordering, locale, all statuses and canonical/effective/mock remote round-trip. Do not mark cases automated because suitability is HIGH. Extend existing semantic review and export contracts rather than a parallel classifier.

## DF-23 — P1: supported interface variants and actual entry-point coverage

A route, endpoint or page can work while the required navigation entry is missing. A journey beginning at a direct URL cannot prove that a user can reach that feature from the required menu. Explicitly trace source-supported interface/client versions, authorized roles, entry surfaces and configurations to case procedures and their observations. Prefer shared procedures with justified variants where semantics permit; split only when necessary. A test must perform the named navigation and verify the entry, destination and authorization. Direct access remains valid for direct-route/API contracts, never as a substitute for a required journey. Distinguish visibility, reachability, backend authorization and actual functional result. No invented interface variants or hardcoded URLs when not required.

Synthetic challenge: a library app has Classic and Compact layouts, both required to expose Reservations through the member menu. Both URLs work, but Compact lacks its menu item. A complete test design catches the missing entry; a direct URL only test cannot claim that coverage. Positive control restores the item; negative control uses an unauthorized role; scope control has only one supported layout. Use source-backed variants, explicit setup and observable destination, distinct per-variant verdicts, and FTE-compatible action/evidence bindings. No aggregate PASS from one variant alone. Trace a manual observation back to the affected claim and current case without silently amending an approved requirement. See the optional [PBD cross-tool proposal](https://github.com/Soturine/product-backlog-designer/pull/4).

## DF-24 — P2: complete but optional question/finding register export

Extend DF-21 beyond per-case context: generate a concise localized suite-level register of questions, findings, answers, decision provenance, affected cases and next actions, with consistent totals and explicit dispositions. Preserve closed entries as history, distinguish defects from documentation gaps, characterization and external readiness. Local output remains the default. Optional target documentation (e.g. plan description or a separately authorized wiki page) requires discovered support, sanitized preview, exact target and explicit consent. Do not create a work item for every question/finding or modify unrelated requirements. Only confirmed bugs are candidates for a separately authorized bug workflow.

Qualify synthetic cases across canonical, delta and full effective exports, readable summaries and machine metadata, current dispositions after two overlays, HTML sanitization, localized headings and metadata-only update without losing steps, identities, links, human edits or execution history. Compare exact fields through mocked REST; preserve no-write mode.

All three entries extend existing H packages; reconcile with current owners and previous DF items. They are proposed regression specifications, NOT_RUN, not newly confirmed runtime defects.
