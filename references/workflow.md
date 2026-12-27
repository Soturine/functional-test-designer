# Commands, intents, clarification, outputs and integrations

Public commands: `/ftd-gen`, `/ftd-chaos`, `/ftd-azure`, `/ftd-clarify`, `/ftd-check`, `/ftd-render`.

```text
/ftd-gen   --input-file "<path>/instructions.md" --output json,md,html [--diagnostics] [--output-dir <dir>] [--locale <tag>]
/ftd-chaos --run "<run>" [--input-file "<path>/instructions.md"] [--output json,md,html] [--chaos-id <id>]
/ftd-azure --run "<run>" --output json [--chaos-id <id> ...] [--canonical-only]
```

`ftd-challenge` was renamed to `ftd-chaos`, and `ftd-mcp` was replaced by `ftd-azure`. The old names only print a migration message.

## Intent routing is semantic

Natural language stays first-class, but Python does not interpret it.

- The host model reads the request in context and decides the intent.
- The same words can mean different things in different run states. For example, "now do the real tests" means `ftd-gen` when there are new sources and `ftd-chaos` when a suite is already finalized.
- The host then hands off `resolved_intent`, and `scripts/workflow.py` only:
  - recognizes exact aliases (`/ftd-gen`, `$ftd-gen`, `ftd-gen`); an exact alias always wins;
  - validates the host's `resolved_intent` against the six intents;
  - validates arguments and dispatches.
- There is no phrase catalog. A raw call with neither an alias nor a resolved intent raises `IntentUnresolved`, never a guess.
- Output formats come from explicit `--output`/`output` tokens: `json`, `md`/`markdown` and `html`, in any case. They are never sniffed from free text.

## The instructions file

`/ftd-gen` and `/ftd-chaos` read one user-authored file: `instructions.md` or `instructions.txt`, taken as written. `instructions.html` is accepted only as a converted form of the same content.

- **Resolution** (`scripts/instructions.py`):
  1. An explicit file wins, and it must have one of those names; any other basename is a clear error.
  2. An explicit directory resolves to the single instructions file inside it.
  3. With no path, the runtime tries `<workspace>/docs/`, then the skill's `docs/`.

  There is no recursive search. Two different instructions files in one directory are ambiguous and rejected.
- **Meaning:** the file is guidance, source-selection intent and exploration seeds. It is never authority, never a DSL and has no fixed sections: headings are free-form, and the runtime recognizes none of them. The public template is `docs/instructions.md`.
- **Normalization is a handoff, not a user burden.**
  - `workflow.py gen --input-file ...` prints the file's text and the contract.
  - The host interprets the file semantically and writes the normalized request:
    - `sources` with roles and optional `source_order`;
    - `output`, `reading` preferences, `guidance`, `seeds` and `ambiguities`;
    - `scope_root`, plus `transcriptions` for unreadable sources.
  - `workflow.py gen ... --normalized <file>` validates the request and starts the run. The request must match the file's current digest, and the file can never select itself as a source.
  - The run persists `<run>/normalized-request.json`: the sources, the seeds anchored as `instructions.md#seed-NNN`, the guidance, and the effective settings with provenance.
- **Precedence**, per setting (`EXPLICIT`, `INSTRUCTIONS`, `DEFAULT`): explicit CLI or current user request > the instructions file > skill defaults. For example, `--output json` beats "HTML only" in the file, and "do not use subagents" (`--reading-strategy SEQUENTIAL`) beats a worker preference in the file. The file never widens a scope the user narrowed.
- **Seeds and guidance** reach every model work order as `user_guidance`. They provoke reasoning and never limit it. A seed that the authority or evidence does not support is never promoted to a normative Test Case, a Finding or an oracle.

## /ftd-gen

`/ftd-gen` orchestrates the canonical pipeline, and the user never runs its steps by hand:

1. resolve and normalize the instructions file;
2. lock the sources;
3. read them with lightweight readers, or reuse their catalogs;
4. reconcile;
5. `design`, `expansion` and `procedures`;
6. `finalize` in the requested formats, including diagnostics when asked;
7. `verify`.

