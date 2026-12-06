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

## Shape

| Field | Content |
|---|---|
| `schema` | `ftd-execution-handoff/1` |
| `producer` | `release`, `generator`, `public_schema_version`, `internal_schema_version`, `skill_commit` |
| `source` | `run_id`, `canonical_digest`, `adr_run_id`, `effective_digest` |
| `test_cases[]` | `export_key`, `case_id`, `definition_digest`, `title`, `objective`, `priority`, `test_basis`, `primary_type`, `status`, `execution{eligibility, blocking_questions, readiness, readiness_blockers, automation_suitability, automation_layer}`, `preconditions`, `test_data`, `steps[{step, action, expected_result}]`, `oracle_steps`, `postconditions`, `cleanup`, `state_contract`, `request_contract`, `execution_variants`, `configuration_applicability`, `questions[]`, `trace{requirement_refs, source_identifiers, source_refs}`, `lineage{origin, state, aliases, superseded_by, consolidated_into, maintenance[]}` |
| `package_digest` | stable digest of the package without `producer` |

Compatibility: fields may be added within `/1`; none is removed, renamed or given another meaning
without a new schema version. `tests/fixtures/handoff/contract-v1.json` pins the consumer view and
`tests/test_handoff.py` checks it.

## Relation to Azure

Executors that work from Azure Test Plans keep using the Azure Test Case as source of truth and
`FTD_METADATA_V1` as protocol data. The handoff carries the same `export_key` (also present as the
`ftd-key:` tag), so a result can be joined to either. Publishing execution results back to Azure is
out of FTD's scope.
