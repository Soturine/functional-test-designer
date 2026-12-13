# v2.8.0 candidate — disposition ledger and qualification

**Status: READY_FOR_REVIEW (candidate).** The runtime corrections, their regressions, a native generation dogfood with a holdout, seeded controls and the full offline qualification on Windows are done. `VERSION` stays `2.7.0`: the version bump, tag and release wait for review. CI passes on Ubuntu and Windows. No real Azure call was made (not authorized, not required).

- Baseline: `v2.7.0` = `main` = `develop` = `ca67230`. Branch: `feat/v2.8.0-adaptive-design-maintenance`.
- Sources reconciled: [ADR dogfood findings](../history/adr-maintenance-dogfood-findings.md), [hardening plan](../history/adr-maintenance-hardening-plan.md), [publication follow-up](../history/adr-maintenance-publication-followup.md) (PR #5); [API proposal](../history/api-test-design-proposal-20261211.md) (PR #6); [adaptive assurance research](../ADAPTIVE_ASSURANCE_RESEARCH_20261207.md). They were cherry-picked here with their authorship.
- No subagent was used. Every publication test and the dogfood use the in-memory fake Azure.

## Disposition

States: `IMPLEMENTED` (with a regression), `PARTIAL`, `ALREADY_MET` (with evidence), `DEFERRED` (with reason).

| Item | State | Evidence / reason |
| --- | --- | --- |
| DF-01, DF-02, DF-19 (H01) | IMPLEMENTED | The root is derived from where the run is, and the runtime fails closed outside `<root>/.ftd/runs/<id>` or through a link that leads out. Writes are atomic: outputs, the HTML report, per-case Markdown, the challenge plan, manual-import files and the shared text cache. `tests/test_root_isolation.py`: the v2.7.0 scripts fail 7/7. |
| DF-03, DF-17 (H02) | IMPLEMENTED | Losing the last ACTIVE witness is refused unless an APPROVED decision removes the rule, or a Question names both the requirement and the case. An allowed loss is `uncovered` and never credited. Coverage over time is handled too: a withdrawn claim can be restored by a later round (`RESTORED`); a round that answers the awaited Question must restore a witness or cite the removing decision; consolidation moves the witness to the survivor. `tests/test_adr_hardening.py`. |
| DF-08, DF-18 (H06) | IMPLEMENTED | `oracle_step` is patchable. An inherited observing step moves only when it is word-for-word unique (`KEPT_STEP_MOVED`). A mapping dropped without revalidation is announced as `CLAIM_MAPPING_DROPPED`, found by the dogfood. A step patch drops an inherited `oracle_alignment` / `claim_steps`. |
| Per-claim step mapping | IMPLEMENTED | `claim_steps` (claim keys or ids → step) replaces "every claim on the oracle step". It is checked only for claim ownership and step range. |
| DF-04 (H03) | IMPLEMENTED | A journey stage on a retired case is refused. So is a changed component whose journey is not listed. A REVIEW_ONLY / AFFECTED_NO_CHANGE journey must give `stage_reviews` (component, journey step in range, reason), kept in the case history. |
| DF-06 (H05) | IMPLEMENTED | Typed `restoration` validated against `cleanup`. It is additive, and undeclared procedures are byte-identical. A shared reset read as self-cleaning is warned about (`SHARED_RESET_AS_SELF_CLEANING`), not refused: whose state a reset touches is a judgement. |
| DF-05, DF-23 (H04) | PARTIAL (guidance + controls) | Per the finding's own advice, there is no keyword classifier. `references/method.md` now has a reviewer self-check: causality, reachable observation, transient vs persistent, file contents, the real user path instead of a direct URL, controlled concurrency, honest restoration. The dogfood exercised it on agent-authored procedures. An independent semantic review (another reviewer, not the same model) was not run. |
| Heuristic audit (§3) | IMPLEMENTED | A labelled en/pt/es set (`tests/test_heuristic_calibration.py`) found two problems. First, the 0.4 word-overlap oracle rule refused 4 of 10 valid concrete oracles while barely separating wrong ones: they are now recoverable with `oracle_alignment`, kept and warned. Second, interval `[1, 10)` and inch `5"` notation was read as broken prose: fixed. `compressed_action` has no false refusal on the set but misses some "X and Y" pairs, which is left as is because tightening it would refuse valid steps. Two further frictions are recorded, not changed: (a) the compound-claim signal is stricter in Portuguese than English, because its English verb list lacks "close/make"; it asks for an `indivisible_contract`, now named as the claim's own field. (b) the ALREADY_COVERED intent alignment is lexical and needed one rewording in the holdout; it guards against false coverage credit. |
| DF-07 | PARTIAL | Readiness, automation readiness and execution are separate fields, and readiness reasons say whether they block execution or only automation. Fixture availability states (planned/verified/external) and alias namespacing are not modelled. This needs a schema decision with FTE. |
| DF-09 | IMPLEMENTED (preflight) | `pipeline.py submit --check` runs the stage's own validation, lists every problem and records nothing (byte-identical run directory, tested). Work-order vocabulary was not changed. |
| DF-10 | IMPLEMENTED | ADR metrics add `effective_*` totals (active, retired, review, blocked, uncovered points). The report labels the round's own counts, and the unchanged-case check is linear. |
| DF-11, DF-14, DF-16 (H08) | IMPLEMENTED | `--adr <id> --selection effective` publishes every ACTIVE case at its current definition. Retired cases are listed and never deleted. `tests/test_azure_effective.py`. |
| DF-13 | IMPLEMENTED | `--layout root-only`. |
| DF-15 | IMPLEMENTED | `--verify` compares every managed field and the plan's full expected membership, including pre-existing members on a no-op republish. It flags stale FTD-owned tags and a second work item with the same `ftd-key`, and reports INCOMPLETE when a case was left unpublished. The three false VERIFIED results found by the audit are regressions in `ReadBackTests`. The journal, adoption and lost-response recovery have been ALREADY_MET since v2.7.0. |
| DF-12, DF-20 | DEFERRED | Resumable, checkpointed semantic review needs a review-state contract. It was not built without a consumer. |
| DF-21, DF-22 | PARTIAL | Opt-in `--case-context` (priority rationale, what is missing before execution). Localized headings are deferred: the v2.4.2 firewall freezes both the Azure description (all headings English) and the rendered Markdown bytes; for example, "Coverage points" stays English in pt-BR Markdown. Changing either is a named representation change that needs an explicit decision. A trial label change was reverted, not re-recorded. |
| DF-24 | DEFERRED | The Question/Finding register in Azure would change the published representation; same reason as DF-21. |
| FTD-API-01/02/03/05/07/08 (PR #6) | IMPLEMENTED as guidance | "API and event surfaces" in `references/method.md`. `request_contract` is unchanged. |
| FTD-API-04/06 | DEFERRED | The proposal itself asks for the sidecar and tool exports only on demonstrated demand with a proven lossless subset. |
| FT-01…05 (research) | FT-04, FT-05 PARTIAL as above; FT-01…03 covered by the dogfood below | |
| FTD-I04, FTD-I09 | Unchanged | Not re-examined. |

## Retrospective audit (round 2, §1)

| Question | Result |
| --- | --- |
| `verify_publication` covers all links and fields, pre-existing placements, unchanged cases and no-op syncs | **Defect, fixed.** It checked only newly planned placements, and tags only as a subset. A removed member, a stale `FTD_STATUS` tag or a duplicate key could read VERIFIED. |
| Conflicts and unpublished cases never VERIFIED | **Defect, fixed.** Now INCOMPLETE. |
| `active_witnesses` needs a valid observation | A stale or no-longer-exercised claim withdraws the witness. A case retired, consolidated or superseded is never one. **Defect, fixed:** a withdrawn canonical case could never witness again. |
| New, historical, restored and consolidated points | New ADR points take their CREATE; a historical `uncovered` point is skipped until restored; an answered wait must be resolved (**fixed**); consolidation retargets. |
| E2E review proves the stages | **Defect, fixed:** presence of REVIEW_ONLY was enough. Now `stage_reviews` are required. |
| Isolation of every writer | Markdown, HTML, challenge plan, manual import and text cache were written in place; **fixed**. Manual import already unlinked old files, so there was no hard-link leak there. |
| Restoration never claims self-sufficiency on a shared reset | Objective cases are refused (SELF_CLEANING without cleanup, READ_ONLY with cleanup); the semantic case is warned about. |

## Dogfood with holdout (§5)

Two synthetic domains were written for this run. **library-loans** (en) is the development domain. **clinic-appointments** (pt-BR) is the holdout, written after every implementation change and used to tune nothing. Every stage payload was authored natively by the agent (Claude, this session) from the sources: design, expansion, procedures, the ADR analysis and the ADR procedures. Each domain then went through generation, finalize, render, Azure export, one ADR round (CHANGES) and, on the candidate, effective-suite publication to the fake Azure with read-back. v2.7.0 ran the same payloads, minus the fields it cannot express (`restoration`, `claim_steps`, `oracle_alignment`, `stage_reviews`, a patched `oracle_step` equal to its default). The reviewer of the procedures is the same model that wrote them, so this is not an independent review.

| | library (dev) | clinic (holdout) |
| --- | --- | --- |
| Cases generated, then after the ADR round | 7, then 7 | 6, then 7 |
| Generation submissions refused before acceptance | 2: an unaccounted use case and an undescribed fixture `DAY_0`, both true positives | 3: missing `structure_reviews` ×2 (true), the `indivisible_contract` placement (message fixed), one lexical coverage alignment (friction) |
| Procedures refused | 1 (`DAY_0`) | 0 |
| ADR round refused | 0. One silent claim drop found: now `CLAIM_MAPPING_DROPPED` | 0 |
| Effective publication + `--verify` (candidate) | VERIFIED 7/7 cases, 7/7 placements | VERIFIED 7/7, 7/7 |
| v2.7.0 on equivalent payloads | accepted | accepted |
| Authored payload size | about 25.5k chars, about 6.4k tokens | about 23.9k chars, about 6.0k tokens |

Seeded controls on the dev domain. NC = must be refused or flagged; PC = must be accepted.

| Control | v2.7.0 | Candidate |
| --- | --- | --- |
| NC-A ADR rewords the sole witness's step without revalidation | accepted (silent loss) | refused: last witness |
| NC-B journey component changed, journey not listed | accepted | refused |
| NC-C journey kept with a bare REVIEW_ONLY | accepted | refused: `stage_reviews` |
| PC-C′ journey kept with `stage_reviews` | accepted | accepted |
| NC-D generation oracle step observes something else | refused | refused |
| NC-E READ_ONLY case that lists cleanup | not expressible | refused |
| PC-F valid concrete oracle in other words (+`oracle_alignment`) | refused (false rejection) | accepted, warned for the reviewer |
| NC-G shared reset declared SELF_CLEANING | no signal | warned |

## Qualification (Windows 10, Python 3.12.6)

| Gate | v2.7.0 (`ca67230`) | Candidate |
| --- | --- | --- |
| `python -X utf8 -m unittest discover -s tests` with pypdf 6.15.0 | 711 OK (414 s) | **763 OK** (499 s) |
| Same suite with `pypdf` blocked at import | — | **763 OK**, 4 pypdf-only tests skipped |
| `scripts/benchmark.py packs` | 6/6 PASS | 6/6 PASS |
| v2.4.2 firewall (packs, Azure fields, rendered outputs) | PASS | PASS (default representation unchanged) |
| v2.6.0 baseline | PASS | PASS. The intended differences are named: the `uncovered` disposition on CP-002 (authorized by ADR-007) and the additive `effective_*` metrics |
| Skill activation and FTE/PBD handoff contracts (`test_activation`, `test_handoff`, `test_native_first`) | PASS | PASS (inside the suite) |
| CI on PR #7 (Ubuntu and Windows, Python 3.12, with pypdf) | — | PASS (the first Windows run exposed a test-only 8.3 short-path comparison, fixed in `9096e06`) |
| Other Python versions | — | NOT_RUN |
| Real Azure | NOT_RUN | NOT_RUN (not authorized) |

Measurements (median of 3, same machine, same payloads):

| | v2.7.0 library / clinic | Candidate library / clinic |
| --- | --- | --- |
| Generation (design → finalize) | 0.549 s / 0.497 s | 0.547 s / 0.535 s |
| Render | 0.289 s / 0.235 s | 0.271 s / 0.251 s |
| ADR round (analysis → finalize) | 0.249 s / 0.228 s | 0.263 s / 0.230 s |
| Publication planning, 4000 cases × 40 suites | 0.598 s | 0.195 s (indexed by export key) |

Runtime cost is unchanged within noise, so the cost that matters is agent rework and tokens. In the holdout, the only rework the runtime could have avoided was the unclear `indivisible_contract` message (fixed) and one lexical coverage alignment (kept on purpose). Every other refusal was a real defect in the authored payload.

## Next actions (for review)

1. Decide whether to accept named representation changes for localized headings (DF-21) and a Question/Finding register (DF-24), which would require new v2.4.2 firewall entries.
2. Model fixture availability (DF-07) with FTE.
3. After review: version bump, release notes, tag. Then, separately authorized, a real-Azure smoke test of `--selection effective` and `--verify`.