**Optional follow-up.** The normalized request may carry `post_generation` (`CHAOS`, `AZURE_LOCAL_EXPORT`), read semantically from any wording or heading in the instructions file, or given as `--after chaos,azure|none` (which overrides the file). The sequence is canonical finalize → optional chaos → finalize chaos → refresh publication → optional local `/ftd-azure` export → stop. `finalize` returns `post_generation` with `done` and `next_actions`: without chaos the local export runs immediately; with chaos it runs when the chaos run finalizes. Remote publication is never a follow-up action: a request containing one is rejected, and `/ftd-azure-publish` runs only on an explicit request. No stage or gate is added.

**Current validated run.** When a canonical run reaches `VALIDATED`, `finalize` atomically writes `<artifact-root>/.ftd/current-run.json` (`run_id`, `run_dir`, `canonical_digest`, `validated_at`). Failed, incomplete and chaos runs never write it. `/ftd-chaos`, `/ftd-azure`, `/ftd-check`, `/ftd-render` and `/ftd-azure-publish --prepare` resolve their run as: explicit `--run` (a run directory or a run id under the artifact root) > the current-run pointer > a clear error. Before use, the pointer is verified again (the run exists, is `VALIDATED`, its manifest is intact and its canonical suite matches the recorded digest); a stale or corrupt pointer is refused, never repaired by guessing. No run is ever selected by folder time or name. Post-generation actions started by `/ftd-gen` pass their own run directly.

A `VALIDATED` run is frozen: nothing later edits its files. To publish a revision, start a new run id with `--supersedes <earlier-run-id>`; the relation is recorded in the new run's `run.json` only. With unchanged sources every file catalog is reused, so a revision needs no reader, and accepted stage payloads can be resubmitted through the normal validators.

The direct form `dispatch("ftd-gen", workspace=..., sources=[{path, role}], ...)` still exists for programmatic callers. A pre-v2.3 request carrying `scenario_profiles`, `evidence_packs`, `risk_conditions` or similar pre-authored semantics is rejected.

### Multi-agent source reading

Many lightweight readers read faster; one main model decides.

- **Planning.** `start_run` plans the reading in `<run>/reading/task-plan.json`.
  - **User source selector:** what the user selected, a file or a directory. It is the reader unit.
  - **Physical source file:** every file resolved under a selector. Each is owned by exactly one selector; when selectors overlap, the most specific one owns the file, and no file is read twice.
  - **File ledger:** one entry per physical file, with digest, role and state. The file is also the cache/reuse unit.
  - The default strategy is `MULTI_AGENT_PER_SOURCE`, where a "source" is a user selector.
- **Readers.** The work order lists `reader_assignments`: one per selector that still has unaccounted files. The host spawns one reader per assignment, preferring Haiku on a Claude host.
  - At most `concurrency` readers run at once (default 8). Assignments carry a `wave` number, and later waves wait.
  - Readers use ordinary file and navigation tools; they never generate helper scripts, parsers or crawlers to automate cataloging.
  - Design, Expansion and Procedures are semantic reasoning stages: write each item from its own claim, evidence and oracle. Never replace that reasoning with a generated mapping or template script that fills field shapes — templated items (one text with only identifiers, codes, fixtures or numbers swapped) are rejected. Helper files never go into the run's `stages/` directory: only the pipeline writes official stage state, and submission and finalize refuse any other file there.
  - `agent_plan.py` cuts a selector above `--max-reader-lines` (default 6000 snapshot lines) into balanced shard units; a reader may split further only when its real context requires. Shards submit with the selector's `selector_id` and a `shard` label, reconcile back into one selector catalog, and their use is reported in the telemetry. Never one reader per physical file.
  - The core role name is `LIGHTWEIGHT_SOURCE_READER`, and no model name appears in the contract.
  - The user can override the worker count, the model or the strategy, including `SEQUENTIAL`, which means no subagents.
  - If the requested model is unavailable, the host says what it actually used.
- **Reader output.** Each reader returns one selector result (`selector_id`, `reader`, `catalog`, `files`). `files` accounts for every file it was assigned: `CATALOGED` with that file's own catalog, `INSPECTED` (read, nothing to add) or `FAILED` with an error. Selector-level facts cite the owned `file` they come from, and excerpts must. The catalog sections are:
  - headings, identifiers, actors, entities, states, operations, integrations;
  - config facts, candidate rules, flows, test assets, excerpts with line ranges, references and ambiguities.

  Claims, oracles, tests, Findings, Questions, coverage and authority decisions are rejected.
