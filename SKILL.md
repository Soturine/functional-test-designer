---
name: functional-test-designer
description: Designs functional test cases, test scenarios and QA test suites from requirements, PRDs, user stories, acceptance criteria, specs, business rules, ADRs, documents (PDF, images, Office) and code, for any domain. Use when the user asks to create, review, complete or update test cases or a test plan ("casos de teste", "cenários de teste", "plano de testes") traceable to requirement IDs, with positive, negative, boundary, permission, concurrency, recovery, security and end-to-end scenarios, executable steps with expected results, open questions, readiness and automation fit; to find coverage gaps in existing tests; or to update an existing suite after a new decision or ADR without regenerating it. Outputs offline HTML, Markdown and JSON plus Azure DevOps Test Plans input; publishes to Azure only on explicit request. Not for writing unit-test code, running or fixing tests, or code review.
---

# Functional Test Designer

A QA method encoded as a skill. **You do the QA reasoning; the runtime enforces the few invariants that protect quality.** The semantic core is yours: understanding requirements, inferring the domain, decomposing behavior, finding contradictions, imagining operator mistakes and failures, and writing procedures. The runtime owns scope, source accounting, identifiers, ids, validation, canonical state and publication. It never invents scenarios and never decides business meaning.

This works for any project: logistics, ERP, SaaS, APIs, IoT, industrial, aerospace, finance, healthcare, mobile. Use the vocabulary of the selected sources, never of another project.

## Boundaries

- A selected file authorizes only that file; a selected directory is recursive only below itself. Never follow imports, links or neighbours outside the selection.
- Every selected source has an explicit role: `FUNCTIONAL_AUTHORITY` (what must happen), `IMPLEMENTATION_EVIDENCE` (what exists), `TECHNICAL_CONTEXT` (how to reach it), `TEST_ASSET` (existing tests: a challenge set, never authority). Conventional test files inside an `IMPLEMENTATION_EVIDENCE` selection are challenged too, keeping their role.
- Never invent an oracle, route, label, field, message, credential, id format or state. Unknowns become Questions or procedure unknowns.
- Write every human-readable text in the run's `output_locale` (explicit request > authority language > request language). Keep code symbols, endpoints, constants, enums, fields, ids and filenames verbatim.
- The artifact root must be an explicit user destination, never the skill root or the source root.
- Design, Expansion and Procedures are semantic reasoning stages: write each item from its own claim, evidence and oracle. Never replace that reasoning with a generated mapping or template script that fills field shapes — templated items (one text with only identifiers, codes, fixtures or numbers swapped) are rejected. Helper files never go into the run's `stages/` directory: only the pipeline writes official stage state, and submission and finalize refuse any other file there. Lightweight readers may use ordinary file and navigation tools.

## Commands

```text
/ftd-gen   --input-file "<path>/instructions.md" --output json,md,html [--diagnostics] [--output-dir <dir>] [--locale <tag>]
/ftd-chaos [--run <run-id>] [--input-file "<path>/instructions.md"] [--output json,md,html]
/ftd-azure [--run <run-id>] --output json [--chaos-id <id> ...]          # local JSON only, never remote
/ftd-azure-publish [--run <run-id>] --prepare --organization <url> --project <id|name> --plan <id|name> --auth <...>
/ftd-azure-publish --apply "<output>/azure/publication-plan.json" --auth <...>   # writes only after approval
/ftd --adr <file|folder> [--run <run-id>]                               # incremental ADR maintenance (alias /ftd-adr)
/ftd-clarify · /ftd-check · /ftd-render
```

- **Routing.** Natural language is first-class, and **you** resolve its meaning in context. For example, "do the real tests" means `ftd-gen` for new sources but `ftd-chaos` for an already-finalized suite. Hand off `resolved_intent`; `scripts/workflow.py` only validates exact aliases and dispatches, and holds no phrase list. `ftd-challenge` and `ftd-mcp` are retired and only print migration messages.
- **The instructions file** is `instructions.md` or `instructions.txt`; `instructions.html` is accepted only as a converted form of the same content.
  - It resolves as explicit path > `<workspace>/docs/` > the skill's `docs/`.
  - It is guidance, source-selection intent and seeds, never authority, and its headings are free-form.
  - Run `scripts/workflow.py gen --input-file ...` to get its text and the handoff contract. Interpret it **semantically** into a normalized request: sources with roles and order, output, reading preferences, guidance and seeds. Then rerun with `--normalized <file>`, which persists `<run>/normalized-request.json`.
  - Explicit command options and what the user says now win over the file; the file wins over defaults. Seeds provoke reasoning and never limit it.
  - If a source's authority role is materially ambiguous, ask one concise question instead of promoting evidence.
  - **Follow-up actions.** Wording such as "depois da run: fazer chaos, converter azure" or "no final quero chaos + Azure local", under any heading, goes into `post_generation` (`CHAOS`, `AZURE_LOCAL_EXPORT`). It is workflow guidance, not authority and not a coverage ceiling. Any Azure wording means the local export; never map it to `/ftd-azure-publish`, which runs only on an explicit request to publish. `--after chaos,azure|none` (or what the user says now) overrides the file.
  - After `finalize`, follow `post_generation.next_actions`: run `/ftd-chaos` when asked (its finalize refreshes the publication and then writes the local Azure package if requested), otherwise the local export has already run. Then stop.
