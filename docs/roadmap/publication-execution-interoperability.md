# Publication and execution interoperability roadmap

Status: proposed engineering work; not a release or a completed qualification. Scope is the public tool contract and wholly synthetic fixtures only. Preserve the agent-first workflow, the frozen normative baseline, stable case identity and the existing explicit publication approval.

## Prioritized work

| ID | Priority | Gap / evidence | Acceptance criteria |
|---|---|---|---|
| FTD-I01 | P1 | VERSION is 2.6.0 while scripts/common.py stamps 2.3.0. | Report release, runtime/schema version and commit distinctly; keep legacy manifests verifiable. Test old and new runs. |
| FTD-I02 | P1 | Source hashes detect changes but do not themselves ensure original content can be recovered. | Optional private immutable source snapshots with digest, retention and opt-in; verify original artifacts after source edits; never copy secrets or upload sources. |
| FTD-I03 | P0 | Frozen design protects the baseline, but errors in a test definition need an explicit correction mechanism distinct from an approved requirement change. | Add a reviewable correction lineage with original/new procedure, reason, authority, stable case key, question disposition, affected history and independent validation. No direct canonical edits or silent oracle changes. |
| FTD-I04 | P0 | Procedure gates cannot establish semantic truth alone. | Independent semantic challenge for action/oracle consistency, unreachable paths, false-green negative scenarios, authorized concurrency actors, reproducible setup/cleanup and dependency-aware readiness. Distinguish characterization from acceptance; no arbitrary case quotas or script-generated semantic payloads. |
| FTD-I05 | P1 | Family codes can be used as display labels; suite matching uses names. | Separate stable group identity, display label and Azure suite ID; support configurable hierarchy, requirement-backed suites and semantic titles; rename or reorder without duplicate suites. Keep family and case identifiers separate. |
| FTD-I06 | P0 | Azure adapter exports question IDs, not question bodies; no native work-item link or initial plan creation contract in current publication path. | Optional full question/finding details, readiness reasons and known resolver role; preserve manual description/tags, publish approved Tests/Tested By links and create plan only with explicit target/approval. Never invent owner or answer. |
| FTD-I07 | P0 | Exact BLOCKED filter differs from detailed BLOCKED_* states. | Shared explicit status policy across local preview, manual import, REST prepare/apply and ADR. Allow deliberate inclusion of non-runnable planning cases without relabeling or implying execution; no silent skips. |
| FTD-I08 | P0 | Revision guard prevents blind overwrite but whole managed field payloads and partial remote writes require stronger reconciliation. | Three-way field/link comparison, stable keys, persisted per-operation receipts, exact target and revision guards, uncertain-create recovery, no automatic delete, semantic candidate review, no-op second sync. Retain existing ADR protections. |
| FTD-I09 | P0 | FTD_METADATA_V1 is useful but not a complete execution contract. | Versioned backward-compatible metadata for readiness, blocking questions, provenance, setup/cleanup, explicit configuration applicability, safe resources and execution modes. Agree contract with FTE; do not export sensitive fixtures or credentials. |

P0 means correctness or integrity risk, not a claim that a production incident occurred. P1 is interoperability or maintainability work. Validate actual implementation before fixing; avoid rebuilding capabilities already present.

## Synthetic qualification / dogfood plan

Use a new fictional library lending application with a standard and compact UI, librarian/member roles, a local SQLite or PostgreSQL database, a mock notification service and a simulated barcode input. Create a small independent requirements document and backlog with explicit stable IDs, an intentionally ambiguous reservation policy, and a delayed implementation of notification. No proprietary inputs, real endpoints, screenshots or records.

1. Generate the initial suite using native FTD semantic stages and runtime gates. Independent reviewer checks every oracle, coverage disposition, actor, fixture, cleanup and readiness. Include a deliberately wrong test definition and a negative scenario that would pass if the feature were absent.
2. Freeze the run; edit the working requirements file and confirm private snapshots can verify the old run. Correct the wrong test through an approved test-definition correction; separately process an approved requirement change and a code-only delivery. Prove stable IDs, unchanged cases and distinction between decision and evidence.
3. Use fake Azure REST fixtures for a new plan, hierarchy, work-item links, two configurations, overlapping memberships, ambiguous duplicate, manual edit and lost response after CREATE. Compare local preview and prepare; apply only approved operations; rerun with zero unintended creates/updates. Test all detailed blocked statuses and review cases.
4. Round-trip the published cases through the FTE consumer. A blocked case is not executed; a question requiring policy is not guessed; two UI configurations yield independent results; only the executed points receive results. A missing feature cannot produce a normative PASS. Use mock Azure by default; an optional authorized disposable live project is a separate qualification.
5. Record exact commits, commands, inputs, expected/observed outcomes and before/after evidence. Report PASS/FAIL/BLOCKED/NOT_RUN honestly, including semantic reviewer limitations. Do not claim a benchmark improvement from a proposed test.

## Completion and release gates

Each item needs a failing synthetic regression or equivalent reproducible evidence before correction, passing targeted and full tests afterward, documented migration/compatibility and independent review. Do not loosen gates to make outputs pass. Keep current releases stable until implementation and qualification are actually completed. See [workflow](../../references/workflow.md), [output contract](../../references/output-contract.md) and [validation](../../references/validation.md).
