# Functional Test Designer (FTD)

**Tests stand where a rule can break.** Select your documents and get test cases with steps, data and expected results, each one tied to the rule it proves. What the document does not say becomes a question.

### [Visit the site](https://soturine.github.io/functional-test-designer/) · [Open a real report](https://soturine.github.io/functional-test-designer/example/report.html) · [Português](README.pt-BR.md)

[![A rule says how many books a member may borrow; the limit changes and the tests move with it; then the real report opens on one test](docs/screenshots/demo.gif)](https://soturine.github.io/functional-test-designer/)

![version 2.10.0](https://img.shields.io/badge/version-2.10.0-0b6e5a) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-0b6e5a) ![license MIT](https://img.shields.io/badge/license-MIT-0b6e5a) [![tests](https://github.com/Soturine/functional-test-designer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Soturine/functional-test-designer/actions/workflows/tests.yml)

## In plain words

A functional test says: do this, and that should happen. Writing good ones takes reading every rule and looking for the place where it can fail. FTD gives that work to the AI agent you already use, and a program that does not use AI refuses incomplete work.

- **Every test has a source.** It names the rule and the passage behind it.
- **It looks for trouble on purpose.** One past the limit, the wrong person, the connection that drops halfway.
- **It does not guess.** If the document is silent, the test waits for an answer and says which one.
- **The result is a plan, not a verdict.** FTD designs; [Functional Test Executor](https://github.com/Soturine/functional-test-executor) runs.

| The report, first screen | The site, dark theme |
|---|---|
| ![Report: 11 tests designed from 8 rules, 10 can be run now, and what needs a person](docs/screenshots/report-summary.png) | ![Site in dark theme and Portuguese](docs/screenshots/site-dark.png) |

## In detail

An Agent Skill that designs **traceable, executable functional Test Cases** using only the sources you select — requirements, documentation, source code, and existing tests — across any domain.

- **Input:** an `instructions.md` file describing what to read and what deserves extra attention.
- **Output:** a Test Case suite in JSON (source of truth), Markdown, and an offline HTML report with Questions, Findings, coverage, and traceability.
- **Optional:** a post-suite pass for realistic and adversarial scenarios (`/ftd-chaos`), a local Azure DevOps package (`/ftd-azure`), and, only when explicitly requested, publication to Azure DevOps (`/ftd-azure-publish`).

The model performs the QA reasoning; the runtime protects scope, traceability, validation, and publication. Nothing is silently invented: when the selected sources do not define something safely, the FTD records a Question or an explicit pending item instead.

## Install

FTD is an Agent Skill plus eight `/ftd-*` command wrappers. In Claude Code:

~~~bash
# for one project (run in the project root); use ~/.claude/ instead of .claude/ to install it for every project
git clone --depth 1 --branch v2.10.0 https://github.com/Soturine/functional-test-designer.git .claude/skills/functional-test-designer
mkdir -p .claude/commands && cp .claude/skills/functional-test-designer/.claude/commands/ftd-*.md .claude/commands/
python -m pip install -r .claude/skills/functional-test-designer/requirements.txt   # Python 3.11+ (tested 3.11 and 3.12; 3.10 not qualified); pypdf is optional
~~~

Start a new session: the skill is listed as `functional-test-designer`, and `/ftd-gen`, `/ftd-check` and the other commands appear in the command list. Plain requests such as “generate the test cases for this PRD” also select it. To update, run `git -C .claude/skills/functional-test-designer pull` (or clone the new tag) and copy the command files again.

On Windows PowerShell, keep FTD's packages out of the global interpreter. Use the `py` launcher, not the Microsoft Store alias:

~~~powershell
py -3.11 -m venv .venv-ftd
.\.venv-ftd\Scripts\python -m pip install -r .claude\skills\functional-test-designer\requirements.txt
.\.venv-ftd\Scripts\python .claude\skills\functional-test-designer\scripts\doctor.py --project .
~~~

`scripts/doctor.py` is read-only. It reports the interpreter that actually runs, its version, whether packages are isolated, a Store alias, missing packages, path quirks, and whether the project's `/ftd-*` wrappers are missing or outdated. It never installs or copies anything.

Two optional, smaller ways to install the same skill (the full repository above stays supported):

- **Runtime-only archive:** the skill, scripts, contracts, wrappers and the six worked domain packs, without screenshots, history, examples or unit tests (about 0.5 MB zipped instead of about 3 MB). Unzip it where you would clone the repository; the steps above are the same.
- **Claude Code plugin `ftd`:** the same skill, byte for byte, packaged as a plugin. Its commands are namespaced: `/ftd:gen`, `/ftd:check`, `/ftd:adr` and so on, instead of `/ftd-gen`. Install it from the generated local marketplace folder:

~~~bash
claude plugin marketplace add ./ftd-local
claude plugin install ftd@ftd-local
~~~

How to build both is under Advanced.

## Quick start

1. Copy [`docs/instructions.md`](docs/instructions.md) into your project and edit the sources.
2. Run:

~~~text
/ftd-gen --input-file ./docs/instructions.md --output json,md,html --diagnostics --output-dir ./ftd-output
~~~

3. Open `./ftd-output/output/report.html`.

`--output-dir ./ftd-output` means “store all FTD artifacts under `./ftd-output`” (the default is `<workspace>/ftd-output`). Without `--run-id`, the FTD creates an id such as `ftd-20260925-143000`; run state is stored under `./ftd-output/.ftd/runs/<run-id>/`.

You normally do not need to copy that id. After a successful generation, the FTD remembers the **current validated run** (`./ftd-output/.ftd/current-run.json`), and later commands use it when `--run` is omitted. Only a canonical `VALIDATED` run can become current — never a failed, incomplete, or chaos run — and it is verified again whenever reused. To target an older or specific run, pass `--run <run-id>`.

## The `instructions.md` file

A human-readable configuration file, not a DSL. Headings and wording are free-form; the model interprets the text semantically.

~~~markdown
## Sources
1. `docs/requirements.pdf` — functional authority
2. `docs/user/` — product context
3. `src/` — implementation evidence
4. `tests/` — existing tests

Do not read anything else.

## Things I want you to explore
- wrong actor or resource
- interruption and recovery
~~~

- It is guidance, never authority: an idea that the selected sources do not support does not become a normative Test Case, and guidance never limits the analysis.
- Every guidance item receives an explicit disposition (materialized, already covered, used for ordering, Question, or not applicable with a reason) — it never silently disappears.
- What you say in the conversation or pass on the command line overrides this file.

Post-run actions can also be written in the file using natural language:

~~~markdown
## After the run
- run chaos
- convert to Azure
~~~

The FTD interprets the intent and follows: suite → chaos → refreshed report → **local** Azure package → stop. “Convert/generate/prepare Azure” always means the local package; `/ftd-azure-publish` never runs automatically. On the command line, `--after chaos,azure` or `--after none` overrides the file.

Full commented template: [`docs/instructions.md`](docs/instructions.md).

## Generation profiles

By default FTD writes the full atomic suite. A profile changes how the same design is written, never what it must cover:

~~~text
/ftd-gen --input-file ./docs/instructions.md --profile hybrid
~~~

| Profile | What changes |
| --- | --- |
| `legacy` / `standard` (default) | The full atomic contract, as before |
| `atomic` | One observable outcome per Test Case |
| `balanced` | Related checks of one flow can share a Test Case |
| `manual-compact` | Fewer, longer cases for people running them by hand: each check keeps its own step and verdict |
| `hybrid` | One design, two views: consolidated cases for people, per-check items in the executor handoff |
| `risk-focused` | Every authority obligation stays covered; only expansion candidates may be left out, each with a reason shown in the reports |

You can also set one axis: `--granularity`, `--modality` (`MANUAL`, `ASSISTED`, `AUTOMATED`, `MIXED`) or `--design-scope`. When people run the suite, each named fixture (such as `ADMIN_USER`) is explained beside the step that uses it.

To try another profile on the same sources, run `/ftd-gen` with a new `--run-id`, the new profile and `--derive-from <earlier-run-id>`: the earlier run's stages that the change does not affect are reused (and validated again), and only the rest is redone. The `instructions.md` file accepts the same keys; an explicit option wins.

## Interrupted runs and large projects

**If a session stops** (the usage window ran out, the terminal closed, the machine restarted), run the same `/ftd-gen` command again. FTD adopts the interrupted run whose sources have not changed and continues from the first unfinished stage. What was already accepted is reused, never redone or duplicated, and this also works for a run started by v2.8.0. If the sources changed, the old run is archived under `.ftd/invalidated-runs/` and a new one starts.

**For large specification sets** (for example a Spec Kit project with hundreds of `specs/NNN-feature/` folders), select them with patterns and give each kind of file its role:

~~~markdown
## Sources
1. `specs/*/spec.md` — functional authority
2. `specs/*/plan.md` — technical/product context
3. `specs/*/tasks.md` — technical/product context
4. `src/` — implementation evidence
~~~

Tasks and checklists are context, never requirements, and a ticked checkbox proves nothing. When every feature numbers its own requirements (`FR-001` in each spec), each one stays its own requirement, shown as `001-checkout/FR-001`. Large selections are read in parallel shards, and above about 120 requirements Design is drafted in packets of whole specs that are checked one by one and then accepted together. Coverage is never sampled.

## Commands

| Command | What it does | Writes outside the machine? |
| --- | --- | --- |
| `/ftd-gen` | Reads the selected sources and generates the canonical suite | No |
| `/ftd-chaos` | Optional post-suite cases for realistic, adversarial, physical, and field scenarios (`CH-*`) | No |
| `/ftd-render` | Re-renders from saved state without rereading sources | No |
| `/ftd-check` | Read-only suite audit | No |
| `/ftd-clarify` | Lists the most important Questions | No |
| `/ftd-azure` | Generates the **local** Azure DevOps package (JSON) | **No — it never connects** |
| `/ftd-azure-publish --prepare` | Reads the Azure DevOps target and creates a local publication plan | No remote writes (read-only remote access) |
| `/ftd-azure-publish --apply` | Publishes the reviewed plan | **Yes — only after explicit approval** |
| `/ftd --adr <folder>` (`/ftd-adr`) | Maintains the validated suite from new ADRs and decisions | No |

Natural-language requests also work (“run chaos”, “generate the Azure package”). “Generate/convert/prepare Azure” always means the local package; publication requires an explicit request.

## Full flow

~~~text
/ftd-gen   --input-file ./docs/instructions.md --output json,md,html --output-dir ./ftd-output
/ftd-chaos --input-file ./docs/instructions.md --output json,md,html
/ftd-azure
~~~

For a specific run: `/ftd-azure --run <run-id>` (the same applies to `/ftd-chaos`, `/ftd-check`, `/ftd-render`, and `/ftd-azure-publish --prepare`). If the artifact root is elsewhere, use `--output-dir`.

- `/ftd-chaos` never changes the canonical suite; once finalized, the report, organization, and execution plan are refreshed to include the `CH-*` cases.
- `/ftd-azure` writes `output/azure/azure-export-package.json` and `azure-preview.json`: one work item per case, multiple Suite placements when necessary, never cloned Test Cases.

### Publishing to Azure DevOps (optional and explicit)

~~~text
/ftd-azure-publish --prepare \
    --organization https://dev.azure.com/<your-org> --project <project> --plan <test-plan> --auth azure-cli
~~~

Review the preview first: organization, project, Test Plan, CREATE/UPDATE/CONFLICT counts, and `DELETE operations 0`. Only then:

~~~text
/ftd-azure-publish --apply ./ftd-output/output/azure/publication-plan.json --auth azure-cli
~~~

- `--prepare` first shows which run and canonical digest will be used, then reads the target and creates a `publication-plan.json` bound to that exact state.
- `--apply` rechecks the target and remote revisions, then writes only after you type `PUBLISH <project> / <plan> #<digest>` (the digest of the plan you previewed) (or pass `--approved` in non-interactive mode).
- Every published Test Case carries FTD execution metadata for downstream executors: status, readiness, suitability, automation layer/tool hint, blockers, and Question ids — through a human-readable Description section, `FTD_STATUS:`/`FTD_READINESS:`/`FTD_SUITABILITY:`/`FTD_LAYER:`/`FTD_TOOL:` tags, and a versioned `FTD_METADATA_V1` JSON block. Structured `request_contract` data and related Test Cases are preserved. Full Question details remain in the HTML report, allowing Azure to act as the operational execution source without the original source corpus.
- The destination is never guessed, nothing is deleted, Test Cases not managed by FTD are not overwritten, and credentials are never stored. Details: [`entrypoints/azure-publish.md`](entrypoints/azure-publish.md).
- Safe to repeat: every write is recorded in a local receipt journal, so a create whose answer was lost is found again by its `ftd-key` instead of being duplicated, and `--recover` records a write the local state missed once its revision and content are proven. A Test Case someone edited in Azure is reported as a conflict, never overwritten. After apply, `--verify <plan>` reads every managed field and suite membership back and reports VERIFIED, MISMATCH or INCOMPLETE. Opt-in extras: `--create-plan` (create the Test Plan), `--link-requirements` (Tests/Tested By links to requirement work items you map), `--rename-suites`, and `--question-details` / `--case-context` on `/ftd-azure` (Question bodies; priority rationale, what is missing before execution, the Findings that concern the case and its source evidence, in the Description). Presentation options, all off by default: `--setup-step` (a first runner step with the preconditions and test data, since the runner hides the Description), `--title-reason` (a REVIEW/BLOCKED/EXPLORATORY title ends with why), `--procedure-notes`, `--localized-context` (the Description in the run's language), `--wrapped-metadata` (the metadata JSON one key per line), `--publish-consolidated` (front T consolidated cases) and `--strict` (a distinct non-zero exit code for conflict, not applied, read-back mismatch and incomplete).

### Manual Azure DevOps import

Prefer importing by hand in Azure Test Plans (Import test cases from CSV/XLSX)? `/ftd-azure` can also write the import files locally — it still never connects to Azure:

~~~text
/ftd-azure --manual-import --fresh-target --area-path "<project>\<area>"
/ftd-azure --manual-import --existing-azure-export ./azure-current.csv --area-path "<project>\<area>"
~~~

**Blank ID = new Test Case. Existing ID = update of that Test Case.** The files are split by intent so an update can never create duplicates by accident.

- **Fresh target** (`--fresh-target`, only for a new, empty destination): CSV files with blank IDs under `output/azure/manual-import/manual-import-create/`, one per primary Suite. Each Test Case is created exactly once.
- **Existing target:** in Azure Test Plans, add **Tags** (and Description) through Column options, export the current Test Cases to CSV/XLSX and give that file back with `--existing-azure-export`. FTD matches each case by its `ftd-key:` tag (or the `FTD_METADATA_V1` block), never by title, and writes `manual-import-update.csv` with the existing IDs. A case with several matches is a CONFLICT; a case with no stable match is UNMATCHED and is **not** turned into a blank-ID row unless you pass `--allow-create`.
- `manual-import-plan.json` and `manual-import-summary.md` list CREATE / UPDATE / UNCHANGED / CONFLICT / UNMATCHED before you import anything. `--assigned-to` is optional (never invented); `--state` defaults to `Design`.
- **Review is visible:** titles read `TC-014 — …`, `[REVIEW] TC-014 — …`, `[BLOCKED] …` or `[EXPLORATORY] CH-003 — …`; the canonical title itself never changes. Opening a case shows the FTD execution status (status, readiness blockers, Question ids), and tags such as `FTD_STATUS:NEEDS_REVIEW` keep it filterable.
- **Suite order:** `suite-order.md` lists the Suites in display order — requirements in natural order (`REQ-2` before `REQ-10`), then use cases, transversal rules and execution views — and the reverse creation order for Test Plans that insert new Suites on top. Suite names stay clean.
- **No clones:** a case that belongs to several Suites is imported once, in its primary Suite; `secondary-suite-placements.csv` lists the other Suites to add the same Test Case to with **Add existing test cases**.

`/ftd-azure-publish` is unchanged; manual import is an additional, safe workflow.

## Maintaining the suite with ADRs

Generate the suite once; when ADRs, approved decisions, meeting notes or other change material arrive later, point the FTD at them:

~~~text
/ftd-gen --input-file ./docs/instructions.md --output json,md,html     # once, at the start
/ftd --adr ./docs/adr/                                                 # whenever new decisions arrive
~~~

FTD uses the project's current validated run (and its latest finalized ADR round) unless you pass `--run`. It:

- reads only new or changed ADR files and reuses everything already analyzed — the suite is not regenerated and the original sources are not reread;
- treats the folder as a change corpus: formal ADRs, notes, drafts and observations are understood by meaning, statement by statement, with their own authority — only an approved decision changes expected behavior, while drafts and notes become Questions, Findings or review items;
- shows which Test Cases are affected (directly or indirectly), proposes updates to existing Test Cases (same id) and new Test Cases where behavior is not covered yet, each with a complete executable procedure;
- records new Questions and Findings and marks old Questions an ADR answers, without erasing history;
- writes an offline report (`output/adr/<adr-id>/adr-report.html`) with decisions, before/after and procedure changes, and a local Azure delta with only the changed Test Cases;
- never publishes by itself: `/ftd-azure-publish --prepare --adr <adr-id>` and an approved `--apply` update the same Azure Test Cases, and an executed Test Case whose behavior changed needs your explicit decision first;
- also fixes the suite itself when an approved QA review asks for it, without a behavior decision: **correct** a defective Test Case (for example a missing positive control) under the same id, **retrace** a wrong requirement link with its reason, or **consolidate** a duplicate into a survivor that keeps every reference. Nothing is deleted, and the history shows each change.

A round that went wrong before finalize can be reopened at analysis or procedures, or abandoned, always with a reason and without losing its files. Two rounds built in parallel on the same base can be compared read-only before you pick one (see Advanced).

Details: [`entrypoints/adr.md`](entrypoints/adr.md).

## How it works

<p align="center">
  <img src="docs/hiw.png" alt="Functional Test Designer: conceptual workflow" width="100%">
</p>

~~~text
start       (runtime)  scope → source roles → official identifiers → language → existing tests
reading     (readers)  native reading of each original → declared factual catalogs (reused when unchanged)
design      (model)    requirements → atomic claims → Acceptance TCs → frozen normative baseline
expansion   (model)    17 dimensions, operator mistakes, failures, existing tests, E2E journeys (add-only)
procedures  (model)    executable steps, semantic fixtures, pending items, automation metadata
finalize    (runtime)  8 gates → canonical state → HTML / JSON / Markdown → publication proof
~~~

Every model stage is validated by the runtime; an invalid stage is rejected with all detected problems at once. Design, Expansion, and Procedures are semantic reasoning stages — scripts that generate templated payloads are rejected.

- **Scope:** only selected sources; a directory is recursive only within itself.
- **Roles:** `FUNCTIONAL_AUTHORITY` (what must happen), `TECHNICAL_CONTEXT` (how users reach it), `IMPLEMENTATION_EVIDENCE` (what actually exists), and `TEST_ASSET` (existing tests challenge the new suite but are never authority).
- **Language:** the language of the functional authority unless explicitly overridden.

### Reading sources: native first, verified by the runtime

Reading and interpretation belong to the agent; verification belongs to the runtime. Readers (or you, in a sequential run) open each **original** with the host's own tools — native PDF/document readers and vision included — and declare how they read it: `method`, `COMPLETE`/`PARTIAL`, what was inspected and what was not seen. The runtime cannot see the page; it checks what it can: scope, digests, page counts, line ranges, that every file is accounted for, and that a declaration never contradicts the file (a PDF text layer alone is never a complete reading).

- **Formats:** text and code are read as they are. PDFs, images and office documents are always offered to a reader; whether they are read natively depends on the host, and a host that cannot open one reports it instead of pretending. FTD has no OCR of its own.
- **pypdf is optional:** when installed it extracts the PDF text layer used to verify excerpts and to index identifiers early. Without it — or for a scan with no text layer — the reader transcribes the authority, and its identifiers are indexed from that transcription.
- **Figures and tables:** content only a diagram, table or scan shows is recorded as a located `visual_fact`; Design must account for each one from the functional authority. A partially read authority stays a visible gap.
- **Cache and old runs:** a reused catalog must match the file's digest, role and reading policy; a PDF or image catalog from before v2.6.0 is read again, a text one is reused as `LEGACY_UNASSESSED`. Runs and outputs written by earlier versions still verify and render unchanged.

## Outputs

~~~text
./ftd-output/
|-- output/
|   |-- report.html            offline report: requirements, families, E2E, load, physical, chaos, all
|   |-- test-cases.json        index: requirements, coverage, gaps, gates
|   |-- test-cases/TC-XXX.json source of truth for each Test Case
|   |-- test-cases-md/         Markdown version of each Test Case
|   |-- organization.json      groups and execution order (references, no copies)
|   |-- execution-plan.md      each group with its cases in execution order
|   |-- questions.json
|   |-- chaos/<id>/            with /ftd-chaos
|   `-- azure/                 with /ftd-azure (and the /ftd-azure-publish plan)
|-- diagnostics/               with --diagnostics
`-- .ftd/runs/<run-id>/        private run state
~~~

## Security

- FTD reads only the sources you select and never executes their code.
- `/ftd-azure` never connects to anything. Only `/ftd-azure-publish --apply` writes to Azure DevOps, after an explicit target, a reviewed plan, and your approval. There is no delete operation.
- Azure credentials are used only at runtime (Azure CLI session, interactive Microsoft Entra login, or an environment variable you explicitly name) and are never persisted.

## Advanced

- Contracts and references: [`SKILL.md`](SKILL.md), [`references/workflow.md`](references/workflow.md), [`references/stage-contracts.md`](references/stage-contracts.md), [`references/output-contract.md`](references/output-contract.md), [`references/validation.md`](references/validation.md).
- Internal steps (`/ftd-gen` already orchestrates them; use these only for debugging):

~~~bash
python scripts/pipeline.py start --workspace <root> --source "docs/requirements.pdf=FUNCTIONAL_AUTHORITY" \
    --source "src=IMPLEMENTATION_EVIDENCE" --artifact-root <destination> --run-id <id>
python scripts/pipeline.py submit --run <run> --stage design --file design.json      # then expansion, procedures
python scripts/pipeline.py submit --run <run> --stage procedures --file procedures.json --check  # add --check to preflight a batch without recording it
python scripts/pipeline.py finalize --run <run>
python scripts/pipeline.py verify --run <run>
~~~

- Build the optional distributions (local files only; reproducible, with a SHA-256 manifest): `python scripts/build_dist.py runtime --output <folder>` writes `functional-test-designer-runtime-<version>.zip`; `python scripts/build_dist.py plugin --output <folder>` writes the `ftd-local` marketplace folder with the `ftd` plugin and the same tree as a zip.
- Optional offline configuration panel (one HTML file, no network) to choose a profile and copy the command: `python scripts/panel.py --output ftd-output/ftd-panel.html`.
- ADR rounds: `python scripts/adr.py reopen --adr-id <adr-id> --to <phase> --reason "<why>"`, `python scripts/adr.py abandon --adr-id <adr-id> --reason "<why>"`, and `python scripts/adr_compare.py --local <adr-id> --remote <adr-id>` (read-only comparison of two parallel rounds).
- Executor handoff: besides identity and lineage, it carries declared variant-matrix rows and the execution plan (recommended phases, mandatory predecessors), see [`references/execution-handoff.md`](references/execution-handoff.md).
- Validate and test:

~~~bash
python -m pip install -r requirements.txt
python scripts/validation.py <destination>/output --manifest <destination>/.ftd/runs/<run-id>/run-manifest.json
python scripts/benchmark.py packs           # six synthetic multi-domain packs
python -m unittest discover -s tests
~~~

## Limits

An executor can take a local handoff of the suite (identity, definition digest, eligibility, blockers and maintenance lineage): see [`references/execution-handoff.md`](references/execution-handoff.md). On request, a run can keep private snapshots of the exact sources it read, so its originals can be verified and recovered after the files change ([output contract](references/output-contract.md#source-snapshots-optional-private)).

FTD does not execute tests, create Shared Steps, globally index the repository, perform OCR, or delete/move anything in Azure DevOps during publication. Native reading of PDFs, images and office documents is as good as the host agent's own tools; the runtime records, but cannot verify, what a reader saw in a picture.

See also [`CHANGELOG.md`](CHANGELOG.md), the [migration guides](docs/migrations/README.md), and the [history](docs/history/v2.3-simplification-report.md).

## License and Attribution

The MIT license and required copyright notice are preserved in `LICENSE`. Adaptation details remain in `ATTRIBUTION.md`.