- **Current run.** `--run` is optional: without it the command uses the current validated run of the artifact root (`--output-dir`, default `./ftd-output`), recorded in `.ftd/current-run.json` when a canonical run is VALIDATED and verified again on use. An explicit `--run <run-id>` (or run directory) always wins. Applies to `/ftd-chaos`, `/ftd-azure`, `/ftd-check`, `/ftd-render`, `/ftd --adr` and `/ftd-azure-publish --prepare`; never pick a run by folder time or name. Post-generation actions started by `/ftd-gen` already carry their run.
- **Orchestration.** `/ftd-gen` then drives the pipeline below end to end. Do not ask the user to run stages by hand. Details: [workflow.md](references/workflow.md).

## The pipeline

```text
start (runtime)     scope lock → source records → authority identifiers/titles → locale → test assets
design (you)        domain model → requirements → atomic claims → atomic Acceptance tests → dispositions
                    ── normative baseline frozen ──
expansion (you)     17 dimensions evaluated · operator-error patterns · failure surfaces · test-asset
                    challenge · characterization · E2E journeys          (additive only)
procedures (you)    executable steps · semantic fixtures · unknowns · automation suitability/layer
finalize (runtime)  validation (8 gates) → canonical state → HTML / JSON / Markdown → publication proof
```

```bash
python scripts/pipeline.py start --workspace <root> --source "<selector>=FUNCTIONAL_AUTHORITY" \
    [--source "<selector>=IMPLEMENTATION_EVIDENCE" ...] --artifact-root <dest> --run-id <id> [--locale pt-BR]
# read <run>/work-order.json, write the stage payload, then:
python scripts/pipeline.py submit --run <run> --stage design --file design.json [--executed-by <model that ran>]
python scripts/pipeline.py submit --run <run> --stage expansion --file expansion.json
python scripts/pipeline.py submit --run <run> --stage procedures --file procedures.json
python scripts/pipeline.py finalize --run <run> --formats HTML,JSON,MARKDOWN
```

After each command read the new `work-order.json`: it lists what the next stage must account for (authority identifiers with official titles, frozen tests, dimensions, checklists, discovered test assets, Test Cases needing procedures). A rejected stage returns every problem at once and records nothing; fix and resubmit. Exact payload fields: [stage-contracts.md](references/stage-contracts.md). Method detail: [method.md](references/method.md). Techniques: [test-design.md](references/test-design.md).

With or without an instructions file, you assign each selection a role and pass the requested formats, `--diagnostics`, the explicit source order (`--order`, one group per flag) and any prior clarifications. Finalize applies the requested formats by default.

Authority the runtime cannot extract (a scanned PDF, a PDF without pypdf, an image, an office document) is read natively in the reading stage and transcribed there; `--transcription <source>=<text file>` remains for a user-supplied transcription or a format no reader can open. Unusual identifier conventions can use `--id-pattern`.

## Design stage — normative baseline