- **Submission.** `pipeline.py reading-submit` validates results as all-or-nothing: the digest matches, the role is unchanged, the catalog is non-empty and excerpt lines exist. A worker failure is submitted as `FAILED` with an error.
- **Reconciliation.** `pipeline.py reading-reconcile` refuses while any physical file under any selector lacks a disposition. It writes one provenance-preserving catalog per selector under `reading/selector-catalogs/`, and a `telemetry` block that separates the requested reader model, the reported one and host verification (always `null`). Plans written before selector ownership are upgraded in place on resume, keeping every recorded result. It preserves conflicting identifier statements and cross-references with no majority vote, writes `reading/source-catalog.json` and `reading/reconciliation.json`, and binds the reconciliation into the `TEST_DESIGN` manifest record. Design cannot start before reconciliation.
- **Identifiers in portfolios.** An identifier defined in more than one functional-authority source (every Spec Kit feature has its own `FR-001`) is indexed once per definition, source-qualified (`001-checkout/FR-001`), with `local_identifier` holding the printed text. An identifier defined once keeps its plain form. Design refuses a bare repeated identifier and names the qualified forms. `- **FR-001**: ...` (emphasis around the identifier) is a definition.
- **States:** `PLANNED`, `CATALOGED` (only with a validated reader result), `REUSED`, `FAILED_WORKER`, `FAILED_TO_READ`, `UNSUPPORTED`, `EMPTY` (a zero-byte file, accounted for with no reader) and `MAIN_MODEL` (sequential).
- **Reuse.** Validated catalogs are cached under `<artifact-root>/.ftd/catalog-cache/`. The key is a collision-safe source key (a digest of the normalized path plus a readable suffix) together with the content digest, the role and the contract version.
- **Read once.** Files of one plan with the same content identity (bytes, role, format, snapshot, page count, user transcription) are read once. The first in selection order is assigned; the others carry `same_content_as` and appear in no reader assignment, and each gets that reading, re-addressed to its own path, once it is recorded (`REUSED`). If that reader fails, the link is dropped and the copy is assigned on its own: a failure is never copied. A later run also reuses the catalog of identical content cached under another path (a copy or a move), under the current reading policy only (`reused_from_path`). Every path keeps its own task, selector, result and provenance. Reconciliation reports `file_readings_shared_by_content`.
  - A later run reuses them without rerunning any reader. A changed file, or a changed role, invalidates only that file, so its selector's reader reads just the changed files.
  - Extracted text is cached by digest, so an unchanged large PDF is not re-extracted.
  - Frozen runs are never touched.

### Partitioned Design (large portfolios)

When the authority index holds more than `MAX_PACKET_OBLIGATIONS` identifiers (default 120; `start_run(packet_obligations=N)` overrides it per run), the design work order lists `design_packets` instead of the whole identifier list. Design is still one official stage, accepted whole through every gate.

- **Packets.** Whole functional-authority sources; a source is never split. Runs that fit one context get no packets and behave as before.
  - Sources that name each other (path, folder, "feature 012") or apply the same rule go together. `grouped_by` says which rules and how many dependencies relate a packet, and how many point to another packet: that is where the central agent looks first.
  - Path order stays whenever grouping would give more packets or more references between packets. A run started before this rule keeps its path-order packets.
- **Agents.** `agent_plan.py` lists each packet still to draft as one unit with its wave. Drafting may be parallel; the merge and Design itself stay with one agent. Few agents, or one, is normal: every worker reloads shared context.
- **Context per packet.** `stage_packet.py --packet P` returns:
  - the packet's obligations, which name their line, because the source text travels whole;
  - the identifiers its text cites that other packets define (shared rules arrive this way, with their official excerpt);
  - the non-authority sources under the same feature folder;
  - global context (outside every feature folder), listed by path.
