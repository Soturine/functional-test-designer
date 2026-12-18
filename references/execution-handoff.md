# Execution handoff contract (`ftd-execution-handoff/1`)

An optional, local, read-only package of a validated suite for an executor (for example the
Functional Test Executor, FTE). It is an **addition**: Azure publication and `FTD_METADATA_V1` are
unchanged, FTD does not depend on any executor, and no executor has to read this file — an executor
that reads Azure Test Cases keeps working as before.

```text
python scripts/handoff.py --run <run> [--adr adr-NNN]
→ <artifact_root>/output/handoff/ftd-execution-handoff[-adr-NNN].json   (live_calls: 0)
```

Without `--adr` it packages the canonical suite; with `--adr` the effective suite of a FINALIZED
ADR round, after the same fail-closed lineage checks as `/ftd-adr` and `/ftd-azure`.

## Rules

1. **Identity** is `export_key` (`canonical:TC-NNN` or `adr:TC-NNN`) plus `definition_digest`, the
   same digest ADR lineage records as `previous/effective_definition_digest`. Never the title.
2. **Planning inclusion is not execution eligibility.** Every case is listed with its FTD `status`;
   `execution.eligibility` is `ELIGIBLE` (`READY`), `EXPLORATORY_ONLY`, `REVIEW_REQUIRED` (any other
   or unknown status) or `BLOCKED` (`BLOCKED*`, or a retired case). `READY` never means executed.
3. **The executor never changes an expected result.** A discrepancy is reported against
   `export_key` + `definition_digest`; FTD maintains the suite (`/ftd-adr` CORRECT, RETRACE,
   CONSOLIDATE).
4. **Retired cases stay listed** (`lineage.state` `SUPERSEDED` or `CONSOLIDATED`, eligibility
   `BLOCKED`, `execution.retired: true`) so earlier results remain attributable. A survivor carries
   `lineage.aliases[]` with the retired export keys.
5. `configuration_applicability: null` means FTD stated none: do not fan a case out to
   configurations. `execution_variants` are ways to run the same case, never extra cases.
6. `oracle_steps` are the steps whose expected results decide the verdict (from
   `claim_exercise_map`, else the last step).
7. `variant_rows` (T04, only when the run declares variant matrices) are declared, evidenced
   combinations: run only those rows, and keep a separate verdict for each case listed in a row
   (`judged_with` names the others). Never fan out to combinations that are not listed. An
   `execution_variants[].oracle` (PM-38) says how a variant is judged; it is never an outcome.
8. `execution_plan` and `execution_order` (PM-33, only when the run declares a plan): phases give a
   recommended order, and a case in a `parallel` phase may run alongside the others of that phase.
   `mandatory_predecessors` are declared, evidenced dependencies that must pass first. ADR rounds do
   not re-declare the plan. A case a round created is listed in `execution_plan.unplanned`, with no
   position and no assumed predecessor. A predecessor that is no longer active appears under
   `retired_predecessors`; the executor decides how to restore that state instead of running a
   retired case.

## Optional project context

`scripts/project_context.py` can project a validated run, or a finalized ADR round, into `ftd-project-context/1`. It works offline, makes no model call and is not required by this handoff, whose contract is unchanged. Each entry has an id, an authority level, source locators, the sources it depends on and a digest. The authority levels are CONFIRMED, INFERENCE, HYPOTHESIS, APPROVED_DECISION and OPEN.

- `check --workspace` marks STALE only the entries whose sources changed.
- `slice --for fte` gives an executor the oracles, fixtures, dependencies, open Questions and decisions in a compact form, with its size next to the size of the sources it stands for.
- `contribute` records an executor observation (`ftd-execution-observation/1`). It must be bound to a case's export key and definition digest, and it is written once. It never edits a requirement, rule or oracle; a DISCREPANCY goes to review. Credential-like text is refused anywhere in the observation, including `scheme://user:secret@host` URLs. A RESULT carries `result.status` (PASS, FAIL, BLOCKED, ERROR, INCONCLUSIVE, ABORTED, MANUAL_REQUIRED, SKIPPED, NOT_RUN) and `result.verification_level` (ASSERTION_VERIFIED, RUNNER_ONLY, CLAIM_ONLY, NONE, UNVERIFIED). A PASS or FAIL must be ASSERTION_VERIFIED and list `attempt_statuses` in the runner's words: `passed`, `failed`, `timedOut`, `skipped`, `interrupted` or `error` (case-insensitive; `pass`, `fail`, `timeout`, `skip`, `aborted` and `blocked` are also read). Every attempt must be readable, so a null, empty or unknown attempt is refused. A PASS must end in a passed attempt, and a FAIL in a functional failure (`failed`). A timeout, a skipped or interrupted run, or an infrastructure error is not a FAIL: report it as ERROR, BLOCKED, SKIPPED, ABORTED or INCONCLUSIVE. Those statuses need no verified level, but any attempts they list must be readable. Even an accepted verdict is recorded as the executor's declaration (`result_standing`, with `final_attempt` and `independently_verified_by_ftd: false`): FTD did not observe the execution.
- Text that looks like an instruction to an agent is flagged, never followed or deleted.

