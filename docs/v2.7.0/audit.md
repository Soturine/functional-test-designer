# Repository reconciliation and gap matrix (v2.7.0)

## Repository and pull requests (2026-12-06)

| Item | State | Disposition |
|---|---|---|
| `main` f3099dd | v2.6.0 + interoperability roadmap | Base of this branch |
| `develop` 4b5af7c | v2.6.0 evidence | PR target; `main` is one docs commit ahead (the roadmap), carried by this branch |
| tag `v2.6.0` c8dfb7f | stable | Untouched |
| PR #3 (draft, `docs/ecosystem-evolution-20261127`) | two proposal docs, not merged | Source of FTD-E01–E10. Not merged here; its items are dispositioned below so the PR can be closed or rebased on its own |
| `docs/maintenance-integrity-followup` | no own commits | Nothing to carry |
| PR #1, #2 | merged | — |

## FTD-I (publication and execution interoperability roadmap)

Status words: **DONE** (implemented, failing test first, passing now), **PARTIAL** (part implemented,
rest named), **DEFERRED** (not in this candidate, reason given). Nothing marked DONE was only
documented.

| ID | Pri | Disposition | Evidence |
|---|---|---|---|
| I01 version stamping | P1 | **DONE** — generator follows `VERSION`; `run.json.provenance` reports release, public/internal schema and skill commit separately; legacy `2.3.0`-stamped runs still verify | `tests/test_provenance.py` |
| I02 source snapshots | P1 | **DEFERRED** — needs an opt-in private store with retention; not started to keep scope honest | — |
| I03 test-definition correction | P0 | **DONE** — `/ftd-adr` `CORRECT` with intent, defect kinds, authority, stable key, history and independent revalidation; a correction never changes behavior | `tests/test_adr_maintenance.py::CorrectionTests` |
| I04 semantic challenge of procedures | P0 | **PARTIAL** — correction defect vocabulary covers `FALSE_PASS_RISK`, `MISSING_POSITIVE_CONTROL` etc.; the existing `/ftd-chaos`/challenge stage is unchanged. A dedicated false-green challenge is not added | — |
| I05 suite hierarchy identity | P1 | **DEFERRED** | — |
| I06 question bodies, links, plan | P0 | **PARTIAL** — optional `--question-details` exports question bodies into the Azure description; Tests/Tested By links and plan creation are DEFERRED | `test_azure_export.py::QuestionDetailTests` |
| I07 BLOCKED_* policy | P0 | **DONE** — one `excluded_by_policy` for preview, manual import, prepare and apply; every `BLOCKED*` status handled; deliberate inclusion is explicit; skips carry a reason | `test_azure_devops_adapter.py` |
| I08 three-way reconciliation, receipts | P0 | **DEFERRED** — existing revision guard and no-delete rule kept; durable receipts and lost-CREATE recovery need the mocked REST harness extended | — |
| I09 execution contract | P0 | **PARTIAL** — `ftd-execution-handoff/1` (local, versioned, `FTD_METADATA_V1` unchanged) carries identity, definition digest, eligibility, blockers, setup/cleanup, variants and lineage. Configuration applicability is explicitly `null` (FTD does not model it yet); safe-resource metadata DEFERRED | `references/execution-handoff.md`, `tests/test_handoff.py` |

## FTD-E (PR #3 ecosystem proposal)

| ID | Pri | Disposition |
|---|---|---|
| E01 native reading / denominator | P0 | **NOT_RUN** as new work; v2.6.0 native-first tests and the regression firewall still pass |
| E02 semantic coverage | P0 | **PARTIAL** — ADR now separates related requirements (context) from covered ones, and stale claim exercises are withdrawn (defects C, F). A general coverage grade is DEFERRED |
| E03 PBD handoff | P0 | **DEFERRED** |
| E04 FTE contract | P0 | **DONE** for the producer side — see I09; FTE consumption is FTE's work |
| E05 ADR incremental invalidation | P1 | **PARTIAL** — typed RETRACE/CORRECT/CONSOLIDATE keep unaffected IDs and digests (`unaffected_cases_changed = 0`); existing executed-case checks kept |
| E06 meta-evals / Assertiva | P0 | see [qualification.md](qualification.md) |
| E07 metamorphic / adversarial | P1 | **DEFERRED** |
| E08 activation / identity | P0 | **PARTIAL** — description and wrappers rewritten with a blind selection proxy ([activation.md](activation.md)); `skill_commit` identifies the loaded runtime. A live check in the reviewer's host is NOT_RUN |
| E09 resume and trace | P1 | **DEFERRED** |
| E10 broader domains | P2 | **DEFERRED** |

## ADR defects A–G

| Defect | Disposition | Test |
|---|---|---|
| A granular identifiers / tags dropped on update | DONE | `test_a_granular_identifiers_and_tags_survive_an_update` (unit level: the public pack has no non-requirement identifier) |
| B requirement references additive only | DONE — RETRACE removes a wrong trace with a reason; removal fails if it leaves a requirement without a Test Case | `RetraceTests` |
| C related requirement counted as coverage | DONE | `test_c_*` |
| D question minted as requirement | DONE | `test_d_*` |
| E E2E journey reclassified | DONE | `test_e_*` |
| F stale claim exercise kept | DONE | `test_f_*` |
| G no consolidation of duplicates | DONE | `ConsolidationTests` |

On a v2.6.0 worktree 16 of the 18 tests fail; the 2 that pass are positive controls.
