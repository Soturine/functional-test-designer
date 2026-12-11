# ADR maintenance hardening — corrective implementation plan

Companion: [dogfood findings](adr-maintenance-dogfood-findings.md). This plan is a proposed backlog, not implemented functionality or release qualification. The corrective work must start with a fresh inspection of the current branch and native test contracts; avoid duplicating existing gates.

## Release strategy

Target a compatible corrective release (candidate 2.7.1 only after scope and compatibility review; use a minor version if new public contracts are breaking). Preserve stable IDs, canonical and effective digests, immutable finalized rounds, authorization, no implicit remote writes, and semantic versus deterministic responsibilities. Do not bump VERSION, create a tag, or announce a release merely because documentation has been merged.

Use synthetic test fixtures only. Start with the smallest supported public CLI workflow, then use a larger generated fictional suite to test scale. Do not add domain-specific rules or hardcoded case IDs to runtime. No copied project logs, data, identifiers or absolute paths.

## Work packages and acceptance tests

| ID | Priority | Implementation target | Required regression / acceptance evidence |
| --- | --- | --- | --- |
| H01 | P0 | DF-01/02: safe root resolution and clone/relocate | Old-root pointer, explicit root, relative path, Windows drive and symlink/junction cases; original byte-identical; invalid request performs no write; successful clone retains lineage and validates; restart resumes destination only. |
| H02 | P0 | DF-03: coverage invariant and recoverable claim trace | Last active target removed by a stale exercise; fail or require approved disposition; replacement witness passes; already excluded point remains allowed; later authorized restoration works; no pointer advance on rejection. |
| H03 | P1 | DF-04: journey composition revalidation | Changed stage oracle, reordered step, changed atomic case, retired component and valid unchanged journey; current stage metadata, no dangling links; fail closed or explicit review when unresolved. |
| H04 | P1 | DF-05: semantic action/oracle review | Negative fixtures: mutation without action, wrong surface, unreachable target, rejection before target, stale notification, incomplete file oracle, equal counts with changed records, sequential pseudo-concurrency. Positive controls: correct counterparts and concise two-step cases. |
| H05 | P1 | DF-06/07: restoration and fixture/readiness contract | Read-only, own cleanup, shared reset, disposable database, external state; unavailable fixture cannot imply execution-ready; aliases and conflicting consumption; validate compatibility of old schema and exporter. |
| H06 | P2 | DF-08/09: typed patches and preflight | Moving oracle_step valid/invalid; full vs patch equivalence; claim and journey revalidation; work-order explains all required fields; nonzero exit and no writes on invalid preflight. |
| H07 | P1 | DF-10/12: reporting and checkpointable review | Effective versus delta totals, unchanged/retired cases, incomplete review, definitions changed vs execution, JSON/MD/HTML/preview parity; resume at checkpoint and never count sampled review as complete. |
| H08 | P1 | DF-11: first effective publication planning | Offline mock: no remote canonical suite, mixed new/changed/unchanged cases; complete reviewed plan or explicit unsupported diagnostic; repeat idempotently; preserve managed keys and suite links; conflict and history rules; zero live writes. |
| H09 | P2 | DF-12: precise trace / missing-case maintenance | Native-test evidence with misleading names versus real assertions; inherited trace that does not exercise claim; approved correction of missing coverage without fabricated product change, or clear review-only unsupported path. |

### H01/H02: blocking invariants

1. Resolve and authorize the artifact root before opening a write transaction; do not trust path strings from metadata. Validate both destination and resolved path containment, including links and stale paths. Inventory all writer entry points (start, analysis, procedures, finalize, output generation, pointer updates, caches and diagnostics).
2. Establish legacy migration strategy: existing validated artifacts remain readable, relocation cannot invalidate parent digest mid-round, any new metadata format must be explicitly versioned and documented. Test rollback/atomicity and no cross-root writes on rejection.
3. Compute coverage from effective active cases, not simply nonempty textual refs. Track every affected claim exercise and reason. Validate claim-to-step mapping and final coverage with explicit distinction between active, unresolved, withdrawn and out-of-scope points. Restore a trace via a supported authorized operation, never manual mutation of a finalized overlay.
4. Preserve history when a witness is removed deliberately; forbid false green. Preserve genuine valid consolidations/supersessions and previous lineage.