- **Preflight.** `pipeline.py submit --stage design --check --batch P --file fragment.json` runs the full design gates. The packet's obligations are mandatory and every other identifier stays citable. Prefix fragment keys with the packet id.
- **Reuse.** A fragment that passes is kept under `drafts/<run>/design-packets/` with the digest of its obligations, cited references, authority text and the profile axes that reach Design: granularity and the hybrid rule. A resumed session sees each packet as VALID, STALE or PENDING and redoes only the packets that are not VALID. A modality or design-scope change keeps every valid fragment.
- **Reconciliation.** `pipeline.py design-merge --run R --out design.json` joins the valid fragments. Lists concatenate; `domain_model` is merged as a union per dimension. The central agent resolves what spans packets (shared rules applied differently, conflicts between features, duplicates) and submits Design whole.

### Partitioned Expansion and Procedures (the same large portfolios)

- **Expansion** runs over the same packets, against the frozen Design. The work order lists `expansion_packets` instead of every Test Case and claim. `stage_packet.py --packet P` gives a packet's Test Cases, claims and use cases, and `related_tests`: the tests other packets already have for the rules this one cites.
  - A worker evaluates **every** dimension and both checklists for its packet; none is skipped because another packet did it. `submit --stage expansion --check --batch P` applies the full gates. A candidate anchored outside the packet is refused, and so are `test_assets` and `guidance_dispositions`, which concern the whole suite.
  - `expansion-merge` keeps every candidate. A checklist item is NOT_APPLICABLE only when no packet found a candidate, and each packet's reason is kept.
  - The central agent removes what two packets both propose, adds what only the whole suite shows (`rules_across_packets`, journeys across features, test assets, guidance) and submits the stage whole.
  - Fragments resume like Design's: VALID, STALE or PENDING.
- **Procedures** keep their unit, the Scenario Family. In these runs the work order lists the batches, and `stage_packet.py --packet "<family>"` gives one batch with its claims, authority excerpts and sources.

## Helper commands

- `ftd-clarify` ranks open Questions by impact and returns at most five. Its impact order is oracle, actor/permission, starting state, trigger, input partition, execution boundary, side effect, procedure, test data, environment, observability and automation.
  - Ask one question at a time, and respect `stop`, `done`, `proceed` and `skip`.
  - Answers are `USER_CLARIFICATION` evidence. A conflict with approved authority stays visible unless the user explicitly designates an authoritative correction.
- `ftd-check` audits published cases read-only: generic preconditions, abstract actions, unobservable results, hidden variants, path compression, placeholders and readiness.
- `ftd-render` re-renders a validated run from canonical state with zero source reads, and refreshes the publication proof.
- These three accept either explicit data or the `run_dir` / `canonical_path` of a finished run.

## /ftd-chaos (post-suite pass)

`/ftd-chaos` is the real-world, adverse, field, physical and absurd-scenario pass over a **finalized** run (`run-state.json` status `VALIDATED`). It never rewrites that run. It is not limited to the CHAOS dimension, and its themes are never a closed list.

- **Public entry point:** `scripts/workflow.py chaos`.
- **Internals:** the former Challenge implementation is kept to avoid a storage migration: `scripts/challenge.py` and `<run>/challenges/<id>/`. These names are an implementation detail.

```bash
python scripts/workflow.py chaos --run <run> [--input-file docs/instructions.md [--normalized seeds.json]] [--output json,md,html]
# read challenges/<id>/work-order.json; optionally ground a step in real evidence:
python scripts/challenge.py lookup --run <run> --challenge-id <id> --source <selected path> --query "..." # or --lines A-B
python scripts/challenge.py submit --run <run> --challenge-id <id> --file chaos.json
python scripts/challenge.py finalize --run <run> --challenge-id <id>
python scripts/challenge.py verify --run <run> --challenge-id <id>
```

- **Ids and state.** When no id is given, ids are minted as `chaos-001`, `chaos-002` and so on. The state machine is `STARTED → SUBMITTED → FINALIZED` and one-way: `start` rejects an existing id, `submit` and `finalize` are one-shot, and a failed `submit` never advances the state. A mistake is fixed by starting a new id.
- **Seeds** come from any of three places, and all are inspiration, never authority:
  - the normalized instructions file, as items anchored `instructions.md#seed-NNN`;
  - when no file is given, the parent run's saved `normalized-request.json`;
  - Markdown seed files, split structurally into one item per bullet or paragraph (`notes.md#seed-001`).

  Every seed item needs a `seed_dispositions` entry: `MATERIALIZED`, `ALREADY_COVERED` with a real `covered_by`, `MERGED`, `QUESTIONED` or `NOT_APPLICABLE`. The model is expected to go beyond the seeds.