- **Reading comes first** (`next_stage: reading`). Read sources in parallel by default; decide semantics centrally.
  - **Reader unit.** Each source selector the user declared (a file or a whole directory) is one logical lightweight-reader responsibility: one entry in the work order's `reader_assignments`. A directory stays one semantic source even though the runtime inventories and accounts for every physical file beneath it.
  - **Concurrency.** On Claude, prefer Haiku and run at most `concurrency` readers at once (default 8); later `wave`s wait for a free slot.
  - **Native-first.** Readers open each ORIGINAL with the host's own tools (file reader, native PDF/document reader, vision) and read everything in it, including tables, figures, diagrams, captions and scanned pages. PDFs, images and office documents are always offered to a reader — in a SEQUENTIAL run to you, attributed `MAIN_MODEL`. The runtime's text snapshot only verifies excerpt lines; a PDF text layer is never proof that the document was read, and pypdf is optional.
  - **Reading declaration.** Every file result carries `reading: {method: native|native_vision|extracted_text, completeness: COMPLETE|PARTIAL, inspected, limitations, tool}`: COMPLETE only when the whole original was seen; a text layer alone is PARTIAL with its limitations. Content only a picture, table or drawn diagram shows goes in `visual_facts` (file, locator, kind, text); Design must give each such fact of authority a disposition. Authority with no runtime text (`transcription_required`) is transcribed in `reading.transcription`, identifiers and titles verbatim. A host that cannot open a format reports FAILED with the reason — never a reading that did not happen.
  - **How readers work.** Each reader uses ordinary file and navigation tools and returns one selector result: provenance-preserving facts that cite their `file`, plus a `files` entry (CATALOGED, INSPECTED or FAILED) for every pending file it owns. It reports the model that actually ran. It never writes helper scripts to automate cataloging and never makes Test Design decisions.
  - **Sharding.** Split an oversized selector into internal shards only when real context limits require it. Shards are submitted with the same `selector_id` and reconcile back into one selector catalog.
  - **Submission.** Submit with `pipeline.py reading-submit`, then run `pipeline.py reading-reconcile`, which refuses while any physical file is unaccounted.
  - **User preferences win.** Honor a worker count, a model, or "sequential" / "no subagents". For no subagents, restart with `--reading-strategy SEQUENTIAL` and read the sources yourself. Never claim a model or mode you did not use.
  - **Reuse.** Unchanged files reuse cached catalogs (`REUSED`); only changed files under a selector are read again. Identical content selected under another path (same bytes, role and format) is read once; the copy is not assigned to any reader and gets that reading under its own path (`same_content_as`).
  - **Semantic barrier.** While readers finish, you may prepare an authority-only normative skeleton: identifiers, titles and candidate obligations. The domain model, claims, Test Cases, Findings and Questions are decided, and Design is submitted, only after reconciliation.
- **You alone own the semantic synthesis**, working from the reconciled catalog, the evidence snapshots and `authority-text/`:
  - decomposing requirements into claims and deciding oracles;
  - judging the conflicts listed in the reconciliation;
  - writing `domain_model`: actors, entities, states, operations, invariants, permissions, integrations, events, dependencies, observables and failure surfaces;
  - everything downstream.
- One requirement per authority identifier. Keep `source_identifier` and `source_title` exactly as the authority states them; the runtime rejects altered titles and invented identifiers.
- Decompose **requirements and business rules alike** into atomic claims. Transversal rules (uniqueness, audit, role matrices, state machines, deduplication, idempotency, history/KPIs, isolation, lifecycle) get their own claims; do not let requirement bullets overshadow them.
- One independently diagnosable failure domain → one atomic Acceptance test. Status change, balance update, audit record and alert triggered by one action are four tests. One audit record's fields may stay one test when they form an indivisible contract — say so in `indivisible_contract`.
- Every authority identifier ends exercised by tests or explicitly `QUESTION_REQUIRED`, `NOT_TESTABLE_WITH_REASON` or `SUPERSEDED_BY_AUTHORITY`. Normative behavior without implementation evidence is still designed; missing implementation becomes a procedure blocker, never a reason to drop it.
- Do not over-compress: when an authority unit lists several items (bullets, sentences, flow steps) and you keep it as one claim, add a `structure_reviews` entry explaining why. The runtime counts items; it never interprets them.
- Keep every authoritative relationship: a test whose scenario also involves other identifiers lists them in `related_identifiers`. With its claims' identifiers they become the test's `requirement_refs`/`source_identifiers` and show as chips on the collapsed HTML card (`TC-001 <title> [REQ-A] [POLICY-B]`).
- Priority (`CRITICAL/HIGH/MEDIUM/LOW`) follows impact: core flow blockage, integrity corruption, security, cross-account leakage, irreversible transitions, auditability, major SLA, recovery, supporting/cosmetic. Always give a short reason.

## Expansion stage — mandatory second pass

The baseline is frozen; expansion only adds. Evaluate every dimension: `NEGATIVE, BOUNDARY, OPERATOR_ERROR, MISUSE, STATE_TRANSITION, DECISION_TABLE, CONCURRENCY, RACE_CONDITION, IDEMPOTENCY, INTEGRATION, RECOVERY, CHAOS, SECURITY, AUTHORIZATION, DATA_INTEGRITY, CROSS_REQUIREMENT, E2E`. Discover candidates from requirements, rules, state models, implementation, existing tests, integrations and the physical/operational workflow. A zero-result dimension is valid only with a summary of how it was evaluated.