### H03/H04/H05: semantic protocol, not keyword inflation

Inspect current design/procedure/ADR contracts and existing semantic reviewer/gates first. Where available extend those, rather than introducing an independent parallel schema. For each changed procedure record the design intent, source-backed invariant, actor and state, action sequence, observable result, evidence and reviewer disposition. Reviewer must actually read relevant source and case content. Deterministic gates verify shape, references, complete accounting, indices and unambiguous statuses; they do not generate or certify natural-language semantics by themselves.

Provide synthetic challenge pairs:
- edit only shelf destination / incorrectly assert source also changed; corrected counterpart changes both explicitly;
- invalid input rejected at login / rejection reaches target with authenticated valid control;
- file downloaded / file opened and rows and scope independently checked;
- UI notification expected after reload / transient observation before reload and persistent check afterward;
- test A consumes shared inventory that test B requires / separate setup and verified reset;
- event A and B arrive in order by chance / controlled out-of-order responses, prove completion order and values;
- concurrent save / use independent connections and synchronization, then verify exact state;
- upgrade preserves counts but swaps record values / snapshot and compare stable identities and values.

Use only authorized synthetic evidence. The implementation must not mandate a fixed number of steps, regex-only verdicts, model-specific wording, or fabricated execution. Support human review where policy, hardware or setup remains unknown. A semantic gate should explain why a case needs review and give a targeted repair path, not silently lower the bar.

## Regression protocol

- Inspect repo instructions, CI, pinned dependencies and current test runner before edits. Establish baseline with exact commands, platform, version and commit.
- Add failing synthetic regressions for each verified defect before fixing when practical. Keep baseline and negative controls. Use temporary directories and a mock transport for Azure. No live publication, no private artifacts.
- Run targeted tests after each coherent fix. Run all repository-required checks, full suite, CLI integration, contract tests, packaging/installation checks and supported platform CI before merge. Run pre-commit/lint/type checks if defined in repository. Do not bypass gates, weaken assertions, hide failures or relax schema to make tests pass.
- Windows and Linux: path portability and real supported filesystem behavior; report unavailable privileges/platforms rather than fake coverage.
- Validate canonical generation, ADR start→analysis→procedures→finalize, rejected transitions, two successive overlays, stale pointer, immutable history, preserved identity and unchanged bytes, no unauthorized external write. Check old 2.6/2.7 run compatibility using synthetic historical fixtures and document migration.
- Verify FTE-facing and Azure export contracts with existing consumers/mocks; do not expand external write surface.
- Measure before/after: active coverage losses, rejected false-green examples, valid-control acceptance, fixture contract consistency, stage-map correctness, exact untouched-case preservation, output consistency, runtime cost and reviewer effort. Counts alone are not proof of procedure quality.
- Separate actual execution results from proposals and source inspection. Capture exact command/exit code, failure reproduction, commit, environment, coverage limits and unresolved risks.

## Commit and review plan

1. Isolation/portable references with regression tests.
2. Coverage invariant and authorized trace recovery.
3. E2E stage and procedure semantic qualification.
4. Fixture/restoration/readiness contract (compatibility adapters if needed).
5. Patch/work-order/preflight and reporting.
6. First publication and resumable review qualification.
7. Full regression and migration documentation; review release scope.

Each commit should be coherent, testable, and avoid unrelated refactors. Use normal branch/PR workflow, no force-push or unrelated changes. No AI coauthor trailer. Link findings and acceptance tests in the PR. The documentation PR is deliberately separate from the runtime changes.

## Definition of done

- P0 regressions demonstrably fixed without new regressions; no cross-root writes, no unaccounted last-witness loss.
- Every P1 item either passes its synthetic acceptance matrix or is explicitly blocked with a reviewable limitation and release decision.
- All valid controls pass; deliberately incorrect procedures are rejected or marked review-required with grounded reasons.
- Compatibility and downstream export qualification are evidenced, not inferred from passing unit counts.
- All official checks and CI results are reported, including skips and known failures. No claiming success for a job not run.
- Documentation and public history contain only generalized, synthetic material. No real project names, data, screenshots, identifiers, secret values or private paths.
- Maintainer reviews before merge/release. No version bump or release based on this document alone.