## Shape

| Field | Content |
|---|---|
| `schema` | `ftd-execution-handoff/1` |
| `producer` | `release`, `generator`, `public_schema_version`, `internal_schema_version`, `skill_commit` |
| `source` | `run_id`, `canonical_digest`, `adr_run_id`, `effective_digest` |
| `test_cases[]` | `export_key`, `case_id`, `definition_digest`, `title`, `objective`, `priority`, `test_basis`, `primary_type`, `status`, `execution{eligibility, blocking_questions, readiness, readiness_blockers, automation_suitability, automation_layer}`, `preconditions`, `test_data`, `steps[{step, action, expected_result}]`, `oracle_steps`, `postconditions`, `cleanup`, `state_contract`, `request_contract`, `execution_variants` (with an optional `oracle`), `variant_rows` (T04, optional), `execution_order{phase, phase_number, parallel, mandatory_predecessors, retired_predecessors?}` (PM-33, optional), `configuration_applicability`, `questions[]`, `trace{requirement_refs, source_identifiers, source_refs}`, `lineage{origin, state, aliases, superseded_by, consolidated_into, declared{…}, maintenance[]}` |
| `variant_matrices` | (T04, optional) the run's declared matrices `{name, axes, rows[{values, cases, evidence}]}` |
| `execution_plan` | (PM-33, optional) the canonical plan `{phases[{name, cases, parallel}], dependencies[{before, after, reason, evidence}], unplanned, retired_in_plan}` |
| `package_digest` | stable digest of the package without `producer` |

Compatibility: fields may be added within `/1`; none is removed, renamed or given another meaning
without a new schema version. `tests/fixtures/handoff/contract-v1.json` pins the consumer view and
`tests/test_handoff.py` checks it.

## Execution selection (front T)

```text
python scripts/handoff.py --run <run> [--adr adr-NNN] --execution-selection full|critical|smoke|impacted [--declaration <file>]
```

It writes `ftd-execution-handoff[-adr-NNN]-<mode>.json` next to the full handoff and never changes the full handoff or the canonical suite. The selected cases are the full handoff's definitions, untouched. `execution_selection` lists every case once, either `included` (with its reason) or `excluded` (with its reason), and names the digest of the full package it came from. The rules are explicit: `full` is every active case; `critical` is the cases whose agent-authored priority is `CRITICAL`; `impacted` is the cases the given finalized ADR round changed; `smoke` is the membership the agent declares. A declaration, `{"execution_selection": "<mode>", "cases": [{"id": "TC-001", "rationale": "..."}]}` with at least five words per rationale, names the `smoke` members or the `impacted` members without an ADR round, or adds cases to `critical`/`impacted`. Retired cases are always excluded. The name differs from the publisher's `--selection` (`delta`/`effective`), which picks the ADR definitions to publish, not executions.

## Lineage and blocking Questions in Azure (`FTD_METADATA_V1`, additive)

The Azure wire format stays `FTD_METADATA_V1`. Two optional keys are added within V1 and appear only
when they have a value, so every block written before them stays byte-identical (no content-hash change,
nothing republished). A V1 reader that ignores unknown keys is unaffected.

| Key | When | Content |
|---|---|---|
| `blocking_question_refs` | `/ftd-azure --question-details` and the case has a blocking Question | ids of the blocking Questions; their text is in the "Open questions" section |
| `maintenance` | ADR rounds finalized by v2.7.0+ | `change_kind` (`UPDATE`, `CREATE`, `CORRECT`, `RETRACE`, `ABSORB`), `supersedes` and `retired_aliases` (export keys) |

The handoff carries the same lineage as `lineage.declared` (`change_kind`, `supersedes`,
`retired_aliases`, `consolidated_into`, `superseded_by`, all export keys). A consolidated case is not
republished; its survivor's `retired_aliases` tells an executor not to run it again, and results stay
bound to the revision they executed.

Executors must accept every FTD export-key form: `canonical:TC-NNN`, `chaos:<run>:CH-NNN` and
`adr:TC-NNN` (cases created by ADR rounds since v2.5.0).

## Relation to Azure

Executors that work from Azure Test Plans keep using the Azure Test Case as source of truth and
`FTD_METADATA_V1` as protocol data. The handoff carries the same `export_key` (also present as the
`ftd-key:` tag), so a result can be joined to either. Publishing execution results back to Azure is
out of FTD's scope.
