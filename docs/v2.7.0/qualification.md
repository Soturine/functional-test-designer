# Qualification record (v2.7.0 candidate)

Status: **candidate, not released.** Results below are recorded per environment; anything not run
is NOT_RUN, never PASS.

## Environment

Windows 10 (10.0.19045), Python 3.12.6, pytest 9.0.3, coverage 7.14.1, pypdf 6.15.0 (optional).
Linux: NOT_RUN (no running Linux host; the Docker WSL distribution is stopped).

## Baseline (v2.6.0, before any change)

| Run | Result |
|---|---|
| Full suite, Windows, pypdf present | 648 passed, 274 subtests, 360 s |

## Reproduction before correction

Each new behavior test was written first and run against a v2.6.0 worktree:

| Test file | On v2.6.0 | On candidate |
|---|---|---|
| `tests/test_adr_maintenance.py` (18) | 16 FAIL, 2 PASS (positive controls) | 18 PASS |
| `tests/test_provenance.py` (4) | 4 FAIL (`2.3.0` hard-coded, no provenance) | 4 PASS |
| `test_azure_devops_adapter.py` blocked-policy test | FAIL (detailed `BLOCKED_*` cases not skipped) | PASS |
| `tests/test_handoff.py` (6) | module absent | 6 PASS |

## Candidate regression

| Run | Result |
|---|---|
| Full suite, Windows, pypdf present (commit 1a52aca) | **683 passed**, 327 subtests, 479 s |
| Full suite, Windows, pypdf absent (`sys.modules["pypdf"] = None` via `sitecustomize`) | **679 passed, 4 skipped** (the four text-layer tests that need pypdf), 327 subtests, 430 s |
| Regression firewall (6 domains, frozen v2.4.2 fixture) | PASS in both runs (`tests/test_regression_firewall.py`) |
| Linux | NOT_RUN |

No frozen fixture or expected snapshot was edited. No gate was relaxed; one false rejection
(unchanged oracle re-judged by the ADR compound check) was fixed by carrying untouched fields,
while a changed oracle is still checked in full.

## Assertiva (optional meta-check)

Assertiva 0.10.1 (local source checkout, not required by FTD), static `audit` of the committed
candidate exported to a scratch copy, so no report was written into the repository:

| Finding | Disposition |
|---|---|
| `WEAK_ORACLE_SIGNAL`: `test_codes_from_the_selected_sources_are_vocabulary_not_fixtures` asserted nothing | Pre-existing. Fixed: asserts the codes are quoted by steps and are not fixture rows |
| `BROAD_ERROR_EXPECTATION_SIGNAL`: `test_reconciled_catalog_is_bound_into_the_design_record` accepted any `Exception` | Pre-existing. Fixed: expects `IntegrityError` naming the tampered file |
| same signal: `test_source_order_and_prior_clarifications_reach_the_model` | Kept: `assertRaisesRegex` already pins the message |
| `TEST_CLASS_COLLECTION_UNKNOWN`: `HistoryAzure`, `MaintainedHandoffTests` (bases imported) | `MaintainedHandoffTests` is collected by pytest; `HistoryAzure` is a fake Azure client, not a test class, and is correctly not collected |

Execution and mutation modes: NOT_RUN (mutation needs a mutation tool installed in the project).

## Compatibility

- `FTD_METADATA_V1` unchanged; the execution handoff is a separate optional file.
- Public schema stays `2.2`; `run.json` gains an additive `provenance` object.
- Runs stamped `functional-test-designer/2.3.0` verify under the candidate runtime.
- ADR rounds finalized by v2.6.0 load unchanged; new actions only appear in new rounds.
- pypdf, Assertiva and FTE remain optional.

## Limits

- Activation evidence is a blind proxy on one model family, not the reviewer's host router.
- ADR defect A is covered at unit level only (the public pack has no non-requirement identifier).
- Azure is exercised only through mocked REST; no live organization was contacted.
- Deferred items are listed in [audit.md](audit.md).

## Release readiness

Not ready to release: I02, I05, I08 and parts of I04, I06 and I09 are deferred, and dogfood and
Assertiva results must be recorded in the ledger first. The candidate is ready for review as a PR to
`develop`.