- **Context reuse.** The work order reuses the parent's saved domain model, canonical cases, requirement titles, authority excerpts, Findings, Questions and evidence index.
  - `challenge.py lookup` resolves a bounded, scope-checked excerpt from the run's persisted evidence snapshot, which is written once at `start_run` and bound to the source digest.
  - Only recorded lookups count toward `runtime_targeted_lookups`. `runtime_full_source_rereads` is always 0.
- **Case rules.**
  - `CH-*` ids are separate from `TC-*`.
  - `evidence_refs` get scope and line-range validation. A case without them must declare `MISSING_EXECUTION_SURFACE` or `UNKNOWN_SETUP_PATH`.
  - The ubiquitous procedure rules apply: no vague whole steps, no generic preconditions, observable results.
  - `execution_tags` recognize six core tags but accept any `UPPER_SNAKE_CASE` tag.
  - A non-automatable case is never dropped.
- **Canonical immutability.** The parent digest is captured at `start` and re-checked by every later command.
- **Outputs.** `finalize` writes the private state: `challenge-cases.json`, `seed-dispositions.json` and `challenge-plan.md`, the Manual/Physical/Field Test Plan, which groups canonical cases by reference and never clones them. It then publishes `<artifact-root>/output/chaos/<id>/` in the requested formats:
  - `chaos-cases.json` and `seed-dispositions.json`;
  - `chaos-plan.md`;
  - `chaos-plan.html`, offline and self-contained.

  A `canonical_gap_candidate` is advisory only.

  **Execution contracts:** a CH case may carry `cleanup`, `execution_variants` and `request_contract` under the same rules as canonical procedures (variants cite evidence and name a resource the case uses; a contract describes the request without tool syntax or unstated thresholds). A load or concurrency CH whose steps name a request must carry its `request_contract`. Each CH gets a derived `state_contract`; nothing irrelevant is required, and finalized chaos runs are never rewritten. The report, organization and `/ftd-azure` payload carry these fields.

  After finalizing, the suite's own publication (`report.html`, `organization.json`, `execution-plan.md`) is re-rendered from persisted state so the new CH cases appear without a manual `/ftd-render`. It is the parent run's, or that of a run that explicitly supersedes it — whichever currently owns `output/`. The canonical suite stays byte-identical, no source is read and no stage is regenerated; only the publication proof is refreshed.

## /ftd-azure (local Azure DevOps input)

`/ftd-azure` converts a finalized run's validated state into **local** JSON. It never authenticates, never reads tokens and never calls Azure.

