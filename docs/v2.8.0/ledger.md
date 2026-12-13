# v2.8.0 candidate — disposition ledger and qualification

**Status: candidate, NOT_READY for release.** Runtime corrections and their regressions are implemented and qualified offline. The complete generation dogfood and the holdout required by the release directive (§8.2) were **not run** in this checkpoint, so `VERSION` stays `2.7.0` and no tag or release exists.

- Baseline: `v2.7.0` = `main` = `develop` = `ca67230`. Branch: `feat/v2.8.0-adaptive-design-maintenance`.
- Sources reconciled: [ADR dogfood findings](../history/adr-maintenance-dogfood-findings.md), [hardening plan](../history/adr-maintenance-hardening-plan.md), [publication follow-up](../history/adr-maintenance-publication-followup.md) (PR #5); [API proposal](../history/api-test-design-proposal-20261211.md) (PR #6); [adaptive assurance research](../ADAPTIVE_ASSURANCE_RESEARCH_20261207.md). These were cherry-picked here with their authorship. `docs/ecosystem-evolution-20261127` adds nothing that `docs/roadmap/` does not already hold.
- No subagent was used. No Azure call, real or otherwise, was made. Every publication test uses the in-memory fake.

## Disposition

States: `IMPLEMENTED` (with a regression that fails on v2.7.0 unless noted), `PARTIAL`, `ALREADY_MET` (with evidence), `DEFERRED` (with reason), `NOT_RUN`.

| Item | State | Evidence / reason |
| --- | --- | --- |
| DF-01, DF-02, DF-19 (H01) | IMPLEMENTED | `common.artifact_root_of` derives the root from where the run is. It fails closed outside `<root>/.ftd/runs/<id>` and when a link inside the root leads out. The pointer resolves by `run_id` under the given root. Output writes replace atomically, and the receipts journal detaches a shared inode. `tests/test_root_isolation.py` covers a byte copy, a hard-linked copy, a move, an internal link (symlink or junction), a linked `output`, a stale pointer and a non-standard layout. The v2.7.0 scripts fail 7/7. Finalized metadata is never rewritten. |
| DF-03, DF-17 (H02) | IMPLEMENTED | Finalize refuses a point that loses its last ACTIVE witness. The loss is allowed only by an APPROVED REMOVES_BEHAVIOR / SUPERSEDES decision, or by a Question that names both the requirement and the case. An allowed loss is recorded as `uncovered` (with `uncovered_history` on restoration) and is never credited. Consolidation moves the witness to the survivor. `tests/test_adr_hardening.py`. |
| DF-08, DF-18 (H06) | IMPLEMENTED | `oracle_step` is patchable. A patch that replaces steps follows the old observing step only when it is present word for word exactly once. Otherwise `oracle_step` is required. Claim mappings follow the same rule (`KEPT_STEP_MOVED`). An out-of-range step is refused. |
| DF-04 (H03) | IMPLEMENTED | Finalize refuses a journey with a stage on a retired case. It also refuses a journey whose component procedure changed unless the journey is listed with an explicit disposition. |
| DF-06 (H05) | IMPLEMENTED | Typed `restoration` (READ_ONLY, SELF_CLEANING, REQUIRES_FIXTURE_RESET, ISOLATED_DATABASE, EXTERNAL_STATE), validated against `cleanup`. It is additive: `state_contract` remains its projection, and undeclared procedures are byte-identical. `tests/test_restoration.py`. |
| DF-07 | PARTIAL | Readiness, automation readiness and execution are already separate fields. Fixture availability states (planned/verified/external) and alias namespacing are not modelled. Deferred: this needs a schema decision with FTE. |
| DF-11, DF-14, DF-16 (H08) | IMPLEMENTED | `--adr <id> --selection effective` publishes every ACTIVE case at its current definition. Untouched canonical cases keep the canonical hash, and changed cases carry the metadata of the round that last defined them. Retired cases are listed and never deleted. `tests/test_azure_effective.py`. |
| DF-13 | IMPLEMENTED | `--layout root-only` creates no suite and places each case once (also into a plan created on approval). `grouped` is unchanged and the default. |
| DF-15 | IMPLEMENTED (read-back); ALREADY_MET (journal, adoption, lost response, uncertain create since v2.7.0, `tests/test_azure_reconciliation.py`) | `--verify <plan>` compares every managed field and placement, exactly once. |
| DF-20 | PARTIAL | An unsupported selection is refused before any credential. A resumable review checkpoint is not implemented. |
| DF-21, DF-22 | PARTIAL | Opt-in `/ftd-azure --case-context` adds the priority rationale with its Azure number and the procedure's declared unknowns. It is off by default because the v2.4.2 firewall freezes the published representation. Section headings are English only. The current Question dispositions after ADR rounds are not exported. |
| DF-05, DF-23 (H04) | DEFERRED | These need semantic review (the agent's role) plus eval fixtures, not a runtime gate. No keyword classifier was added. They are the main subject of the pending dogfood. |
| DF-09, DF-10, DF-12, DF-24 (H07, H09) | DEFERRED | Work-order vocabulary and preflight, delta-versus-total labels, resumable review, and the Question/Finding register are not changed in this checkpoint. |
| FTD-API-01…08 (PR #6) | DEFERRED | The proposal itself asks for guidance and fixtures first and an export only on demonstrated demand. Nothing in this checkpoint justified a new schema or exporter. `request_contract` is unchanged. |
| FT-01…05 (research) | FT-04 PARTIAL (DF-03/04/17/18); FT-05 PARTIAL (H08); FT-01…03 NOT_RUN | FT-01…03 require the semantic dogfood. |
| FTD-I04, FTD-I09 (v2.7.0 partials) | Unchanged | Not re-examined in this checkpoint. |
| Generation-time `claim_exercise_map` (all claims on one `oracle_step`) | DEFERRED | Fixing this needs a per-claim step field in the procedure payload, which is a contract change. |

## Qualification (Windows 10, Python 3.12.6, pypdf 6.15.0)

| Gate | v2.7.0 (`ca67230`) | Candidate |
| --- | --- | --- |
| `python -X utf8 -m unittest discover -s tests` | 711 OK (414 s) | 737 OK at `4dfb031`. Final run: see the PR |
| `python -X utf8 scripts/benchmark.py packs` | PASS | PASS |
| v2.4.2 firewall | PASS | PASS (default representation unchanged) |
| v2.6.0 baseline | PASS | PASS. The only difference from v2.7.0 is the intended `uncovered` disposition on CP-002 (its loss is authorized by ADR-007 SUPERSEDES) |
| Linux, without pypdf, other Python versions | — | NOT_RUN locally. CI runs Linux and Windows on the PR |
| Real Azure | NOT_RUN | NOT_RUN (not authorized) |
| Generation dogfood and holdout (§8.2) | PARTIAL | NOT_RUN |

Publication planning, `build_publication_plan` with 40 suites and no remote state (median of 3, same machine):

| Cases | v2.7.0 | Candidate |
| ---: | ---: | ---: |
| 500 | 0.032 s | 0.021 s |
| 2000 | 0.206 s | 0.096 s |
| 4000 | 0.598 s | 0.195 s |

The gain comes from indexing operations by export key (the old code ran a linear search per placement). The new last-witness gate indexes references once per document.

## Next actions

1. Run one small, complete generation dogfood and one holdout, read natively, from `instructions.md` to an effective-suite mock export. This needs an explicit decision on the token budget.
2. DF-05/DF-23: author eval pairs (false-green and valid controls) and review them semantically.
3. DF-09/10/24, then the version bump, release notes and the PR to `develop`.
