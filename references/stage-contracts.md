# Stage contracts

Each model stage is one JSON object submitted with `python scripts/pipeline.py submit --run <run> --stage <stage> --file <payload.json>`. Add `--check` to preflight a batch: the same validation runs, every problem is listed (exit 1), and nothing is recorded — no stage file, no rejection count, no advance. After a refusal or a check, do not resend the whole stage: put only the repaired items in a file and add `--patch`. Items are merged by `key` (or `test` for procedures) into the last refused or checked payload, kept as a draft in `<artifact-root>/.ftd/drafts/<run-id>/`, outside the run; `remove: {field: [ids]}` drops items. The merged payload is validated whole, so a patch is accepted only when the entire stage passes. A refusal lists the items its errors name (`items_named_in_errors`), as a hint only. Unknown top-level or procedure fields are rejected: status, ids, gates, coverage dispositions and readiness are runtime-owned. Keys (`key`) are yours; the runtime assigns `REQ-`, `CLAIM-`, `CP-`, `TC-`, `SCN-`, `Q-`, `FND-` ids. Tests may be referenced by key or, after design, by their `TC-` id. Add `--executed-by <model> [--agents N] [--input-tokens N --output-tokens N]` to record the model that actually ran the stage (the main model too); when the work order carries `model_policy`, follow its rule and report the truth, never the requested name. Give token counts only when the host shows them; never estimate.

Complete worked payloads for six domains live in `benchmarks/domains/*.json` (`stages.design`, `stages.expansion`, `stages.procedures`).

## design

```json
{
  "domain_model": {"actors": [], "entities": [], "states": [], "operations": [], "invariants": [],
                   "permissions": [], "integrations": [], "events": [], "dependencies": [],
                   "observables": [], "failure_surfaces": []},
  "requirements": [{"key": "RF-01", "source_identifier": "RF-01", "source_title": "optional; must equal the authority title",
                    "source_statement": "what the authority requires", "source_refs": [{"source": "path", "reference": "locator"}],
                    "status": "TESTABLE"}],
  "claims": [{"key": "C1", "requirement": "RF-01", "text": "one observable obligation", "identifiers": ["RN-04"],
              "destination": "TEST | QUESTION | NOT_TESTABLE | FINDING", "question": "Q key", "finding": "F key",
              "reason": "for NOT_TESTABLE", "indivisible_contract": "only when the text is one indivisible observation"}],
  "tests": [{"key": "T1", "claims": ["C1"], "title": "", "objective": "", "family": "Scenario Family title",
             "actor": "", "state": "", "trigger": "", "expected": "the oracle", "failure_domain": "",
             "primary_type": "FUNCTIONAL", "priority": "HIGH", "priority_reason": "",
             "indivisible_contract": "required when claims has more than one", "event": "optional business event",
             "related_identifiers": ["RN-02"], "questions": ["Q key"], "findings": ["F key"]}],
  "structure_reviews": [{"identifier": "RF-03", "reason": "why several listed items are one obligation"}],
  "dispositions": [{"identifier": "RN-09", "disposition": "QUESTION_REQUIRED | NOT_TESTABLE_WITH_REASON | SUPERSEDED_BY_AUTHORITY",
                    "reason": "", "question": "Q key", "superseded_by": "RN-10"}],
  "questions": [{"key": "Q1", "question": "", "reason": "", "requirements": ["RF-01"], "tests": ["T1"],
                 "impact": "EXPECTED_RESULT", "blocking": false, "source_refs": []}],
  "findings": [{"key": "F1", "type": "IMPLEMENTATION_DIVERGENCE | SOURCE_CONFLICT | COVERAGE_GAP | INFORMATION",
                "statement": "", "requirements": ["RF-01"], "tests": ["T1"], "source_refs": [{"source": "", "reference": ""}],
                "coverage_disposition": "COVERED_BY_EXISTING_SCENARIO", "questions": ["Q key"]}]
}
```