- **Input:** `canonical-suite.json` plus finalized chaos runs — the run's own and, when the run explicitly `supersedes` an earlier one, that run's (they keep their parent). The default is all of them; `--chaos-id` selects specific ones and `--canonical-only` excludes them. It never reads project sources or globs repository JSON. An unfinished chaos run that is named explicitly is rejected.
- **Output:** `<artifact-root>/output/azure/`.
  - `azure-export-package.json` holds `suites`, one per group of the publication organization (see [output-contract.md](output-contract.md#organization-organizationjson)): functional groups in operational order (`REQUIREMENT_BASED`), transversal rules and each execution view (`STATIC`), with `test_case_refs` in placement order, plus an `Unassigned` suite only when some case has no group. Requirement groups (`identifier`, `title`, `suite_name` = `identifier — official title`, `external_id` only when a mapping is supplied, `test_case_refs`) stay as traceability. It also holds one record per case: export key, local id, source kind, title, priority, status, preconditions, test data, steps and expected results, postconditions, cleanup, `state_contract`, requirement refs, related TCs, execution tags, automation suitability/readiness/readiness blockers/layer/tool hint, execution variants, request contract, environment/resources and chaos run id.
  - Every field an executor needs survives into the mapped payload (`map_test_case`): `test_data`, `postconditions`, `cleanup`, `automation.{suitability, readiness, readiness_blockers, layer, tool_hint}`, `execution.{state_contract, required_resources, environment_requirements, variants, request_contract}`, `source_kind` and `trace_refs.related_test_cases`.
  - `azure-preview.json` (`operation: LOCAL_PREVIEW_ONLY`) holds create/update/unchanged/skipped/conflicts and the Suite placements, diffed against local integration state.
- **Keys:** `canonical:TC-001` and `chaos:<chaos-id>:CH-001`. `CH-017` stays `CH-017` locally, and only its export key marks it as a Test Case work item. Integration state keyed `challenge:<id>:CH-nnn` by earlier versions is migrated deterministically (`migrate_integration_state`).
- **Suites:** one work item per case, placed in every suite of its organization groups (a functional group and, for example, the load view), never cloned; suite membership keeps the organization's order.
- **Requirement trace grouping:**
  - A canonical TC goes under its `source_identifiers`.
  - A CH with `related_source_identifiers` is placed directly (`DIRECT`).
  - A CH with only `related_test_cases` inherits the placement of those TCs (`INHERITED_FROM_RELATED_TC`). This is organizational, never authority.
  - A CH with neither goes to `Unassigned`.
  - A case relevant to several requirements is one record with several placements, never cloned.
  - Any official identifier scheme works.
- **Ownership:**
  - `scripts/azure_export.py` owns FTD aggregation: run and chaos selection, export keys and requirement↔case relationships.
  - `scripts/integrations/azure_devops.py` remains the single owner of Azure payload mapping, Suite placement, diffing, idempotency, integration state and the transport contract. Its `apply_preview` stays approval-gated and is never called by `/ftd-azure`.

## /ftd-azure-publish (guarded remote publication)

`/ftd-azure` never connects. `/ftd-azure-publish` is the only remote-writing command and runs only on an explicit publication request; see [entrypoints/azure-publish.md](../entrypoints/azure-publish.md).

- **Prepare** (`--prepare`): runtime credentials (Azure CLI session, Entra interactive sign-in, or a named environment variable), read-only calls against the explicitly selected organization/project/plan (exact id or exact unambiguous name), then a local `publication-plan.json` bound to those ids, the run id, the package and canonical digests and the remote versions used. Zero writes; the plan is never applied implicitly.
- **Apply** (`--apply <plan>`): digests unchanged, same target ids (`TARGET_MISMATCH` otherwise), remote versions unchanged (`CONFLICTS` otherwise), preview shown, approval typed as `PUBLISH <project> / <plan> #<digest>` or given with `--approved`. Without approval, zero writes.
- **Operations:** CREATE Test Case, UPDATE an FTD-managed one (local mapping export key → project id → work item id → last revision and content hash), CREATE child static suites under the destination, ADD placements in order. No DELETE of any kind, no membership removal, no move between projects, no overwrite of an unmapped look-alike or a remotely changed item. Opt-in only (v2.7.0): `--create-plan`, `--link-requirements` (Tests/Tested By to mapped requirements), `--rename-suites`, `--rebase-unmanaged`. Every write is journaled (`integration-state/azure-devops-receipts.jsonl`) and a lost CREATE is recovered by its `ftd-key`, never repeated.
- **Ownership:** `integrations/azure_devops.py` owns target resolution, diffing, placements and the REST transport (GET/POST/PATCH only); `scripts/azure_publish.py` binds them to a finalized run. Tests use a fake transport only.

## /ftd --adr (incremental ADR maintenance)

- `/ftd --adr <file|folder>` (alias `/ftd-adr`, intent `ftd-adr`) runs `scripts/workflow.py adr start --scope <path>` over the current validated run (`--run` wins) and the latest finalized ADR round of that run (`.ftd/current-adr.json`); then `submit-analysis`, `submit-procedures` and `finalize` with the returned `--adr-id`.
- It never regenerates the suite, never rereads the original sources (bounded `lookup` only), never modifies the parent run, and never contacts Azure. Contract: [entrypoints/adr.md](../entrypoints/adr.md).
- Publishing the delta (or, for a first publication, the complete effective suite with `--selection effective`) is a separate, explicit `/ftd-azure-publish --prepare --adr <adr-id>` and an approved `--apply`.
- Finalize refuses, with a repair message, (v2.8.0):
  - a coverage point left without an active witness. Keep the claim with `claim_exercises` STILL_EXERCISED and the observing step, cover it with another case, raise a Question naming the requirement and the case, or cite the APPROVED decision that removes the rule. A point left uncovered while a Question is open must be restored, or its rule removed by an APPROVED decision, in the round that resolves that Question; a later UPDATE / CORRECT restores a withdrawn claim with `claim_exercises` STILL_EXERCISED and the step that observes it again;
  - an E2E journey whose component procedure changed when the journey is not listed in the round (give it UPDATE / CORRECT, or REVIEW_ONLY / AFFECTED_NO_CHANGE with `stage_reviews`: one `{component, journey_step, reason}` per changed component, naming the journey step whose trigger and observation still hold).
- When an APPROVED CHANGES / SUPERSEDES decision drops a value of the previous rule (a number, quoted message or code), every active case on those requirements that still states it in its title, objective or expected results must be rewritten (UPDATE its design) or listed with `keeps_literals: [{literal, reason}]` saying why the value still holds.
- When a defining action changes the step that observed a claim and the analysis does not revalidate it, the mapping is dropped and `submit-procedures` / `finalize` warn `CLAIM_MAPPING_DROPPED`; revalidate with `claim_exercises` if the new step still observes the claim.
- A procedure `patch` may set `oracle_step` and `restoration`. When it replaces `steps`, give `oracle_step` unless the previous observing step is kept word for word.
- Versioned coverage obligations (PM-15): when an APPROVED CHANGES / SUPERSEDES decision replaces a decision that created coverage points, each point keeps its original `statement` as evidence. It gains a `statement_versions` entry (decision, replaced decision, new wording, `migrated_witnesses`, `pending_witnesses`, and `migration` MIGRATED / PARTIAL / NOT_MIGRATED), and `effective_statement` / `effective_decision` follow the decision. Finalize warns `OBLIGATION_NOT_MIGRATED` for a point whose witnesses still describe the old rule, and the round metrics count it (`effective_unmigrated_points`) instead of crediting it. A canonical requirement point is not versioned automatically, because one requirement can hold several clauses: the DF-17 `keeps_literals` rule covers it.
- Question and Finding links (PM-16): an UPDATE, CORRECT or RETRACE entry may carry `associations: [{op: ATTACH|DETACH, ref, reason}]` to fix a wrong link or add a missing one. The case must hold what it detaches, and must not already hold what it attaches. A resolved Question is never attached. Every change needs a reason of three words or more, and a blocking Question needs UPDATE or CORRECT, because the procedure's readiness changes. A detach never resolves the Question: its disposition is unchanged, and its `related_test_cases` follows the link in the effective suite. The case history records the change.
- Typed patches (PM-21): `patch` replaces fields; `append: {field: [items]}` adds items without replacing the array; and `remove: {field: [items or their identity]}` drops items on purpose. Both apply to preconditions, test_data, postconditions, cleanup, notes, unknowns, evidence_refs and execution_variants. Replacing one of these arrays must keep every earlier item that `remove` does not name, otherwise the submission is refused with what would be lost. Identities: a test datum by `name`, an unknown by `kind: detail`, a variant by `kind: description`, an evidence ref by `source:start-end`, a text by its words. `submit-procedures --check` previews, and the recorded round keeps (`procedures.patch-report.json`), what each patch replaced, added, removed and changed, the stale step mappings it dropped, the oracle step move, and the E2E cases that compose the patched case. A complete procedure without `patch` still replaces the whole definition.

## Output selection

- **Formats:** `HTML`, `JSON`, `MARKDOWN`, `DIAGNOSTICS` and `OPERATIONAL`. The default is `HTML,JSON,MARKDOWN`, and the command-line tokens `json,md,html` map to the first three.
- **HTML** links only to published projections.
- **OPERATIONAL** renders the expansion catalog (`output/operational-scenarios.md`).
- **DIAGNOSTICS** writes `diagnostics/`: domain model, expansion candidates, checklists, journeys, test-asset challenge and run metrics.
- **Private run state** lives under `<artifact-root>/.ftd/runs/<run-id>/`.