- Operator error: walk every universal mistake (wrong resource, wrong association, wrong actor, wrong state, wrong sequence, repeated/omitted action, stale/partial operation, cross-context mistake, physical/digital mismatch, wrong acknowledgement, manual after automatic, abandoned operation). Interpret each in this project's terms, or mark it `NOT_APPLICABLE` with the project-specific reason.
- Chaos/recovery: walk every failure surface (external dependency, network, middleware, device/hardware, cache, database, async worker, retry, duplicate/out-of-order event, partial commit, process restart, session interruption, concurrency, race). Only materialize surfaces that exist in this project. Defined policy → deterministic `DERIVED` test; undefined policy → `EXPLORATORY` test with safe invariants plus a Question.
- Existing tests: normalize each discovered test's intent and disposition it (`ALREADY_COVERED_BY`, `PROMOTE_DERIVED`, `PROMOTE_CHARACTERIZATION`, `QUESTION_REQUIRED`, `TECHNICAL_ONLY`, `DUPLICATE`, `OUT_OF_SCOPE_WITH_REASON`). Coverage is checked on actor, state, trigger, failure domain and expected outcome; a generic test does not cover an unrelated behavior.
- Write each covered intent in your own words for that behavior; an intent copied from the target, or an adversarial scenario (operator error, misuse, chaos, security) "covered" by a happy-path Acceptance test, is rejected. Several independent failure surfaces answered by one Question need a `shared_policy` naming the single decision they share.
- `CHARACTERIZATION` documents current implementation behavior with an implementation oracle; divergences from authority become Findings, never new requirements.
- E2E: after atomics, compose journeys stage by stage from at least two atomic tests; every documented use case gets a journey disposition.

## Procedures stage — executable Test Cases

- Preconditions state the real starting context (never `Preconditions for: <title>`). Test data uses deterministic semantic fixtures (`ROLE_A`, `ENTITY_ACTIVE_A`, `ACCOUNT_B`) with clear properties; real values only when evidence gives them.
- Write **one procedure for both a novice human and an automation agent**. When the evidence supports it, each step says who acts, where, which single action, on which target, with which semantic data, and what becomes observable.
  - Whole steps such as "access the system", "perform the operation", "validate it", "check if it worked", "continue the flow" or "do everything required" are rejected.
  - Never invent selectors, test ids, labels, screens, routes, URLs, endpoints, credentials, DB columns, device commands, messages or timeouts. A missing one stays an unknown.
  - The canonical Test Case stays tool-agnostic. Preconditions → setup, test data → fixtures, action → operation, expected → assertion; see [method.md](references/method.md).
- Every step is one action with an observable expected result. Use one step only when one action completes the failure domain (`single_step_reason`); never compress a multi-action flow.
- READY never needs fabricated literal data. Record only real unknowns: material ones (`MISSING_ORACLE`, `AMBIGUOUS_POLICY`, `UNRESOLVED_PERMISSION`, `MISSING_EXECUTION_SURFACE`, `UNKNOWN_SETUP_PATH`, `EXTERNAL_DEPENDENCY_UNAVAILABLE`) make it NEEDS_REVIEW or BLOCKED; automation-only ones (`MISSING_FIXTURE`, `MISSING_SELECTOR`, `MISSING_ENVIRONMENT`) only affect automation readiness. The test is who could run it: an automation-only kind means a person can still prepare and run the case with what the sources describe and only a harness lacks the fixture, selector or environment. When nobody could reach the starting state that way (no documented path, or the implementation itself prevents it), the unknown is `UNKNOWN_SETUP_PATH` (or `MISSING_EXECUTION_SURFACE`) and the case is not READY.
- Procedures come after the suite is frozen: they never add, delete, merge, retitle or re-oracle a test. The oracle step observes the designed expected result.
- Ground each procedure in the selected evidence: `evidence_refs` (source + section) or an honest path unknown (`MISSING_EXECUTION_SURFACE`, `UNKNOWN_SETUP_PATH`). Use visible labels, one imperative action per step, setup in preconditions, and no generic "log in" step unless authentication is what is tested. Work family batch by family batch from the work order's `evidence_index` and excerpts; do not reread the corpus per Test Case.
- Classify `automation.suitability` (`HIGH/MEDIUM/LOW/MANUAL_ONLY`) and `automation.layer` (`UI/API/SERVICE/INTEGRATION/HARDWARE/MIXED`) independently of readiness.

## Helper intents

