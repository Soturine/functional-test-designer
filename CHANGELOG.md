# Changelog

## 2.9.0 - release candidate (date set on the owner's approval)

Post-v2.8.0 maintenance and publication hardening (PR #8). Release notes: [docs/v2.9.0/release-notes.md](docs/v2.9.0/release-notes.md); migration: [docs/migrations/v2.9.0.md](docs/migrations/v2.9.0.md). Tracked item by item in [docs/history/post-v2.8-maintenance-publication-hardening.md](docs/history/post-v2.8-maintenance-publication-hardening.md).

- **Adaptive generation agents (O/P/Q):** `scripts/agent_plan.py` writes a bounded, explained plan for the agents that generate the pending stage: CENTRAL design and expansion, one reader per selector, and PARALLEL procedures by Scenario Family, with per-area requested models. Concurrency is the smallest declared bound: host limit, user cap, limited allowance, or local-model slots. A local model that does not fit is BLOCKED, with no cloud fallback. Workers preflight only their batch (`submit --check --batch`); the central agent submits the merged stage. This is separate from the Test Cases' execution plan.
- **Optional distributions (DGF-05, DGF-09):** `scripts/build_dist.py runtime` writes a reproducible runtime-only archive (skill, scripts, contracts, wrappers and the worked domain packs; no screenshots, history, examples or unit tests; about 0.5 MB zipped) with a SHA-256 manifest. `scripts/build_dist.py plugin` writes an optional Claude Code plugin `ftd` with a local marketplace: the same skill byte for byte, and commands namespaced as `/ftd:gen`, `/ftd:check` and so on, generated from the `/ftd-*` wrappers. The full repository and the traditional install are unchanged.
- **Retry or abandon an ADR round (PM-18):** `adr.py reopen --to procedures|analysis --reason ...` fixes an unfinalized round in place after a refused late gate. The refused attempt is archived with digests and listed in the finalized manifest, never reused as evidence. `adr.py abandon` stops an open round for good without moving the current pointer. Finalized rounds stay immutable.
- **Compare parallel ADR lineages (PM-20):** `scripts/adr_compare.py --local <adr> --remote <adr>` reports, from the common ancestor, which cases each side changed. It proposes only mechanical reconciliations (one side changed it, or both made the same change). Divergent changes, duplicate IDs, contradictory decisions and Questions resolved on one side only are left for a person. It is read-only and never merges.
- **Read-only environment check (DGF-01/05):** `scripts/doctor.py [--project <dir>]` reports the interpreter that actually runs, its version (3.11+), venv isolation, a Microsoft Store alias, required and optional packages, path quirks, and missing or outdated `/ftd-*` wrappers. It never installs, upgrades or copies anything. The READMEs show an isolated Windows PowerShell install.
- **Variant matrices reach the FTE and Azure (T04):** the execution handoff carries the declared matrices, and each linked case carries its rows (`variant_rows`, with the other cases that judge the same row). The Azure description of a canonical case lists them, and ADR delta and effective packages keep them, so a round no longer drops the section from a case's description. Rows are never expanded into combinations, and runs without matrices are unchanged.
- **Execution plan in the FTE handoff (PM-33):** when the run declares an execution plan, the handoff carries it and each case gets its `execution_order`: phase (a recommended order), parallel flag and mandatory predecessors (declared, evidenced dependencies). After ADR rounds a created case is listed as `unplanned` with no invented position, and a predecessor that is no longer active is named under `retired_predecessors`.
- **Derived runs for a profile change (T09):** `--derive-from <validated run>` starts a run with another profile and reuses the earlier run's stages before the first one the change affects (granularity reaches design, design scope reaches expansion, modality reaches procedures). They are validated again and keep their IDs. The lineage is recorded, the source run is never modified, and only a profile change can be derived.
- **Variant-specific conditional oracles (PM-38):** an execution variant may say how it is judged: the case's own oracle, its own expected result plus the divergence that fails it, recorded without judgment, or blocked by a Question the case cites. That Question is shown with its text when available. Reports, the Azure description and the `--setup-step` runner step show it. A variant without an oracle is unchanged, and the design can never record an outcome.
- **Readable Azure metadata (PM-37, opt-in):** `--prepare --wrapped-metadata` writes the FTD and ADR metadata JSON one key per line. The data is identical for every reader, read-back verifies, and the default bytes are unchanged.
- **Versioned coverage obligations (PM-15):** a decision that changes or supersedes an earlier ADR decision versions the coverage points that decision created. The old statement is kept, the current wording and migrated or pending witnesses are recorded, and a point still witnessed under the old rule is reported (`OBLIGATION_NOT_MIGRATED`, `effective_unmigrated_points`) instead of being credited as current coverage.
- **Audited Question and Finding links (PM-16):** an ADR UPDATE, CORRECT or RETRACE can attach or detach a Question or Finding, with a reason (`associations`). A detach leaves the Question open and its disposition unchanged. The case's refs and the Question's or Finding's `related_test_cases` change together, and the case history records the change. A resolved Question cannot be attached, and a blocking one needs UPDATE or CORRECT.
- **Typed ADR patches (PM-21):** a procedure patch may also `append` items and `remove` them on purpose. Replacing preconditions, test data, cleanup, unknowns, evidence or variants can no longer drop an earlier item silently: the submission names what would be lost. `--check` previews each patch's additions, removals, changes, dropped step mappings, oracle step move and composing E2E cases, and the round records that report. Complete procedures keep full replacement. *Migration:* a patch that meant to drop items lists them in `remove`.
- **Azure description in the run language (PM-27, opt-in):** `/ftd-azure --localized-context` (and `--prepare --adr --localized-context`) writes the description headings and fixed phrases in Portuguese or Spanish when that is the run's language. Values, IDs, status prefixes and the FTD metadata block are unchanged; off by default. ADR analysis also lists parent snapshot paths without reading their text.
- **Generation profiles (front T, slice 1):** `--profile` / `--granularity` / `--modality` on `ftd-gen` and the same keys in the instructions file. `BALANCED` and `CONSOLIDATED` let the design agent write a consolidated Test Case directly, with one check per claim (own failure domain, expected result and step), so coverage, oracles and traceability stay per claim. The default output is unchanged (regression firewall). Azure publication of consolidated cases needs `--publish-consolidated` (fake-provider qualified, live NOT_RUN). An ADR update keeps a case's checks only where its claims are still exercised, and withdraws the consolidation when fewer than two remain.
- **Hybrid and risk-focused profiles (front T, slice 2):** `--profile hybrid` (`BALANCED` + `MIXED`) and `--profile risk-focused` / `--design-scope RISK_FOCUSED`. Under `RISK_FOCUSED` only, an expansion candidate may be `OUT_OF_SCOPE` with a reason of five words or more; the run lists every exclusion in the index (`scope_exclusions`) and in a scope banner in the catalog and the HTML report; a `FULL` run refuses it. Fixed before release: a profile given only as a preset or as one axis was stored half-specified (a preset-only request silently ran as the default, and a `design_scope`-only request failed in the design guidance); `start_run` now completes and validates it. The index schema also did not accept `RISK_FOCUSED`, so such a run could not finalize. The host's normalization prompt now lists the presets and values from `profiles.py`, not a hand-written copy.
- **Optional configuration panel (T12):** `scripts/panel.py` writes one offline HTML page to choose a profile and an execution selection, with the effective value of each axis, what decided it, the design agent's rules, and a command or an instructions line to copy. The page holds no logic of its own: every combination is computed by `profiles.py`, and a test sends each copied line through the real CLI and instructions paths to the same profile.
- **Execution selection (front T):** `handoff.py --execution-selection full|critical|smoke|impacted [--declaration]` writes a separate handoff with only the selected cases and an inventory of every excluded case and why. `critical` comes from the agent-authored priority, `impacted` from a finalized ADR round's history, `smoke` from the agent's declared membership. The full handoff and the canonical suite are unchanged.
- **Model per stage and attribution (DGF-07/10):** `--stage-model STAGE=MODEL` (or `stage_models` in the instructions file) puts a requested model in that stage's work order; `submit --executed-by MODEL [--agents N]` records what actually ran, and the run metrics show requested and executed models side by side. FTD never picks, downgrades or escalates a model, and default runs are unchanged.
- **Pre-apply snapshot (PM-11):** before its first write, apply keeps the prior revision and fields of every Work Item it rewrites, and the placements it adds, in `publication-snapshot-<digest>.json`; it stops with `SNAPSHOT_FAILED` if the snapshot cannot be saved.
- **Approval bound to the exact plan (PM-03):** prepare seals the plan with the digest of everything it would do, and the typed approval is now `PUBLISH <project> / <plan> #<digest>`. Apply, verify and recover refuse a plan edited after prepare (`PLAN_CHANGED`) or one prepared by an older FTD (`PLAN_UNBOUND`); prepare again. The preview lists, for each UPDATE, the managed fields and the steps it rewrites.
- **ADR publication parity (PM-06):** `--link-requirements`, `--rename-suites` and `--rebase-unmanaged` now act on `--adr` selections instead of being silently dropped. Requirement links use only the mapping of the current `/ftd-azure` package and are bound to the plan digest. Prepare-only flags given to `--apply`/`--verify` are refused.
- **Applied is not verified (PM-31):** Verify records each case's read-back outcome in the local mapping. A later Prepare proposes an approval-gated repair instead of UNCHANGED when the same revision failed read-back. `--strict` gives each outcome its own exit status (default unchanged: 0/1); every result carries `strict_exit_code`.
- **Representation-aware read-back (PM-29):** Verify compares Steps and Description by their canonical structure (every tag and attribute, `<pre>` whitespace, every XML child and the `isformatted` flag) and by rendered text. Known-safe provider re-serialization is `representation_only`, a changed visible text is `MISMATCH`, and the same text with another structure (a changed link target, an added image, a hidden paragraph, merged cells, an extra step child) is `UNVERIFIABLE`, as is unreadable or hostile input, never verified. A read-back that stays `UNVERIFIABLE` makes the next Prepare a `VERIFY_UNVERIFIABLE` conflict, never a rewrite; differences carry raw-value hashes. The previous raw equality is kept for every other field. The three-way diagnosis uses it too: each write also stores a versioned `structure_hashes` base, so a provider re-serialization after an unrelated revision is listed as `representation_only` instead of a managed edit (`--rebase-unmanaged` then accepts it without writing); mappings without that base keep the raw comparison. Adoption (PM-01) does not use it yet.
- **Step text shows as written (ledger S.4):** step text sits in `isformatted="true"` strings that the runner renders as HTML, but it was escaped only once (for XML), so `<b>` or a literal `&amp;` rendered differently from the source. It is now escaped for HTML, then XML. Text without `&`, `<` or `>` is byte-identical, so only cases with such text change: Prepare proposes one UPDATE each, labeled `STEP_TEXT_ESCAPING` and counted in the preview. The frozen regression baseline is unchanged (no pack has such text).
- **Interrupted apply recovery (PM-39/40):** the local state is replaced atomically with an fsync, a unique temporary file and a bounded retry for transient Windows sharing/lock violations only; one writer at a time (`azure-devops.lock`, never taken over); a save failure after a remote write stops with `STATE_PERSIST_FAILED`; the new `--recover <plan>` previews which journaled writes are proven complete (revision and read-back) and, with `--approved`, records only those locally. No remote write.
- **Adoption compares before it writes (PM-01):** a Work Item found by its `ftd-key` (a lost create, or a lost mapping) used to be adopted by an UPDATE without comparing anything. It is now compared with what FTD would write, with Verify's comparator: equal or representation-only → adopted without a remote write; any difference → `ADOPTION_DIFFERS` conflict listing the fields; unreadable → `ADOPTION_UNREADABLE`. Apply now also rechecks the revision of a no-write adopt or rebase before recording it.
- **FTD-owned tags (PM-30, local rule):** an update now replaces stale tags in FTD's exact namespaces even when the mapping did not record writing them, the same rule Verify already used, so a repair can converge. A bare prefix or a look-alike stays a manual tag. The provider's own tag semantics are not yet reproduced live.
- **Python 3.11 (PM-25/DGF-02):** v2.8.0 could not import `render.py` on Python 3.11 (a backslash inside an f-string expression, legal only from 3.12). Fixed with byte-identical output. The documented minimum is now what is tested: 3.11 and 3.12. 3.10 is not qualified.
- **Runner setup step (PM-32, opt-in):** `--prepare --setup-step` adds a first runner step with the preconditions and the definition of every fixture the steps name, because the Test Runner does not show the description. The metadata declares the step offset.
- **Why a case is flagged (PM-35, opt-in):** `--prepare --title-reason` ends the Azure title of a case that is not READY with a short reason from canonical state: the blocking questions it waits for, its declared execution gaps, or its related questions. Nothing recorded, nothing shown. The prefix, the FTD id and identity are unchanged, and the base title is cut first at the length limit.
- **Register of questions and findings (PM-36, opt-in):** the `REGISTER` format (`--output ...,register`) writes `output/register.md`: blocking questions, informational questions and findings, each with its full wording, reason or statement, impacted cases, linked items and evidence, taken from canonical state only. Off by default, so nothing new is published without it.
- **Targeted repair (EFF-C04):** after a refused or checked stage, `submit --patch` takes only the repaired items, merges them by `key`/`test` into the last payload, which is kept as a draft outside the run and never as stage state, and validates the merged stage whole. A refusal lists the items its errors name, as a hint. This reduces what the agent resends after a refusal (a test: one repaired procedure out of 11 resent); host tokens are not measured.
- **Fixtures a person can use (T07):** a `test_data` row may add `entity`, `eligibility`, `how_to_obtain` and `differs_from`, written by the agent from the sources. When the profile's modality says people run the suite (`MANUAL`, `ASSISTED`, `MIXED`), every fixture must say how to find or prepare it, an entity must say what makes it usable, and fixtures of one entity must say how they differ. A fixture no source describes is declared as `MISSING_FIXTURE`, never invented. The fixture name stays the contract for automation and the FTE. The details appear in Markdown, HTML, the handoff, the ADR view, and the Azure description and setup step; a row without them renders exactly as before. In Markdown, HTML and the ADR and post-suite views, a step that names a fixture with details also shows that fixture's meaning beside it. A fixture is matched only by its exact declared name; nothing is guessed from the text.
- **Strategy projection (sections Q.3/R.3):** `strategy.py --run <run>` writes, from a reconciled run's accepted records only, the plan a person or agent would otherwise rebuild by re-analyzing the portfolio for the next area: selection, roles, digests and reading status, where each authority identifier is defined and referenced, open conflicts, references outside the selection, and an instructions skeleton. It is guidance, not authority and not a reading; a next run started from it reuses every unchanged catalog and re-reads what changed.
- **Read identical content once (sections Q.3/R.3):** byte-identical files selected under different paths, with the same role, format and snapshot, are read once. The copy is assigned to no reader and gets that reading under its own path (`same_content_as`); a failed reading is never copied, and the copy is then read itself. A later run reuses the cached catalog of identical content after a copy or a move. Each path keeps its own task, selector and provenance. This reduces reader work by the number of duplicates; host token savings are not measured.
- **Interrupted v2.8.0 publications (PM-39/40):** verify and recover accept a plan without a seal only when the journal holds receipts for that exact file. The expected fields come from the writer that produced each operation, so v2.8.0's step-text escaping is not read as a conflict and no remote write is repeated. Apply still requires a sealed plan.
- **Source preflight (section R.3):** `preflight.py --workspace <ws> --source <path>=<ROLE>` inventories a selection before any reading: files, bytes and formats per selector, files two selectors reach, identical content under different paths, files the catalog cache will probably spare, and files no reader can use. It hashes bytes and reads metadata only; `start` re-checks every cache entry, so a forecast is only a forecast.
- **Resource diagnostic (section P):** `host_resources.py --model-params N [--bits B] [--context C]` reads memory, disk and, when `nvidia-smi` exists, GPU memory, and estimates whether a model the user names would fit, with the formula exposed. Discrete GPU memory and host RAM are never summed; what it cannot observe is `UNKNOWN`. Read-only: no install, download, service or model start.
- **Stage packets and a local runner (sections Q/P):** `stage_packet.py` writes the next model stage's bounded input (work order, that stage's contract only, the run's snapshots; refused, never truncated, over a budget). `local_runner.py` runs the model stages with any model an OpenAI-compatible runtime serves (Ollama, llama.cpp, LM Studio, vLLM), on this machine unless explicitly authorized, through the same validation with error feedback, and records the model and tokens the runtime reports. Qualified for transport only (fake endpoint); no real local model has been run.
- **Logs and UTF-16 text (PM-24):** `.log` files are text sources. A byte-order mark names the encoding (UTF-16, UTF-32). Bytes with NULs and no mark are now `FAILED` with the reason; before, they were turned into Latin-1 text that looked read. UTF-8 reads exactly as before.
- **Damaged PDFs (DGF-11):** pypdf's `EOF marker not found` is its own recovery warning. A test now pins that a truncated or EOF-less PDF is `FAILED`, never `READ`.

## 2.8.0 - 2026-12-13

Adaptive design and maintenance: ADR rounds cannot silently lose coverage, effective suites publish and read back completely, and procedures are checked for contradictions as well as missing words. The eight gates, the 17 expansion dimensions, every command, the public schema (`2.2`) and the frozen v2.4.2 baseline are unchanged. Every new field is optional, and default publications are byte-identical. The one intended rendering change is the pt-BR "Pontos de cobertura" label, under a named firewall allowance.

Qualification, the independent final review (approved with limitations) and the known limitations are in [docs/v2.8.0/ledger.md](docs/v2.8.0/ledger.md); the release notes are in [docs/v2.8.0/release-notes.md](docs/v2.8.0/release-notes.md).

- **Root isolation (DF-01/02/19):** writers derive the artifact root from where the run is, never from persisted absolute paths. A copied, moved or hard-linked root writes only into itself. A link that leads out of the root is refused before any write.
- **Coverage integrity (DF-03/17):** an ADR round cannot leave a coverage point without an active witness unless an approved decision removes the rule or a Question names it. An allowed loss is recorded as `uncovered` and never credited. A consolidation survivor inherits the coverage.
- **Oracle index (DF-08/18):** `oracle_step` is patchable. An inherited oracle or claim step follows its observation only when the observation is unchanged; otherwise it must be given.
- **E2E journeys (DF-04):** a journey with a stage on a retired case, or whose component changed without the journey being reviewed in the round, is refused. A journey kept unchanged (REVIEW_ONLY / AFFECTED_NO_CHANGE) proves the review with `stage_reviews`.
- **Coverage over time:** a withdrawn claim can be restored by a later round (`claim_exercises` STILL_EXERCISED), a point left uncovered while a Question was open must be restored or removed by decision in the round that answers it, and a claim mapping dropped without revalidation is announced (`CLAIM_MAPPING_DROPPED`) instead of silent.
- **Procedure quality:** optional `claim_steps` credits each claim to the step that observes it; optional `oracle_alignment` recovers valid concrete oracles that the word-overlap check rejected (measured: 4 of 10 in a labelled en/pt/es set), reported as `ORACLE_ALIGNED_BY_AGENT`; interval and inch notation are no longer "unbalanced prose"; a shared reset read as self-cleaning is warned about.
- **Witnesses and stale wording:** a case only anchored to a claim (it traces the requirement but its basis observes nothing) never witnesses it, so passing within a limit no longer credits the refusal beyond it. A kept case whose title, objective or expected results still state a value the round's decision changes is refused, unless `keeps_literals` says why the value still holds.
- **Contradictions and wording (§6.6):** an oracle step worded like the designed oracle but negated is refused whatever `oracle_alignment` says, and an `oracle_alignment` counts only when it names both what the step shows and what the oracle requires. An ALREADY_COVERED candidate worded differently from its covering test is credited when `coverage_alignment` names both expected results, reported as `COVERAGE_ALIGNED_BY_AGENT`; an opposite outcome is never excused. Negation is read in the run's language (Portuguese "no" is "em + o"), and the English compound-claim signal knows "mark" and "sent" like the Portuguese one.
- **Traces of a refused change (§6.5):** a `READ_ONLY` case whose steps observe a log, audit or history entry being written is warned about (`READ_ONLY_WITH_TRACE`).
- **Preflight (DF-09):** `pipeline.py submit --check` validates a stage batch and records nothing.
- **Reporting (DF-10):** ADR reports label the round's counts and add effective-suite totals (active, retired, review, blocked, uncovered).
- **Atomic writes:** the per-case Markdown, the HTML report, the challenge plan, the manual-import files and the shared text-extraction cache are written atomically.
- **Restoration (DF-06):** an optional typed `restoration`, validated against `cleanup`. `state_contract` is its projection.
- **Publication (DF-11/13/14/15/16/20):** `--adr <id> --selection effective` publishes the complete effective suite, `--layout root-only` creates no suites, and `--verify` reads back every managed field, every expected membership (also on a no-op republish), stale FTD tags and duplicate key holders, and reports INCOMPLETE when a case was left unpublished. Unsupported combinations are refused before authentication. Planning is linear in suite size.
- **Case context (DF-21/22/24):** opt-in `/ftd-azure --case-context` adds the priority rationale, the procedure's declared unknowns, the Findings that name the case and its source evidence to the Azure description.
- **Localization:** the pt-BR case views say "Pontos de cobertura" instead of "Coverage points". The v2.4.2 firewall stays frozen and allows exactly these two rendered forms (`INTENDED_RENDER_CHANGES`).
- **Guidance:** a reviewer self-check for procedures (DF-05/DF-23) and API surface design (PR #6 FTD-API-01/02/03/05/07/08) in `references/method.md`.
- The PR #5, PR #6 and adaptive-research documents were incorporated with their authorship.

## 2.7.0 - 2026-12-07

Maintenance integrity, real activation, protected Azure reconciliation and an execution handoff. The eight gates, the 17 expansion dimensions, every command, the public schema (`2.2`) and the frozen v2.4.2 regression baseline are unchanged. `FTD_METADATA_V1` keeps its schema name and every existing key; it only gains optional keys.

- **ADR traceability fixes (A–G):** granular identifiers and tags survive an update. A related requirement is context, not coverage. An unclear question is never minted as a requirement. An E2E journey keeps its classification. A changed oracle withdraws stale claim exercises. Wrong traces can be removed, and duplicates can be consolidated.
- **Typed maintenance in `/ftd-adr`:** each intent needs an approved `MAINTAINS_TEST_SUITE` decision and is qualified across four successive rounds over one suite.
  - `CORRECT` fixes a test definition without changing behavior. It records the intent, the defect kinds and the case's own authority.
  - `RETRACE` adds or removes requirement traces, each with a reason. A removal may not leave a requirement uncovered.
  - `CONSOLIDATE` retires a duplicate into a survivor that keeps aliases and history. Nothing is deleted remotely.
- **Protected Azure reconciliation (FTD-I08):**
  - a hash-chained local receipt journal, with a mapping checkpoint after each write;
  - a create whose response was lost is adopted by its `ftd-key`, never repeated blindly, and two work items with one key are a conflict;
  - a three-way diagnosis from stored field hashes: a remote edit is never overwritten, `--rebase-unmanaged` accepts it without writing, and manual tags survive an update.
- **Azure hierarchy and links (FTD-I05, FTD-I06, FTD-I07):**
  - suites are keyed by their stable FTD group, so a renamed group keeps its suite;
  - opt-in `--rename-suites`, `--create-plan` and `--link-requirements` (Tests/Tested By, added once);
  - one policy for every `BLOCKED*` status;
  - `--question-details` exports Question bodies and, machine-readably, `blocking_question_refs`.
- **Executor contract (FTD-I09):**
  - an optional local `ftd-execution-handoff/1` package (`scripts/handoff.py`) with identity, definition digest, eligibility, blockers and lineage;
  - in Azure, ADR rounds finalized by 2.7.0 declare `maintenance` (`change_kind`, `supersedes`, `retired_aliases`) in `FTD_METADATA_V1`;
  - older blocks stay byte-identical. See [references/execution-handoff.md](references/execution-handoff.md).
- **Source snapshots (FTD-I02):** on request, private content-addressed copies of the exact sources a run read (`scripts/source_snapshots.py`), with verify, restore to a new file, and prune after an explicit retention date. Secret-like files are never copied, and nothing is uploaded.
- **Version stamping (FTD-I01):** the generator follows `VERSION`, and `run.json` records the release, schema versions and skill commit. Runs stamped with the legacy `2.3.0` still verify.
- **Activation:** the skill description and every `/ftd-*` command say when to use them in users' words. Measured with the real Claude Code router beside six competing skills, requests that fit FTD reached it 32/38 times with Sonnet (v2.6.0: 21/38) and 17/19 with Opus (14/19), with no false picks. A YAML defect found by that run is fixed and covered by a strict frontmatter test. `SKILL.md` is about 17% shorter. The README now has install instructions.
- **Cleanup:** duplicate helpers merged, dead functions removed, two weak test oracles tightened, and one false rejection of an unchanged oracle fixed.
- **Regression:** a new v2.6.0 baseline (ADR rounds and reading records of the six packs) sits beside the frozen v2.4.2 firewall. Every difference must match a named intended change.

Qualification evidence: [docs/evidence/v2.7.0.md](docs/evidence/v2.7.0.md); migration notes: [docs/migrations/v2.7.0.md](docs/migrations/v2.7.0.md); records: [docs/v2.7.0/](docs/v2.7.0/README.md).

Compatibility: runs, manifests, ADR rounds and outputs written by earlier versions verify and render unchanged. Every new Azure behavior is opt-in or additive. Known limitations: Azure is exercised only against mocked REST; activation was measured only in Claude Code; the generation dogfood compared Design and Expansion only.

## 2.6.0 - 2026-11-27

Native-first reading made enforceable, plus fixes found by a real dogfood and by targeted fault injection. The eight gates, the 17 expansion dimensions, every command and the frozen v2.4.2 regression baseline over the synthetic packs are unchanged.

- **Native-first reading (policy `native-first/1`):** source records separate format, runtime snapshot (`FULL_TEXT`, `TEXT_LAYER`, `TRANSCRIPTION`, `NONE`) and extraction status. PDFs, images and office documents are always offered to a reader — in SEQUENTIAL runs to the main model, attributed `MAIN_MODEL`. Authority in those formats is no longer refused before any reader sees it; pypdf stays optional.
- **Reading declarations are required for new runs:** method, completeness, what was inspected and what was not seen. Omitted, empty, malformed or contradictory declarations are refused; a PDF text layer alone is never a complete reading; a declared page count must match the original.
- **Native transcription:** functional authority with no runtime text is transcribed by its reader; reconciliation adopts it as the run snapshot and re-indexes authority, or refuses before writing anything.
- **Visual facts:** content only a table, figure, diagram or scan shows is recorded with a locator; Design gives each fact of authority a disposition, and an official identifier defined only there joins the normative ledger with its locator.
- **Cache:** catalogs are reused only under the same reading policy, digest, role and user transcription. Pre-v2.6.0 catalogs are reused only for full-text files and reported `LEGACY_UNASSESSED`.
- **Reporting:** canonical sources may carry a `reading` object (additive schema field); a partially read authority source becomes the `partially_read_authority_sources` gap; the HTML report lists how each source was read.
- **ADR:** `/ftd --adr ... --transcription <path>=<text file>` brings in scanned, image or office-document ADRs read natively by the host.
- **Fixes:** coverage claims whose outcome is the negation of the target's are refused; evidence line ranges on implementation, context and test files are checked against their own snapshot (they were always refused); a malformed normalized request is a validation error instead of a crash; the root-layout test accepts a linked-worktree `.git` pointer.
- **Contract clarification:** an automation-only unknown means a person can still prepare and run the case; a starting state nobody can reach is `UNKNOWN_SETUP_PATH` and is not READY.
- **Tests:** negative controls for every new reading invariant, real synthetic PDFs (text, scanned, mixed) with and without pypdf, and three tests closing gaps found by fault injection (user-transcription cache, orphan TEST claim, superseded current-run pointer).

Qualification evidence: [docs/evidence/v2.6.0.md](docs/evidence/v2.6.0.md); migration notes: [docs/migrations/v2.6.0.md](docs/migrations/v2.6.0.md).

Compatibility: runs, manifests and outputs written by earlier versions still verify and render unchanged; resumed pre-v2.6.0 reading plans keep their optional declarations. Known limitations: FTD performs no OCR and cannot verify what a reader saw in a picture (visual facts are agent-attested); native reading of PDFs, images and office documents depends on the host agent.

## 2.5.0 - 2026-10-01

FTD ADR: incremental maintenance of a validated suite as ADRs and other project decisions arrive. The canonical pipeline, its eight gates and every existing command keep their v2.4.2 behavior, which a frozen regression baseline over the synthetic domain packs now enforces.

- **FTD ADR** (`/ftd --adr <file|folder>`, alias `/ftd-adr`): reuses the persisted state of the current validated run and of its latest finalized ADR round; never regenerates the suite and never rereads the original sources.
- **Incremental processing:** every file of the selection gets a disposition; only new or changed files are read, unchanged ones reuse their analysis, and a removed file never revokes a decision.
- **ADR decision ledger:** the selection is analyzed as a change corpus — a statement-level evidence catalog with per-statement authority, decisions built across files with derived approval, explicit relationships to the existing authority (confirms, changes, supersedes, conflicts…), with official ids preserved and local ids never presented as official.
- **Targeted Test Case maintenance:** direct and indirect impact, updates that keep the Test Case id and Azure identity, new Test Cases for uncovered behavior with project-wide ids, explicit successors instead of deletions, and a targeted expansion review of the affected slice only.
- **Complete procedures** for every ADR update or new case, validated by the canonical procedure gate, with no invented execution details; missing ones keep the case as NEEDS_REVIEW with a blocker.
- **ADR Questions and Findings**, and dispositions of existing ones (resolved by ADR, still applies…) without deleting history.
- **Offline ADR HTML report** with lineage, decisions, before/after and procedure changes, plus JSON and Markdown outputs and an ADR manifest.
- **Azure ADR delta:** a local package with only the changed definitions and stable identities; `/ftd-azure-publish --prepare --adr` adds ftd-key ownership checks and **execution-history safety** — a semantic change to an executed Test Case needs an explicit human decision, supersession is only proposed, and execution results and evidence are never written.
- **Future FTE compatibility:** published Test Cases keep the complete procedure and `FTD_METADATA_V1`; ADR lineage is an additive `FTD_ADR_METADATA_V1` block.

## 2.4.2 - 2026-10-01

Azure manual-import and Test Plans usability hardening. No pipeline stage, gate, Design, Expansion, Procedures or canonical Test Case change.

- Added a local manual Azure DevOps import to `/ftd-azure` (`--manual-import`): Azure Test Case import CSV files, never a connection. `--fresh-target` writes blank-ID create files, one per primary Suite, each Test Case exactly once; `--existing-azure-export <csv|xlsx>` matches existing Test Cases by `ftd-key:` tag or `FTD_METADATA_V1`, never by title, and writes an update file with their Azure IDs. Duplicate keys are CONFLICT, unmatched cases are never created silently (`--allow-create` opts in). A plan and summary list CREATE / UPDATE / UNCHANGED / CONFLICT / UNMATCHED.
- Azure titles now show the FTD id and the review state: `TC-042 — …`, `[REVIEW] …`, `[BLOCKED] …`, `[EXPLORATORY] CH-003 — …`. The canonical title is unchanged and `ftd-key` remains the identity; the status section labels "Readiness blockers".
- Azure Suites follow a predictable order: requirements, then use cases, in natural identifier order (`REQ-2` before `REQ-10`), then transversal rules and execution views. `suite-order.md` gives the display and reverse creation order, and `secondary-suite-placements.csv` lists further Suites for the same Test Case instead of cloning it.
- The documentation contract tests now cover the English README and its Portuguese translation.

## 2.4.1 - 2026-09-30

Corrective Azure DevOps → downstream executor contract release. No pipeline stage, gate, Design or Expansion semantics change.

- Azure Test Cases now preserve the FTD execution classification: status, automation suitability, readiness, layer, tool hint, readiness blockers and linked Question ids, in a concise "FTD execution status" description section and as `FTD_STATUS`/`FTD_READINESS`/`FTD_SUITABILITY`/`FTD_LAYER`/`FTD_TOOL` tags. No custom field and no `System.State` mapping. `NEEDS_REVIEW`, `EXPLORATORY` and `BLOCKED_*` cases stay visible as such.
- Added a versioned machine-readable `FTD_METADATA_V1` JSON block to the description, preserving request contracts, related Test Cases and question/requirement references losslessly; the human request-contract section keeps list structure.
- Chaos: a step of a non-`EXPLORATORY` case must have an observable expected result, or the case declares `MISSING_ORACLE` and finalizes as `NEEDS_REVIEW`; no oracle is invented and finalized chaos runs are not rewritten.
- Azure synchronization now hashes the emitted Work Item fields plus a contract version, so changes to the published representation are detected (UPDATE once, then UNCHANGED). Publication stays non-destructive and explicitly approved.

## 2.4.0 - 2026-09-25

Optional post-suite challenge, additive to the frozen v2.3.0 pipeline.

- Added `ftd-challenge` and `scripts/challenge.py`: a start → submit → finalize workflow that runs only after `finalize` (`run-state.json` status `VALIDATED`) and never modifies the parent canonical suite, `run-manifest.json` or `TC-*` identities. The parent's canonical digest is captured at `start` and re-checked at `submit`, `finalize` and `verify`.
- New cases use a separate `CH-*` namespace under `<run>/challenges/<challenge-id>/`. Any number of independent challenge runs can target the same frozen parent.
- Zero, one or several Markdown seed files are accepted as `CHALLENGE_SEED` (inspiration, not authority); every seed file needs an honest `seed_dispositions` entry, and the model is expected to derive cases beyond what the seeds mention.
- Challenge cases are grounded like procedures (`evidence_refs` or an honest `MISSING_EXECUTION_SURFACE`/`UNKNOWN_SETUP_PATH`, real preconditions, observable results) and classified with `execution_tags` (`AUTOMATABLE`, `MANUAL`, `PHYSICAL_DEVICE`, `EXTERNAL_ENVIRONMENT`, `EXPLORATORY`, `CHAOS_RECOVERY`); a non-automatable case is never dropped for that reason.
- `finalize` produces `challenge-cases.json`, `seed-dispositions.json`, the Manual/Physical/Field Test Plan (`challenge-plan.md`, which references parent Test Cases rather than cloning them) and, given `--azure-project/--azure-plan/--azure-suite`, a local, read-only `azure-devops-preview.json` reusing the existing adapter.
- A challenge case may carry an advisory `canonical_gap_candidate`; it never patches the parent suite. Reviewing it and, if accepted, running a new canonical generation is the only way to change canonical output.
- No new gates: canonical immutability, reference integrity and explicit-only remote publication are checked directly, the same way the existing integrity contracts are.

Corrective/additive round on top of the above:

- Challenge work orders now reuse the parent run's saved `domain_model`, requirement titles and authority excerpts instead of a shallow summary. Every eligible selected source is snapshotted once at `start_run` (`<run>/evidence/source-catalog.json` + `evidence/text/*.txt`), bound to its digest; `scripts/challenge.py lookup` resolves a real, bounded, scope-checked excerpt from that snapshot, and only a recorded lookup — never the mere presence of an `evidence_ref` — counts toward `runtime_targeted_lookups`. `runtime_full_source_rereads` is always 0 by construction; `model_source_rereads` is reported as `NOT_OBSERVABLE`.
- `evidence_refs` on a challenge case now get real scope/provenance validation (known selected source, non-empty locator, a line range that fits the source).
- Seed dispositioning is item-level: each seed file is split deterministically into addressable items (`file.md#seed-001`, one per bullet/paragraph); every item needs its own `seed_dispositions` entry (`ALREADY_COVERED` now requires a real `covered_by`), and a payload's temporary case keys are normalized to their assigned `CH-*`/canonical `TC-*` ids before being recorded.
- Challenge runs are strictly append-only: `STARTED → SUBMITTED → FINALIZED`; a second `submit` or a second `finalize` on the same `challenge_id` is rejected outright.
- Fixed natural-language routing: a clear generation request ("generate test cases for this physical device") now always reaches `ftd-gen`, even when it names vocabulary ("physical device", "real-world") that also appears in Challenge phrasing; `ftd-challenge` now requires unambiguous post-suite phrasing.
- `execution_tags` keeps six recognized core tags for rendering/grouping but is no longer a closed set; any well-formed `UPPER_SNAKE_CASE` tag is accepted. Case nature (e.g. `EXPLORATORY`) and readiness are derived and kept distinct, the same way canonical Test Cases already separate `automation_suitability` from `automation_readiness`.
- The Manual/Physical/Field Test Plan is richer per item (resources, environment, preconditions, steps, evidence to collect, blocking unknowns) and now also includes canonical Test Cases whose `automation_layer` is `HARDWARE`/`MIXED` regardless of `automation_suitability`.
- Added default multi-agent source reading/cataloging for the first canonical generation of a new or invalidated corpus: `sources.plan_reading_tasks` plans one lightweight reading/cataloging task per eligible selected source (`<run>/reading-task-plan.json`), with bounded concurrency, honoring an explicit `--reading-strategy`/`--reading-model`/`--reading-concurrency` override (including a `SEQUENTIAL` opt-out). The runtime only plans the work and records honest per-source dispositions; a host agent (preferring Haiku workers on Claude) executes it and always remains the sole owner of semantic synthesis. An unchanged source (by digest) already catalogued under the same artifact root is marked reusable.
- Added `ftd-azure` and `scripts/azure_export.py`: a canonical-plus-Challenge, requirement-by-requirement Azure DevOps packaging workflow, consuming only a run's own validated JSON state. `azure_export.py` owns FTD-side aggregation only (run/Challenge selection, scoped export keys, requirement↔case relationships); every Azure-specific concern (payload mapping, Suite placement, create/update/unchanged/conflict diffing, external ids, content hashes, integration state, transport/publish) stays owned by `integrations/azure_devops.py`, extended with a generic `build_group_suite_mapping`. A Challenge case keeps its local `CH-*` identity forever; only its scoped export key (`challenge:<challenge_id>:CH-nnn`) identifies it to Azure, preventing collisions across Challenge runs. `ftd-mcp` is unchanged and stays backward compatible.

Final rework round (unified commands):

- **Public commands** are now `/ftd-gen`, `/ftd-chaos`, `/ftd-azure`, `/ftd-clarify`, `/ftd-check` and `/ftd-render`.
  - `ftd-challenge` was renamed to `ftd-chaos`, and `ftd-mcp` was replaced by `ftd-azure`. Both old names only raise a migration message.
  - Their entrypoints and `.claude`/`.cursor` adapters were removed.
- **Semantic routing.** The host model resolves intent from the request and the run state and hands off `resolved_intent`. `scripts/workflow.py` only recognizes exact aliases, validates and dispatches.
  - The phrase tables, the generation-verb regex and free-text format sniffing are gone.
  - Formats come only from explicit `--output` tokens: `json`, `md`/`markdown` and `html`, case-insensitive.
- **Instructions file.** `/ftd-gen --input-file <path>/instructions.md --output json,md,html` is the primary interface.
  - The runtime file is `instructions.md` or `instructions.txt`, read as written. `instructions.html` is accepted only as a converted form of the same content.
  - Resolution: explicit file > explicit directory > `<workspace>/docs/` > the skill's `docs/`. There is no recursive search, and two instructions files in one directory are ambiguous.
  - The file is guidance, source intent and seeds, never authority. Its headings are free-form, and none is hardcoded.
  - The host normalizes it semantically. `scripts/instructions.py` validates that handoff, applies precedence per setting (explicit > file > defaults, with provenance) and persists `<run>/normalized-request.json`.
  - Seeds and guidance reach every model work order as `user_guidance`.
  - A generic template ships as `docs/instructions.md`.
- **Multi-agent ingestion is now real.** `scripts/reading.py` replaces `reading-task-plan.json` and `sources.plan_reading_tasks`.
  - `start` plans one `LIGHTWEIGHT_SOURCE_READER` task per eligible source (`<run>/reading/task-plan.json`).
  - The host runs the readers and submits validated factual catalogs (`pipeline.py reading-submit`). Main-model decisions are rejected, and so are digest or role drift and phantom excerpt lines. Submission is all-or-nothing.
  - `reading-reconcile` refuses while a source lacks a result. It preserves conflicts without voting, writes `reading/source-catalog.json` and `reconciliation.json`, and binds the reconciliation into the `TEST_DESIGN` manifest record. Design is refused before it.
  - The states are honest: `CATALOGED` requires a reader result.
  - Validated catalogs are reused across runs by collision-safe source key + digest + role + contract version, with no reader rerun. Only changed sources are invalidated.
  - Extracted text is cached by digest, and evidence and authority snapshots use the same source key.
  - `SEQUENTIAL` is the no-subagent opt-out.
- **Ubiquitous procedures.** One procedure serves a novice tester and an automation agent: who, where, what, target, data and expected, when the evidence supports them.
  - Vague whole steps are rejected: "access the system", "perform the operation", "validate it", "check if it worked", "continue the flow", "do everything required". So are "it works"-style expected results.
  - Nothing is invented.
  - The automation translation mapping is documented in `references/method.md`.
- **`/ftd-chaos`** keeps every former Challenge invariant: parent digest, `CH-*`, item-level seeds, real lookups, the one-way state machine and the Manual/Physical/Field plan. It adds:
  - seeds from the instructions file (`instructions.md#seed-NNN`), or from the parent run's saved request;
  - default ids `chaos-NNN`;
  - requested-format outputs under `output/chaos/<id>/`, including a self-contained HTML plan.
- **`/ftd-azure`** is local only.
  - It writes `output/azure/azure-export-package.json` and `azure-preview.json`, with requirement groups titled `identifier — official title` and an `Unassigned` group.
  - Keys are `canonical:TC-001` and `chaos:<id>:CH-001`, with deterministic migration of `challenge:` keys in integration state.
  - It selects chaos runs with `--chaos-id` or `--canonical-only`.
  - No Azure call is ever made. `azure_devops.py` remains the single Azure owner.

Source-selector reader round:

- **Reader unit.** The reader unit is now the source selector the user declared. A selected directory is one reader responsibility, not one reader per physical file, and the runtime still keeps a per-file ledger (digest, role, state) for every file beneath it.
  - Overlapping selectors never double-own a file: the most specific selector wins.
- **Waves.** The work order lists `reader_assignments` with a `wave` number bounded by the concurrency limit (default 8, a host execution default).
- **Selector results.** A selector result accounts for every assigned file (`CATALOGED`, `INSPECTED` or `FAILED`). Facts must cite files the selector owns, and a result that references a file outside its selector is rejected.
- **Sharding.** Internal shards are optional, only for real capacity limits, and reconcile back into one selector catalog.
- **Reconciliation.** It refuses while any physical file is unaccounted. It writes one provenance-preserving catalog per selector and a telemetry block that separates the requested, reported and host-verified reader model.
- **Reuse.** File catalogs remain the cache unit, so only changed files under a selector are read again. A plan written before selector ownership is upgraded in place on resume, without re-reading.
- **Semantic barrier.** Documented: an authority-only skeleton may be prepared while readers run, while Design is decided and submitted only after reconciliation. Readers use ordinary file tools and never generate helper scripts to automate cataloging.
- **Bug fixes.** A zero-byte selected file gets the `EMPTY` state instead of an unreachable reader task, and submitted JSON written with a UTF-8 BOM is accepted.

Corrective round after the benchmark audit:

- **Report family review.** "View Test Cases" on a family card opens on every unique Test Case the card counts ("All (N)"), not on its first identifier. Identifier pages remain as refinements through previous/next and a page selector, and a Test Case linked to several identifiers appears once in the family view.
- **Existing tests inside implementation trees.** Conventional test files (by ecosystem naming, in several languages) inside an `IMPLEMENTATION_EVIDENCE` selection are discovered as test assets and challenge the suite. The file keeps its role (`source_role`), never becomes authority, and an unparseable implementation-side test file is a warning.
- **Safe resume.** A run resumes only when its `selection_fingerprint` (corpus, per-file roles, selector structure, semantic request, locale) is unchanged. The same file under another role, or a changed selector structure, is re-planned with explicit reasons while compatible file catalogs are reused. A `VALIDATED` or `SUPERSEDED` run is refused instead of deleted.
- **Current reading preferences on resume.** Strategy, worker model and concurrency from the current request win over the stored plan and are recorded with their provenance. A contract 1 plan migrates to the current contract version, keeping the initial version in its history.
- **Cleaner reconciliation.** Exact restatements of a fact appear once per selector catalog. Identifier conflicts need an official identifier stated in disagreeing ways by two defining sources; implementation and test mentions become `identifier_references`.
- **Finding → Question.** A Finding with coverage disposition `QUESTION` must link the real Question(s) that ask what must be resolved; the canonical Finding carries optional `question_refs`.
- **Executable procedures.** Chained vague steps are rejected, as are expected results that only echo the action or offer alternative outcomes, and fixtures used without a test-data description (source codes excepted). A step that changes the environment or suppresses a signal needs supporting evidence or an honest `UNKNOWN_SETUP_PATH`/`MISSING_EXECUTION_SURFACE`, and a load, latency or capacity threshold may be asserted only when the designed Test Case states it. The guidance asks for self-contained procedures and a characterization shape for capacity questions without an SLA.
- **Chaos cases** follow the same step rules as canonical procedures (no invented setup technique or threshold, observable single outcomes, described fixtures).
- **Fixture vocabulary.** Only codes and constants the sources use are exempt from the test-data description rule; fixture-shaped names (`USER_A`, `ORDER_1`, `EMAIL_NEW`) always need a description. The multi-action heuristic ignores paths, query strings, inline JSON and code identifiers.
- **Reuse.** Facts a selector reader reported only at selector level are folded into the reusable file catalog of the file they cite. Expansion tests cite each evidence reference once.
- **CI.** The test suite and domain packs run on Linux and Windows; CI installs the optional PDF reader, and PDF-dependent tests skip with a stated reason without it.

Execution views round:

- **Organization.** Publication adds `organization.json` and `execution-plan.md`: functional groups ordered by the use-case main flow (alternative flows after the step they branch from, canonical order as fallback), transversal rules, and execution views (E2E, load/concurrency, physical/devices, chaos/resilience, manual/field) derived from each case's semantic category. One case can belong to several groups; nothing is cloned, and chaos cases join their related case's group with their own `CH-*` identity.
- **Report.** View tabs (by requirement — the default, in placement order — families, each execution view, all); chaos cases open in the same modal; a card counts the unique cases of its group; the modal position reads "View 1 of N". The case body now also shows postconditions, cleanup, the state contract, the request contract and execution variants.
- **Azure input.** Suites follow the organization instead of one suite per identifier (identifiers stay as traceability), membership keeps the operational order, and the mapped payload keeps test data, postconditions, cleanup, readiness blockers, layer, tool hint, resources, environment, source kind, related cases, variants, request contract and `state_contract`.
- **Execution contracts.** Procedures may carry `execution_variants` and `request_contract`. A step performed as a fixture actor needs that actor's starting context; a load/concurrency experiment on a request its steps name must describe that request (no tool syntax, no undeclared threshold). Published cases state `state_contract` (`SELF_CLEANING` or `REQUIRES_FIXTURE_RESET`).
- **Frozen runs.** Finalizing a run never edits another run. A revision is a new run started with `--supersedes <run-id>`, recorded on the new run only; it inherits the earlier run's finalized chaos runs by reference.

Final hardening round (no new gate, stage or model pass):

- **Test-asset intents** (`ALREADY_COVERED_BY`, `PROMOTE_*`) must restate what the existing test itself names or asserts (its name, docstring or `grounding` excerpts quoted verbatim from its file), so an intent copied from the target Test Case cannot prove coverage.
- **Membership vs. order.** A use-case flow orders a requirement's members but never adds members; a case tracing only to a use case or flow joins that use case's own group (`USE_CASE`).
- **Procedure quality.** Rejected: expected results that name nothing specific, truncated or unbalanced prose, an oracle step dropping a message/number/code the design states, and one oracle wording shared by three or more different oracles. Execution variants must cite evidence and name a resource the case itself uses.
- **Guidance accountability.** With an instructions file, every guidance/seed item gets a disposition (`MATERIALIZED`, `ALREADY_COVERED`, `USED_FOR_ORDERING`, `QUESTION_REQUIRED`, `NOT_APPLICABLE_WITH_REASON`), published as `guidance_dispositions`.
- **Chaos.** Finalizing a chaos run re-renders the live publication (report, organization, execution plan) from persisted state; CH cases may carry `cleanup`, `execution_variants` and `request_contract` under the canonical rules and get a `state_contract`.
- **Honest reading metrics:** `source_files_accounted`, `runtime_source_reads` (actual reads this run), `reused_file_catalogs`, `source_digest_checks`.
- **Semantic stages.** Templated Design/Expansion items are rejected, and files other than official stage state in a run's `stages/` stop submission and finalize.
- **`/ftd-azure-publish`.** A new, explicit two-phase publisher: `--prepare` (read-only, target-locked `publication-plan.json`) and `--apply` (revalidated target and versions, typed approval). Non-destructive: no deletes, no removals, no plan creation, no overwrite of unmanaged or remotely changed items; runtime-only credentials. `/ftd-azure` stays local.
- **Post-generation orchestration.** The instructions file may ask, in any wording, for follow-up actions (`post_generation`: `CHAOS`, `AZURE_LOCAL_EXPORT`); `--after chaos,azure|none` overrides it. finalize → optional chaos → refreshed publication → optional local Azure export → stop. Remote publication is never automatic.
- **Docs.** README and `docs/instructions.md` rewritten as a quick start with a command table that says which commands can write remotely.

Current-run resolution round:

- **Automatic current validated run.** After a canonical run reaches `VALIDATED`, the runtime atomically records it as the current run (`<artifact-root>/.ftd/current-run.json`: run id, run directory, canonical digest, validated timestamp). `/ftd-chaos`, `/ftd-azure`, `/ftd-check`, `/ftd-render` and `/ftd-azure-publish --prepare` resolve their run from this pointer when `--run` is omitted, so a normal follow-up command no longer needs a copied run id; an explicit `--run` always wins. Failed, incomplete and chaos/post-suite runs never become current, and the pointer is revalidated every time it is used (the run exists, is `VALIDATED`, its manifest is intact and its canonical suite matches the recorded digest) rather than trusted blindly or selected by folder time or name.

Azure publisher authentication round:

- **Reliable Azure CLI discovery.** `/ftd-azure-publish --auth azure-cli` now resolves the installed Azure CLI executable safely on every platform, including the `az.cmd` shim Windows installs, instead of assuming a bare `az` command is directly runnable. A missing CLI and an unauthenticated CLI now report distinct, actionable errors instead of a raw subprocess failure.
- **One interactive sign-in per session.** `--auth interactive` reuses one interactive credential for the whole publisher run instead of reopening a browser sign-in for every remote read; a cancelled or failed sign-in reports a clear error. Credentials and tokens remain runtime-only and are never written to the plan, mapping, logs or reports.

## 2.3.0

Simplification, quality recovery and model-first design.

- Consolidated 41 script modules into 11 (`common`, `sources`, `design`, `expansion`, `procedures`, `validation`, `pipeline`, `render`, `workflow`, `benchmark`, `integrations/azure_devops`) and 28 gates into 8 (`SCOPE_VALID`, `SOURCE_COVERAGE_VALID`, `NORMATIVE_BASELINE_VALID`, `ADDITIVE_EXPANSION_VALID`, `PROCEDURE_QUALITY_VALID`, `EVIDENCE_AND_REFERENCE_VALID`, `PIPELINE_INTEGRITY_VALID`, `PUBLICATION_VALID`). References went from 22 files to 6.
- Selected sources are the entry point. The model submits three stages (`design`, `expansion`, `procedures`) as JSON inside the official manifest; the runtime owns scope, identifiers, ids, validation, canonical state and publication. Pre-authored semantic request fields are rejected.
- The semantic core stays LLM-driven and domain-agnostic: universal reasoning dimensions, a project-derived `domain_model`, 14 operator-error patterns and 15 failure surfaces interpreted in the project's own terms. No project vocabulary lives in production code; six multi-domain packs (A–F) prove generality.
- Added `output_locale` with its source, official identifier titles (never `REQ-A — header` as a test title), explicit identifier dispositions and a runtime-derived identifier ledger.
- Made the 17-dimension second pass mandatory, with operator-error and chaos/recovery checklists, existing tests as a semantic challenge set, characterization, and E2E journeys composed of real atomic stages for every use case.
- Split `automation_suitability` from `automation_readiness`. READY no longer requires literal data: only material unknowns affect execution status.
- Added a priority rubric, simple Scenario Families, advisory merge candidates, honest six-dimension `gap_metrics` ("0 gaps" only when all are zero) and benchmark-only baselines that report `NOT_APPLIED` when not loaded.
- Preserved the public workflow: natural language first, `ftd-gen/clarify/check/render/mcp`, multiple files and directories, source order, output formats, diagnostics, prior clarifications and exact destination.
- Cross-requirement traceability: `related_identifiers` keeps every authoritative relationship in `requirement_refs`/`source_identifiers`, shown as chips on the collapsed HTML card.
- Semantic guards (no new gate family): a `structure_reviews` reason is required when a multi-item authority unit becomes one claim; copied intents are rejected; happy-path tests cannot cover adversarial scenarios; converging test assets must share a failure domain or oracle; one Question across several failure surfaces needs a `shared_policy`.
- Procedures are grounded and cheap: they run on frozen identities, cite `evidence_refs` or declare the path gap, reject generic authentication boilerplate, work in family batches from an indexed evidence context with zero source rereads, and report `procedure_generation_seconds`, `targeted_source_lookups`, `procedures_requiring_additional_evidence` and related diagnostics.
- Public schema stays 2.2 (additive optional fields); schema 1.2 suites still validate and render; legacy gate names are still accepted by the validator.

## 2.2.2

- Added an ordered, hash-chained runtime manifest for every official generation stage, canonical state, and published artifact.
- Made gate results runtime-owned and rejected request-supplied quality verdicts.
- Added atomic CP-to-Acceptance, Claim-to-Step/assertion, source-identifier, use-case-flow, Scenario Family, E2E-stage, automation, priority, and historical-baseline gates.
- Added official physical-source, identifier, claim-exercise, and Test Asset challenge diagnostics.
- Added publication tamper detection and an official validator mode using `--manifest`.
- Preserved public schema 2.2, schema 1.2 compatibility, additive expansion, canonical atomic TCs, and advisory-only merge candidates.

## 2.2.1

- Added a mandatory frozen normative baseline and a preservation gate before additive expansion.
- Added below-file normative-unit and use-case-flow accounting.
- Required explicit dispositions and materialization for supported risk, misuse, Test Asset, and characterization opportunities.
- Added physical evidence-reference, semantic E2E-composition, and Test Data reachability gates.
- Added procedure-template, priority-distribution, full-run provenance, and additive-layer diagnostics.
- Added advisory merge-candidate IDs/details, renderer counters, UTF-8 title fallback, and terminal run-state hygiene.
- Preserved public schema 2.2, schema 1.2 compatibility, atomic Acceptance identities, normative oracles, and zero destructive merges.

## 2.2.0

- Added an authority-aware source-universe gate before atomic extraction.
- Made the canonical design atomic-first: Scenario Families organize multiple independent Test Cases without deleting them.
- Replaced destructive shared-execution merging with non-destructive merge-candidate metadata.
- Added Acceptance, Characterization, Derived, Exploratory, Regression, and E2E test bases.
- Added explicit execution status, primary test taxonomy, automation hints, reciprocal Question/Finding links, and E2E composition.
- Added independent quality gates, expanded diagnostics, benchmark reconciliation, and stronger cross-reference validation.
- Updated Markdown and offline HTML to expose test basis, blocked states, merge candidates, E2E composition, automation candidates, and separate test-basis counters.
- Preserved schema 1.2 validation and rendering as a compatibility path.