- `domain_model.actors`, `entities`, `operations` must be non-empty; values come from the sources.
- When the work order has `authority_diagnostics`, settle it before designing: read each listed source and give its obligations a requirement with `source_refs` (an identifier is not needed); for each `identity_to_confirm` entry decide whether it is a rule of its own (cover it) or a summary of the other definition (`SUPERSEDED_BY_AUTHORITY`, naming it). `named_requirements` are stated by name, without a code (OpenSpec): give each one a requirement that cites its line; one under `REMOVED` is no longer required. Each `open_markers` entry (`[NEEDS CLARIFICATION: ...]`) becomes a Question. Identifier coverage counts only what was indexed.
- The requirement's `source_identifier` is added to each of its claims' `identifiers`; add other identifiers a claim satisfies (a business rule exercised by a requirement's claim).
- An identifier is `COVERED_BY_ATOMIC_TC` / `COVERED_BY_MULTIPLE_ATOMIC_TCS` when Acceptance tests exercise its claims; `BLOCKED_EXTERNAL_DEPENDENCY` is derived when all of those tests are blocked by an unavailable dependency. Explicit dispositions are only for identifiers that no test exercises.
- `related_identifiers` keeps every authoritative relationship visible: the test's `requirement_refs`/`source_identifiers` are its claims' identifiers plus these (each must exist in authority). The HTML card shows them as chips.
- Over-compression guard: the runtime counts each identifier's structural items (bullets, substantive sentences). An identifier with two or more items and a single claim needs a `structure_reviews` reason (≥ 5 words), or more claims.
- Rejected: compound claim text without `indivisible_contract`, tests over several claims without it, `NOT_TESTABLE` because implementation is missing, altered titles, identifiers absent from authority, text in another language than the run locale.
- A Finding's `coverage_disposition` defaults to `QUESTION`; a `QUESTION` Finding must name in `questions` the real Question(s) that ask what must be resolved (a Design Question, or in Expansion a Design or Expansion Question). One Question may serve several Findings about the same policy; unknown keys are rejected. The canonical Finding carries them as `question_refs`.
- Question `impact`: `EXECUTION_DETAIL, TEST_DATA, ACTOR_PERMISSION, EXPECTED_RESULT, ENVIRONMENT, SCOPE, IMPLEMENTATION_LOCATION, REQUIREMENT_AMBIGUITY`.
- `primary_type`: `FUNCTIONAL, NEGATIVE, BOUNDARY, SECURITY, AUTHORIZATION, PERFORMANCE, RESILIENCE, RECOVERY, CONCURRENCY, RACE_CONDITION, IDEMPOTENCY, INTEGRATION, CONTRACT, DATA_INTEGRITY, AUDIT, STATE_TRANSITION, E2E, FIELD, HARDWARE_INTEGRATION, CHAOS, EXPLORATORY`.

## expansion

```json
{
  "dimensions": [{
    "dimension": "OPERATOR_ERROR",
    "summary": "how this dimension was evaluated across every family",
    "candidates": [{
      "key": "O1", "description": "", "pattern": "WRONG_RESOURCE", "surface": "NETWORK", "use_case": "CU-01",
      "disposition": "MATERIALIZED | ALREADY_COVERED | QUESTION_REQUIRED | NOT_APPLICABLE",
      "test": {"key": "D1", "basis": "DERIVED | CHARACTERIZATION | EXPLORATORY", "anchors": ["C4"],
               "oracle_source": {"source": "", "reference": ""}, "questions": [], "findings": [],
               "...": "same intent fields as a design test"},
      "covered_by": ["T4"], "intent": {"actor": "", "state": "", "trigger": "", "failure_domain": "", "expected": ""},
      "question": "Q key", "reason": "", "shared_policy": "when one Question answers several surfaces"
    }],
    "patterns_reviewed": [{"items": ["WRONG_RESOURCE"], "status": "CANDIDATES"},
                          {"items": ["ABANDONED_OPERATION"], "status": "NOT_APPLICABLE", "reason": ""}],
    "surfaces_reviewed": "only on CHAOS, same shape, over the failure surfaces"
  }],
  "test_assets": [{"asset": "path::test_name", "disposition": "ALREADY_COVERED_BY | PROMOTE_DERIVED | PROMOTE_CHARACTERIZATION | QUESTION_REQUIRED | TECHNICAL_ONLY | DUPLICATE | OUT_OF_SCOPE_WITH_REASON",
                   "intent": {"actor": "", "state": "", "trigger": "", "failure_domain": "", "expected": ""},
                   "grounding": ["optional excerpts quoted verbatim from the test file"],
                   "covered_by": ["T1"], "test": {}, "dimension": "for promotions", "question": "", "duplicate_of": "", "reason": ""}],
  "guidance_dispositions": [{"item": "instructions.md#guidance-001", "disposition": "MATERIALIZED | ALREADY_COVERED | USED_FOR_ORDERING | QUESTION_REQUIRED | NOT_APPLICABLE_WITH_REASON",
                             "tests": ["T1"], "question": "", "reason": ""}],
  "questions": [], "findings": []
}
```

- Instructions guidance is accounted for, never obeyed as authority: when the run has an instructions file, every guidance and seed item (listed with its anchor in `user_guidance.items`) gets exactly one disposition. `MATERIALIZED`/`ALREADY_COVERED` name the tests that exercise it, `QUESTION_REQUIRED` names a known Question, `USED_FOR_ORDERING`/`NOT_APPLICABLE_WITH_REASON` give a reason. The runtime checks the accounting only; a summary saying an idea "was explored" is not an answer. Dispositions are published in the index (`guidance_dispositions`, with TC ids).
- All 17 dimensions appear once. `OPERATOR_ERROR` carries `patterns_reviewed` covering every operator pattern; `CHAOS` carries `surfaces_reviewed` covering every failure surface. `CANDIDATES` items must have at least one candidate (in any dimension) carrying that `pattern`/`surface`.
- `DERIVED` needs `oracle_source` in Functional Authority; `CHARACTERIZATION` in implementation evidence or a test asset; `EXPLORATORY` links a Question. Every non-E2E test anchors to design claims with destination `TEST`.
- `ALREADY_COVERED` needs the candidate intent. Alignment against the target test is checked (actor/state/trigger containment ≥ 0.34, failure domain Jaccard ≥ 0.4, expected Jaccard ≥ 0.34) and the scores are kept for audit. When the scenario fields align and only the expected result misses its threshold, `coverage_alignment` may name both outcomes and explain how the covering test observes the candidate's. This also applies to an `ALREADY_COVERED_BY` test asset. The statement is kept on the candidate and reported as `COVERAGE_ALIGNED_BY_AGENT` for review. The lexical contradiction check still applies.
- Coverage is semantic, not lexical: an expected result worded like the target's (Jaccard ≥ 0.8) but with opposite polarity (`not`/`no`/`never`/`without`, `não`/`nunca`/`sem`, `no`/`nunca`/`sin`...) is the opposite observation and is misaligned (`expected_polarity`); an intent identical to the target's (4 of 5 fields) is rejected as copied; the description must relate to the target (containment ≥ 0.25); candidates in adversarial dimensions (`NEGATIVE`, `BOUNDARY`, `OPERATOR_ERROR`, `MISUSE`, `CONCURRENCY`, `RACE_CONDITION`, `IDEMPOTENCY`, `INTEGRATION`, `RECOVERY`, `CHAOS`, `SECURITY`, `AUTHORIZATION`) or carrying a pattern/surface cannot be covered only by happy-path Acceptance tests (primary type `FUNCTIONAL`, `FIELD` or `PERFORMANCE`). Test assets that converge on the same target must share its failure domain or expected result (Jaccard ≥ 0.4).
- Failure surfaces are not collapsed: several surfaces resolved by one Question need `shared_policy` (≥ 5 words) naming the single decision they share.
- E2E: `dimension: "E2E"` candidates. A `MATERIALIZED` journey's test has `stages: [{"name", "test", "trigger", "observation"}]` over at least two distinct atomic tests; each stage's observation must match the composed test's expected result. Every `USE_CASE` identifier needs an E2E candidate with `use_case`; `ALREADY_COVERED` journeys list at least two atomic tests and a reason.
- A test asset's intent (`ALREADY_COVERED_BY`, `PROMOTE_DERIVED`, `PROMOTE_CHARACTERIZATION`) is read from that existing test, never from the Test Case it is compared to: its trigger, failure domain and expected result must restate at least half of what the test's own name, docstring or quoted `grounding` excerpts say. Excerpts must occur verbatim in the test file; a test with a terse name and no docstring needs them.
- Every discovered test asset (listed in the work order) needs exactly one disposition. Test assets come from explicit `TEST_ASSET` selections and from conventional test files found inside `IMPLEMENTATION_EVIDENCE` selections (by ecosystem naming: `test_*.py`, `*_test.go`, `*.spec.ts`, `*Test.java`, `*_spec.rb`, `*.feature`, files below `tests/`, `__tests__/`, `spec/`...). The file keeps its role — `source_role` records it — and existing tests are never authority.

## reading (before design)

When `start` plans reader tasks (`next_stage: reading`), every `PLANNED` source needs one reader result. Submit results with `pipeline.py reading-submit --run <run> --file <result.json>` (repeatable; one result or `{"results": [...]}` per file).

```json
{"source_key": "<from reading_tasks>", "path": "docs/spec.md", "content_digest": "<from reading_tasks>",
 "status": "CATALOGED", "reader": {"role": "LIGHTWEIGHT_SOURCE_READER", "model": "<the model that actually ran>"},
 "catalog": {"headings": [], "identifiers": [{"identifier": "REQ-1", "title": "..."}], "actors": [], "entities": [],
             "states": [], "operations": [], "integrations": [], "config_facts": [], "candidate_rules": [], "flows": [],
             "test_assets": [], "excerpts": [{"line_start": 10, "line_end": 14, "text": "..."}],
             "references": [{"target": "other/selected/path"}], "ambiguities": []}}
```

- Reader failures are `"status": "FAILED"` with an `error`. A source is never silently omitted.
- Native-first (reading policy `native-first/1`): read the original (`path`; each task carries `format`, `snapshot_kind` — `FULL_TEXT`, `TEXT_LAYER`, `TRANSCRIPTION` or `NONE` — `native_reading`, `extracted_layer`, `page_count` when known and `transcription_required` for authority with no runtime text). PDFs, images (`.png .jpg .jpeg .gif .webp`) and office documents (`.docx .xlsx .pptx .odt .ods .odp .doc .xls .ppt`) are always planned for a reader; other binaries stay `UNSUPPORTED`.
- Every file result of a plan with `reading_policy` carries a declaration (a FAILED result may omit it):
  `"reading": {"method": "native" | "native_vision" | "extracted_text", "completeness": "COMPLETE" | "PARTIAL", "inspected": ["page 1"], "limitations": [], "tool": "...", "page_count": 3, "transcription": "..."}`.
  Refused: a missing, empty or malformed declaration; unknown fields; `extracted_text` for a file with no runtime text; `COMPLETE` from a text layer or transcription alone (a PDF text layer also needs `limitations`); `PARTIAL` without `limitations`; `INSPECTED` without `inspected`; a `page_count` that differs from the original's; a `transcription` for a file that has runtime text, from `extracted_text`, or on a FAILED result; authority marked `transcription_required` without a transcription. A selector-level `reading` is the default only for full-text files; each PDF, image or document needs its own.
- `visual_facts` (catalog section): `{"file", "locator", "kind": table|figure|diagram|chart|image|scan|caption|footnote|form|other, "text", "page"}` — content only a picture, table or drawn diagram of a native-format file shows; `page` must exist. Excerpts may also carry `page`. Visual facts are agent-attested, never runtime-verified; text-layer excerpts keep their mechanically checked line ranges.
- `reader.role` is `LIGHTWEIGHT_SOURCE_READER`, or `MAIN_MODEL` for a file the main model read itself; in a SEQUENTIAL run it must be `MAIN_MODEL`.
- The digest must match. The role is fixed. Excerpt lines must exist in the snapshot.
- Any of `claims`, `tests`, `test_cases`, `oracles`, `findings`, `questions`, `requirements`, `coverage`, `dispositions`, `authority`, `role_override` or `completeness` is rejected: those decisions belong to the main model.
- A submission is all-or-nothing.
- `pipeline.py reading-reconcile --run <run>` then consolidates everything. It preserves conflicting statements with no vote and moves the run to `design`. It refuses, writing nothing, while functional authority has no readable text (no transcription, or its reader FAILED). A native transcription becomes the run snapshot (`TRANSCRIBED`, `transcription_origin: NATIVE_READING`, its digest); authority is re-indexed over it and a provisional locale is re-inferred. The reconciliation lists `reading_status` per file (`COMPLETE`, `PARTIAL`, `LEGACY_UNASSESSED`, `MAIN_MODEL_FULL_TEXT`, `FAILED`, `UNSUPPORTED`, `EMPTY`), `authority_visual_facts` (`VF-001`...), `partial_authority_readings` and `native_transcriptions`.
- Cached catalogs are reused only under the same reading policy, digest, role and user transcription, with a valid declaration. A catalog cached before the policy is reused only for a full-text file and reported `LEGACY_UNASSESSED`; a PDF, image or document is read again. Byte-identical content under another path, with the same role and format, shares one reading (`same_content_as`) and never a failed one.
- Design: when the reconciliation lists `authority_visual_facts`, the design payload gives each exactly one `visual_fact_dispositions` entry: `{"fact": "VF-001", "disposition": "REQUIREMENT", "requirements": ["<key>"]}` (a requirement whose `source_refs` cite the fact's file), `COVERED_BY_TEXT` (requirements + reason), `NOT_NORMATIVE` (reason) or `QUESTION_REQUIRED` (question). An identifier printed only inside such a fact may be named as `source_identifier`.
- Canonical sources gain an optional `reading` (`status`, `method`, `completeness`, `limitations`, `reader_role`); a partially read authority source adds `partially_read_authority_sources` to `gap_metrics`, so the suite never reports `0 gaps` over it.
- The reusable file catalog (`.ftd/catalog-cache/`) of each file also receives the selector-level facts that cite it, so a later run reusing file catalogs loses nothing a reader reported.
- A selector catalog is an index over its files: a fact restated by a file result and the selector-level result appears once, with its file provenance (`duplicate_catalog_items_removed` in the telemetry). Distinct statements are never merged.
- `identifier_conflicts` lists only official identifiers (from the authority index) that two different defining sources (authority or technical context) state in disagreeing ways; one statement containing the other agrees. Implementation and test mentions are kept separately as `identifier_references`, and identifiers outside the authority universe never enter the conflict list.

Resuming a run id (`start` again with the same `--run-id`) is allowed only when the run still means the same thing. `run.json` records a `selection_fingerprint` over the corpus (path + digest), each file's role, the selector structure (path, role, order, owned files), the semantic part of the normalized request (guidance, seeds, source order) and the requested locale; output formats, output directory, diagnostics and reading preferences are excluded. A change invalidates the run with explicit reasons (`SOURCE_HASH_CHANGED`, `SOURCE_ROLE_CHANGED`, `SELECTOR_STRUCTURE_CHANGED`, `REQUEST_CHANGED`, `LOCALE_CHANGED`) and plans it again, reusing every compatible file catalog; a `VALIDATED` or `SUPERSEDED` run is refused instead — start a new run id. On a valid resume the current reading preferences (strategy, worker model, concurrency) win over the stored plan and are recorded in its history with their provenance (`EXPLICIT`, `INSTRUCTIONS`, `DEFAULT`); switching to or from `SEQUENTIAL` while reading is refused. A plan migrated from contract 1 carries the current `contract_version`, keeping the initial one in its history.

## procedures

```json
{"procedures": [{
  "test": "TC-001",
  "preconditions": ["real starting context"],
  "test_data": [{"name": "ENTITY_ACTIVE_A", "description": "entity in state Active owned by ACCOUNT_A"}],
  "steps": [{"action": "", "expected_result": ""}],
  "postconditions": [], "cleanup": [], "notes": [],
  "oracle_step": 2,
  "single_step_reason": "required when there is one step",
  "unknowns": [{"kind": "MISSING_FIXTURE", "detail": "", "question": "Q key"}],
  "evidence_refs": [{"source": "selected path", "reference": "section, function or screen"}],
  "execution_variants": [{"kind": "PHYSICAL_DEVICE | SIMULATED_DEVICE | MANUAL_FIELD", "description": "how that run differs, naming the resource", "evidence_refs": [{"source": "", "reference": ""}], "oracle": {"judgment": "SAME | VARIANT_SPECIFIC | INFORMATIONAL | BLOCKED"}}],
  "request_contract": {"method": "", "endpoint": "", "parameters": [], "body": "", "fixture_pool": "",
                       "varies": [], "measurements": []},
  "automation": {"suitability": "HIGH | MEDIUM | LOW | MANUAL_ONLY",
                 "layer": "UI | API | SERVICE | INTEGRATION | HARDWARE | MIXED",
                 "tool_hint": "PLAYWRIGHT | API_TEST | TESTSPRITE | PYTEST | OTHER | NONE"}
}]}
```

- One procedure per Test Case. The `oracle_step` (default last) must observe the designed `expected`. When a concrete observation proves the oracle in other words and misses the containment threshold of 0.4, use `oracle_alignment` to name both sides and explain the connection. The statement is kept and reported as `ORACLE_ALIGNED_BY_AGENT` for review. At symmetric overlap ≥ 0.8, a single unquoted negation marker on one side and zero on the other trigger a refusal. Multiple markers and the scope of negation need semantic review. A `MISSING_ORACLE` unknown allows an empty expected result and must link the Question that asks for it.
- Optional `claim_steps` (`{"C1": 2, "C2": 4}`, claim keys or ids): the step that actually observes each claim of the case; unmapped claims are credited to the oracle step. Only the claim and the step range are checked — which step observes what is your judgement.
- Optional `restoration`: `READ_ONLY` (changes nothing; no cleanup), `SELF_CLEANING` (the cleanup undoes the case's own changes), `REQUIRES_FIXTURE_RESET`, `ISOLATED_DATABASE` or `EXTERNAL_STATE` (a shared reset or outside state). Without it, cleanup reads as self-cleaning as before, and a cleanup that resets shared fixtures, a database or outside state is warned about. A `READ_ONLY` case whose steps observe a log, audit or history entry being written is warned about (`READ_ONLY_WITH_TRACE`): a refused change can still leave a trace.
- Derived fields: `status` READY / NEEDS_REVIEW / BLOCKED_EXTERNAL_DEPENDENCY / EXPLORATORY, `automation_readiness` READY / NEEDS_FIXTURE / NEEDS_SELECTOR / NEEDS_ENVIRONMENT / NEEDS_POLICY / BLOCKED_EXTERNAL_DEPENDENCY / NOT_APPLICABLE, `automation_candidate = suitability in {HIGH, MEDIUM}`. A blocking Question linked to the test also prevents READY.
- Steps follow the one-procedure-for-humans-and-automation contract in [method.md](method.md): who, where, what, target, data and expected when the evidence supports them. A whole step as vague as "access the system", "perform the operation", "validate it", "check if it worked", "continue the flow" or "do everything required", or an expected result like "it works", is rejected.
- Self-contained: at execution time a tester or an automation agent reads only the Test Case. Preconditions and test data state the resources, their properties and relationships and the starting state; steps say what evidence to collect; postconditions and cleanup say what state results and how to make the environment reusable, when evidence supports it.
- A step that changes the environment or suppresses a signal to create the test condition (restart or stop a service, cut a connection, power off or shield a device, keep a tag or label from being read) must be supported by evidence — an `evidence_ref` whose `supports` lists the step number (`"supports": [1]`; kept in the stage record, not in the public Test Case) — or the procedure keeps the scenario and declares `UNKNOWN_SETUP_PATH` / `MISSING_EXECUTION_SURFACE`, which makes it NEEDS_REVIEW. The technique is never invented.
- An expected result may assert a load, latency or capacity threshold (`under 200 ms`, `at least 50 requests/s`, `20 concurrent users`) only when the designed Test Case states that number. Without an SLA, the procedure characterizes: a declared, progressively increasing load (experiment configuration in the action or test data), recording rate, throughput, latency, errors/timeouts, lost or duplicated operations and integrity failures up to the observed saturation point, and links the Question that asks for the threshold.
- Chained vague clauses ("access the system and perform the operation") are rejected like a single vague step.
- Low-information output is rejected: an expected result made only of talk about "a result", "the affected resource", "the expected behavior" (no specific state, message, record, counter, outcome, literal or fixture); truncated or unbalanced prose (a trailing connector or ellipsis, unmatched brackets or quotes); an oracle step that drops a message, number or code the designed oracle states exactly (fixture names may be renamed); and one oracle wording shared by three or more procedures designed for different oracles.
- A step performed as a fixture actor ("As USER_A, …") needs that actor's starting context — an open session, a configured credential or client, a device in hand — in a precondition or an earlier step.
- A load, concurrency or race experiment on the `API`/`INTEGRATION` layer whose steps name a request (an HTTP method or a resource path) carries `request_contract`: method, endpoint, parameters, body, fixture pool, what varies between requests and what is measured. It describes the request, not a tool invocation, and its measurements assert no threshold the design does not state; fixtures it names are described in `test_data`.
- `execution_variants` (optional) records other ways to run the same case, for example through a real device instead of a simulated call; the case joins that execution view without being cloned. A variant cites `evidence_refs` showing the case can run that way and names the concrete resource it runs through — a fixture described in `test_data` that the case's own preconditions or steps already use. A device used only by neighbouring scenarios does not make a case physical. An optional `oracle` says how the variant is judged (PM-38). `SAME` means the case's expected results judge it, which is also the default when there is no `oracle`. `VARIANT_SPECIFIC` gives `expected` (what this variant must show) and `fails_when` (the observed divergence that fails it). `INFORMATIONAL` gives the `reason` its observation is recorded but not judged. `BLOCKED` names the `question` that blocks judging it, and the case must cite that Question in an unknown. Use it when an open question affects only one variant, so the other variants stay judgeable. Never write an outcome (`result`, `outcome`, `verdict`…) in the design: whoever runs the case records it. Reports, the Azure description and the opt-in setup step show the judgment.
- The published case derives `state_contract` from `cleanup`: `SELF_CLEANING`, or `REQUIRES_FIXTURE_RESET` when the harness must reset the described fixtures.
- An expected result states what becomes observable; one that only says the action happened ("the request is sent", "the response is received", "the submission is processed") is rejected, and so is one offering alternative outcomes ("the record is shown or access is denied") — declare the unresolved policy instead.
- Every semantic fixture used in preconditions, steps, postconditions or cleanup (UPPER_SNAKE names such as `USER_OWNER_A`) is described in `test_data`. Codes and constants the selected sources themselves use (for example an error code) are vocabulary, not fixtures.
- A `test_data` row may add, from the sources, what a person needs to use the fixture: `entity` (the kind of existing record, actor or device to find), `eligibility` (conditions it must satisfy), `how_to_obtain` (where and how to find or prepare one; never a credential or personal data) and `differs_from` (`[{name, difference}]`, naming another fixture of the same case). When the profile's modality says people run the suite (`MANUAL`, `ASSISTED`, `MIXED`): every fixture states `how_to_obtain`; a fixture with an `entity` states its `eligibility`; and fixtures of one entity state how they differ. A fixture no source lets the agent describe is declared as a `MISSING_FIXTURE` unknown naming it. The name stays the contract that automation and the FTE use. Reports, the handoff and the Azure description and setup step show the details; a row without them renders as before. In the human views, a step that names a detailed fixture by its exact declared name also shows that fixture's meaning beside it, so write the fixture name in the step exactly as declared.
- Manipulation phrased object-first ("with the label covered", "with the connection disconnected") counts as a controlled condition too.
- Grounding: each procedure cites `evidence_refs` inside the selected scope, or declares `MISSING_EXECUTION_SURFACE` / `UNKNOWN_SETUP_PATH`. A generic authentication step is rejected unless the test is about authentication. Procedures run on frozen identities: identity, oracle and composition fields are rejected.
- **Semantic execution plan (optional):** Add `execution_plan: {phases, dependencies}` alongside `procedures`. Each phase has a `name`, ordered `cases` (test keys or stable IDs) and optional `parallel` (default false). Include each Test Case once. Place end-to-end journeys according to what they need from the environment. Mark a phase parallel only when its setup and resources allow concurrent execution. A dependency has `before`, `after`, `reason` and `evidence: {source, reference}` from the selected sources. Add an edge for a documented state or data dependency. Keep setup independently executable and use the case's preconditions and restoration contract. A result from an earlier case carries no setup authority. Edges must agree with the phase sequence and cannot join cases in the same parallel phase. The plan controls presentation order in `execution-plan.md`.
- **Variant matrices (optional):** Add `variant_matrices: [{name, axes, rows}]` alongside `procedures`. Each named axis occupies one position in the row's `values` list. Each row also has `cases` (test keys or stable IDs) and `evidence: {source, reference}` for the exact combination. Enter each supported combination explicitly. Include documented invalid-input attempts through Test Cases that assert their rejection. Cases keep their own expected results and diagnostic boundaries. The index and execution-plan Markdown list the supplied combinations and case links. The execution handoff carries `variant_matrices`, and each linked case carries its `variant_rows` (matrix, axes, values, evidence, `judged_with`). The Azure description of a canonical case lists its rows under "Variant matrix rows". Rows are copied as declared and never expanded. Azure Test Parameters are not used, because a row is judged by its own canonical cases rather than by substituting a value into one case.
- Diagnostics: `procedures_generated`, `procedures_with_evidence_refs`, `procedures_requiring_additional_evidence`, `targeted_source_lookups`, `procedure_generation_seconds`, `average_procedure_generation_seconds`, `runtime_source_rereads` (always 0: sources are read once at start and only digest-checked later), `repeated_step_template_ratio` (a warning above 0.5).
- Rejected: generic preconditions, placeholders (`<...>`, `TBD`), abstract actions ("execute the described flow"), unobservable results ("works as expected"), hidden variants ("valid and invalid", "repeat for each"), a one-step case without reason or that compresses several actions.