Clarify at most five high-impact Questions per round (`ftd-clarify`). `ftd-check` audits a published suite read-only. `ftd-render` re-renders a validated run from canonical state (`python scripts/pipeline.py render --run <run>`). See [workflow.md](references/workflow.md).

## /ftd-chaos — post-suite pass (optional)

Run it only after the canonical suite is finalized. It is the real-world, adverse, field, physical and absurd-scenario pass over the frozen suite, as far as this project's evidence supports. It never rewrites the suite: new cases get `CH-*` ids, seeds are inspiration dispositioned honestly, normative-looking discoveries are advisory `canonical_gap_candidate`s, and `STARTED → SUBMITTED → FINALIZED` is one-way. Entry point `scripts/workflow.py chaos --run <run>`. Read [entrypoints/chaos.md](entrypoints/chaos.md) before running it.

## /ftd-azure — local Azure DevOps input

`/ftd-azure --run <run> --output json` converts validated FTD state into local JSON under `output/azure/` (`azure-export-package.json`, `azure-preview.json`; keys `canonical:TC-001` and `chaos:<id>:CH-001`; one work item per case with several placements). It never contacts Azure DevOps. Details: [entrypoints/azure.md](entrypoints/azure.md).

## /ftd-azure-publish — guarded remote publication (explicit only)

The only command that can write to Azure DevOps. Run it only when the user explicitly asks to publish — never because of `/ftd-azure`, vague "convert/generate/prepare Azure" wording or available credentials. `--prepare` is read-only against an exactly named organization, project and Test Plan; show the preview (counts, suites, placements, `DELETE operations 0`); `--apply` writes only after the user types `PUBLISH <project> / <plan> #<digest>` (the previewed plan's digest, as prepare prints it) (or passes `--approved` non-interactively). No deletes, no overwrite of unmanaged or remotely changed Test Cases; a new Test Plan, Tests/Tested By links and suite renames only with their explicit flags; credentials are runtime-only. Read [entrypoints/azure-publish.md](entrypoints/azure-publish.md) before running it.

## /ftd --adr — incremental suite maintenance (`ftd-adr`)

Generate the suite once with `/ftd-gen`; when ADRs, approved decisions, QA reviews or other change material arrive, run `/ftd --adr <file|folder>` (alias `/ftd-adr`; natural language passes `resolved_intent="ftd-adr"`). It updates the suite through an immutable overlay **without regenerating it and without rereading the original sources**; the baseline is `--run`, else the current validated run plus its latest finalized ADR round. Drive it with `scripts/workflow.py adr` (`start` → `submit-analysis` → `submit-procedures` → `finalize`). Read [entrypoints/adr.md](entrypoints/adr.md) first: it holds the payload fields and rules.

- Only an APPROVED behavior decision may UPDATE, CREATE or SUPERSEDE a Test Case; drafts and notes become Questions, Findings or REVIEW_ONLY. Unaffected Test Cases are never rewritten and the parent run is never modified.
- Suite maintenance is typed and never a behavior change: an approved `MAINTAINS_TEST_SUITE` decision backs `CORRECT` (a defective procedure or oracle, readiness, fixture or evidence update, as a patch), `RETRACE` (add or remove a requirement trace, or attach / detach a non-blocking Question or Finding with `associations`, each with its reason) and `CONSOLIDATE` (retire an equivalent duplicate into a survivor, keeping aliases and references). Approval to correct a Test Case is never authority to change product behavior.
- A case keeps the requirements it verifies; a decision's merely related requirements are recorded as context, not coverage. A Question never becomes a normative requirement.
- `/ftd --adr` never contacts Azure; publishing the delta is an explicit `/ftd-azure-publish --prepare --adr <adr-id>` then an approved `--apply`.

## Completion

Finalize produces `output/` (HTML report, JSON, Markdown per Test Case) and a verified manifest. Report honestly: identifier dispositions, gap metrics (`0 gaps` only when every gap dimension is zero), open Questions, Findings, readiness, and `baseline: NOT_APPLIED` unless a benchmark baseline was loaded. Output contract: [output-contract.md](references/output-contract.md). An executor may take the optional local handoff (`python scripts/handoff.py --run <run>`): [execution-handoff.md](references/execution-handoff.md). Gates and metrics: [validation.md](references/validation.md).

For selected legacy or reused test assets, apply the [migration review lenses](references/method.md#existing-plan-and-migration-review-lenses-qe-lessons) within the existing stage and publication contracts.

## Defects of this skill

If FTD itself misbehaves during real use, follow [references/upstream-maintenance.md](references/upstream-maintenance.md). It never authorizes a change upstream by itself: without the user's own authorization, report the finding and offer an issue or pull request.
