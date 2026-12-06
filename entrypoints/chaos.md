# ftd-chaos

```text
/ftd-chaos [--run <run-id>] [--input-file "<path>/instructions.md"] [--output json,md,html] [--chaos-id <id>]
```

- **Run:** `--run` is optional: without it the command uses the current validated run of the artifact root (`--output-dir`, default `./ftd-output`), recorded in `.ftd/current-run.json` when a canonical run is VALIDATED and verified again on use. An explicit `--run <run-id>` (or run directory) always wins.

Intent: the post-suite real-world, adverse, field, physical and absurd-scenario pass over an already-**finalized** canonical run. It is not limited to the CHAOS expansion dimension. It can cover operator mistakes, device and manual work, recovery, external dependencies, load ideas and unexpected sequences — whatever this project's own evidence supports, never a closed list.

- **Command:** `scripts/workflow.py chaos --run <run> [--input-file ...] [--output ...]`.
  - With `--input-file` it is two-phase, like `/ftd-gen`: normalize the file semantically, then rerun with `--normalized <file>`.
  - Without it, the parent run's saved `normalized-request.json` seeds are reused.
- **Seeds:** each seed becomes an item anchored as `instructions.md#seed-NNN` (the file's own name), from the instructions file, the parent's saved `normalized-request.json` or Markdown seed files. Seeds are inspiration, not authority. Disposition every item honestly — `MATERIALIZED`, `ALREADY_COVERED` with a real `covered_by`, `MERGED`, `QUESTIONED` or `NOT_APPLICABLE` — then go beyond the seeds.
- **Context:** reuse the parent run's persisted context (domain model, canonical cases, Findings, Questions, authority excerpts, evidence index). For more evidence run a real bounded `lookup --source <path> --query "..."` (or `--lines A-B`); only an actual lookup counts toward `runtime_targeted_lookups`.
- **Immutability:** a normative-looking discovery becomes an advisory `canonical_gap_candidate`, never a patch to the suite. A physical, manual or non-automatable case stays in the plan.
- **Internals:** kept from the former Challenge implementation.
  - `scripts/challenge.py` state under `<run>/challenges/<id>/`: `lookup` for bounded evidence reads, then `submit` and `finalize`.
  - The parent canonical digest is re-checked on every command.
  - `CH-*` ids are separate from `TC-*`.
  - State machine STARTED → SUBMITTED → FINALIZED.
  - The saved domain model and evidence snapshots are reused; the corpus is never reread.
- **Outputs:** `finalize` publishes `<artifact_root>/output/chaos/<id>/` in the requested formats.
  - JSON: `chaos-cases.json` and `seed-dispositions.json`.
  - Markdown: `chaos-plan.md`, the Manual/Physical/Field plan.
  - HTML: `chaos-plan.html`.
- **Execution contracts:** a CH case may carry `cleanup`, `execution_variants` and `request_contract` under the same rules as canonical procedures (variants cite evidence and name a resource the case uses; a contract describes the request without tool syntax or unstated thresholds). A load or concurrency CH whose steps name a request must carry its `request_contract`. Each CH gets a derived `state_contract`; nothing irrelevant is required, and finalized chaos runs are never rewritten. The report, organization and `/ftd-azure` payload carry these fields.
- **Oracle:** every step of a non-`EXPLORATORY` CH needs an observable `expected_result` the evidence supports. When the evidence does not define one, declare the `MISSING_ORACLE` unknown (the case finalizes as `NEEDS_REVIEW`) or tag the case `EXPLORATORY`; an oracle is never invented to pass validation.
- **Suite publication:** After finalizing, the suite's own publication (`report.html`, `organization.json`, `execution-plan.md`) is re-rendered from persisted state so the new CH cases appear without a manual `/ftd-render`. It is the parent run's, or that of a run that explicitly supersedes it — whichever currently owns `output/`. The canonical suite stays byte-identical, no source is read and no stage is regenerated; only the publication proof is refreshed.

`ftd-challenge` was renamed to this command and only prints a migration message. Natural language reaches the same dispatcher via the host's `resolved_intent="ftd-chaos"`.
