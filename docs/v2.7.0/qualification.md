# Qualification record (v2.7.0 candidate)

Status: **release candidate, awaiting approval.** Results below are recorded per environment; anything
not run is NOT_RUN, never PASS.

## Environment

Windows 10 (10.0.19045), Python 3.12.6, pytest 9.0.3, coverage 7.14.1, pypdf 6.15.0 (optional).
Linux: GitHub Actions `ubuntu-latest` and `windows-latest`, Python 3.12, through the repository's `tests` workflow on every push of PR #4. There was no local Linux host.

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
| `tests/test_azure_reconciliation.py` (14) | methods absent | 14 PASS |
| `tests/test_source_snapshots.py` (7) | module absent | 7 PASS |
| `FrontmatterParsingTests` (strict YAML) | — | caught the description defect of the first v2.7.0 draft, PASS after the fix |

The v2.6.0 test tree run against the candidate code: **647 passed, 3 failed**, and all three are
explained. One expects ADR rounds to emit no `maintenance` key in `FTD_METADATA_V1` (the key is
intended and additive). Two are documentation-link checks for test files that the old tree does not
have.

## Candidate regression

| Run | Result |
|---|---|
| Full suite, Windows, pypdf present (commit 1a52aca) | **683 passed**, 327 subtests, 479 s |
| Full suite, Windows, pypdf absent (`sys.modules["pypdf"] = None` via `sitecustomize`) | **679 passed, 4 skipped** (the four text-layer tests that need pypdf), 327 subtests, 430 s |
| Regression firewall (6 domains, frozen v2.4.2 fixture) | PASS in both runs (`tests/test_regression_firewall.py`) |
| Final candidate, Windows, pypdf present | **711 passed**, 375 subtests, 457 s (clean clone of `ed02fef`) |
| Final candidate, Windows, pypdf absent | **707 passed, 4 skipped** (the pypdf-only text-layer tests), 375 subtests, 510 s (clean clone of `ed02fef`) |
| v2.6.0 baseline (`tests/test_regression_v260.py`): 3 ADR rounds and the reading records of 6 packs, generated from tag `v2.6.0` | PASS; every difference matches a named intended change, and every named change still occurs |
| Linux and Windows CI (GitHub Actions) | PASS on 114d4c8, d560e8a, 5a26669. The v2.6.0 baseline then failed on Linux only, because pack sources carry platform line endings in `size_bytes`; fixed in 9f3a96b by making it volatile and regenerating from tag `v2.6.0` |

The frozen v2.4.2 fixture was not edited. The v2.6.0 baseline is new in this release; it was regenerated once from the v2.6.0 implementation, never from the candidate. No gate was relaxed; one false rejection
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

## Maintenance qualification

`MultiRoundMaintenanceTests` runs four successive rounds over one suite:

1. CORRECT adds a positive control to TC-004.
2. RETRACE removes a wrong requirement trace from TC-012.
3. A new decision creates TC-013, a duplicate of TC-004.
4. CONSOLIDATE retires TC-013 into TC-004.

Each round leaves `unaffected_cases_changed = 0`. The correction and the retrace survive the later rounds. Every other case keeps its digest. The executor handoff of the last round shows TC-004 with CORRECT then ABSORB, TC-012 with RETRACE, and TC-013 retired. The cases are synthetic; the generation dogfood suites were not finalized, so they were not used.

## Executor compatibility (FTE v0.2.0 branch, read-only check)

The candidate's Azure payloads were parsed by FTE's own `FTD_METADATA_V1` reader and re-execution planner:

- every block parses with no issues;
- the survivor of a consolidation plans `REVISED_REEXECUTE`, the retired alias `RETIRED_ALIAS_DO_NOT_EXECUTE`, and its earlier PASS `HISTORICAL_ONLY_NOT_INHERITED`;
- `blocking_question_refs` parses.

That check (2026-12-06, FTE branch at the time) found two gaps that belong to FTE:

- its key pattern rejects `adr:` export keys;
- its readiness does not yet use `blocking_question_refs`.

Rechecked on 2026-12-07 against the FTE v0.2.0 candidate (`feat/v0.2.0-qualification` at `b1b1f44`), read-only:

- **`blocking_question_refs`: fixed.** Readiness turns each one into a `BLOCKING_QUESTION:<id>` gap, even on a READY case.
- **`adr:` keys: partly fixed.** FTE's reader of `ftd-execution-handoff/1` accepts `adr:TC-NNN`. Its Azure identity parser still reports an `ftd-key:adr:TC-NNN` tag as `FTD_KEY_MALFORMED`. That tag is real: a Test Case created in an ADR round is published with it. This remains an FTE-side gap; FTD output is unchanged.

## Activation and installation

- Real selection in Claude Code against six competing skills: [activation.md](activation.md).
- Fresh install: `git clone` into `.claude/skills/functional-test-designer` of a new project, with the eight command files copied. The host lists the skill and all eight `/ftd-*` commands. Every frontmatter parses as YAML. The six synthetic packs pass end to end from the installed copy (`scripts/benchmark.py packs`).

## Generation dogfood

Bare agent vs v2.6.0 vs v2.7.0 on synthetic sources, compared through Expansion: [dogfood/](dogfood/README.md).

## Security

- The branch diff against `main` was scanned for credentials, private keys, e-mail addresses, local user paths and organization URLs. Only public research links and placeholder hosts were found.
- Every new Azure write method is opt-in and listed in a frozen allowlist test; none deletes, removes, runs, records results, attaches or touches Test Points.
- Credentials stay runtime-only.
- Source snapshots never copy secret-like files and are never uploaded.

## Compatibility

- `FTD_METADATA_V1` keeps its schema and every key; `blocking_question_refs` and `maintenance` are optional and emitted only when not empty, so older blocks are byte-identical. The execution handoff is a separate optional file.
- Public schema stays `2.2`; `run.json` gains an additive `provenance` object.
- Runs stamped `functional-test-designer/2.3.0` verify under the candidate runtime.
- ADR rounds finalized by v2.6.0 load unchanged; new actions only appear in new rounds.
- pypdf, Assertiva and FTE remain optional.

## Limits

- Activation was measured in Claude Code only, with two models and 32 requests.
- ADR defect A is covered at unit level only (the public pack has no non-requirement identifier).
- Azure is exercised only through mocked REST; no live organization was contacted.
- The generation dogfood stopped after Expansion on token cost; one sample per arm.
- Deferred items are listed in [audit.md](audit.md).

## Release readiness

Ready for release approval. Every P0/P1 roadmap item is DONE except I04 (dedicated false-green
challenge) and parts of I09 (configuration applicability, safe-resource metadata), which remain
PARTIAL with reasons in [audit.md](audit.md). The merge to `main`, the tag and the GitHub Release wait
for explicit approval.
