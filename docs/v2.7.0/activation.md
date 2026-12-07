# Activation and efficiency audit (v2.7.0)

Trigger: a reviewer put FTD next to other skills and the host model chose another skill. A host
chooses from each skill's **name and description only**, so this audit looks there first, then at
code duplication, dead code and gate cost.

## 1. Why FTD lost the selection

v2.6.0 showed the host two weak signals:

1. **`SKILL.md` description** (639 chars) listed internal mechanisms — "atomic normative coverage",
   "existing-test challenge", "/ftd-chaos pass over a finalized run", "never a full regeneration" —
   and never said *generate test cases from a PRD / user stories*, which is how users ask.
2. **Command wrappers** (`.claude/commands/ftd-*.md`) had no frontmatter, so the host listed
   `ftd-gen` as "Follow `entrypoints/gen.md` and delegate to the functional-test-designer shared
   core…" — no hint of when to use it.

## 2. Blind selection proxy

Method (adapted from Anthropic skill-creator trigger evals): a fresh agent receives a catalog of 9
skills (name + description) and 20 requests, and picks one skill or `none` per request, judging
from descriptions only. The catalog holds FTD plus **paraphrased** descriptions of the comparable
skills found in [research.md](research.md) (`qa-test-case-generation`, `qa-testcase-skill`,
`test-plan-generation`) and near-miss skills (unit tests, Playwright, API/Postman, an executor,
code review). Each variant ran in two shuffled catalog orders. Inputs are in
[`tests/fixtures/activation/`](../../tests/fixtures/activation/).

| Set | Variant | FTD chosen when it fits | False FTD picks on near-misses |
|---|---|---|---|
| Design set (20) | v2.6.0 description | **7/12** (both orders) | 0/8 |
| Design set (20) | v2.7.0 description | **12/12** (both orders) | 0/8 |
| Held-out set (12, written after the new description) | v2.6.0 | 6/7 (both orders) | 0/5 |
| Held-out set (12) | v2.7.0 | **7/7** (both orders) | 0/5 |

v2.6.0 lost the plainest requests — "Gere os casos de teste para esse PRD", "user stories → test
cases with steps", "negative and boundary scenarios for this spec", "test cases from this
screenshot", "Jira acceptance criteria → QA scenarios" — to skills whose description simply says
that. It kept requests that name traceability, Azure DevOps, existing tests or an ADR.

**Limits.** One model family (the one running this session), 4 runs per variant, paraphrased
competitor descriptions, and a proxy, not the host's real skill router. The design set was seen
before the new description was written; the held-out set was not. Treat this as directional
evidence, not a statistical claim.

## 2b. Real selection in Claude Code

The proxy was then replaced by the host's own router. Each variant was installed in a **fresh
project** (`.claude/skills/` and `.claude/commands/`) beside six competing skills, chosen because
their descriptions overlap FTD or sit next to it: two public test-case generators, a test-plan
creator, a browser-testing skill, a test-quality auditor and a test executor. Each of 32 requests
(19 that fit FTD, 13 near-misses: unit-test code, Playwright scripts, running tests, code review)
went to `claude -p` with only the `Skill` tool, project settings only, no MCP servers and one turn;
the skill the model invoked was recorded. "FTD" counts the skill and its `/ftd-*` commands.

| Model | Variant | Requests that fit FTD routed to FTD | Lost to a competitor | Near-misses routed to FTD |
|---|---|---|---|---|
| Sonnet 5.5, 2 repeats | v2.6.0 | 21/38 | 9 | 0/26 |
| Sonnet 5.5, 2 repeats | v2.7.0 first draft | 13/38 (the skill itself was not listed) | 17 | 0/26 |
| Sonnet 5.5, 2 repeats | v2.7.0 | **32/38** | 1 | 0/26 |
| Opus 5.5, 1 repeat | v2.6.0 | 14/19 | 3 | 0/13 |
| Opus 5.5, 1 repeat | v2.7.0 | **17/19** | 2 | 0/13 |

The remaining misses are requests that mention an attachment that is not there, or give no source
at all; the model then answers directly (`none`), which is reasonable.

**Defect found only by the real run.** The first v2.7.0 description contained `"plano de testes"):`
followed by a space, which YAML reads as a mapping. The host silently dropped the skill from the
model's list (only the `/ftd-*` commands stayed visible), and four command wrappers had the same
problem. The descriptions were rephrased, and
[`tests/test_activation.py`](../../tests/test_activation.py) now parses every frontmatter with a
real YAML parser and rejects `": "` and `" #"` inside values.

**Limits.** One host (Claude Code CLI), two models, 32 requests, competitor skills at their public
versions of 2026-12-06. Other hosts are NOT_RUN.

## 3. Changes

- `SKILL.md` description rewritten (900 chars, limit 1024): what it produces, when to use it in
  users' words (EN + PT: "casos de teste", "cenários de teste", "plano de testes"), the outputs, and
  an explicit boundary ("Not for writing unit-test code, running or fixing tests, or code review").
- Every `.claude/commands/ftd-*.md` has a when-to-use `description` frontmatter. The body line
  that points at the entrypoint is unchanged.
- [`tests/test_activation.py`](../../tests/test_activation.py) pins the limits, the trigger
  vocabulary, the boundary and the wrapper descriptions.

## 4. Context cost

| File loaded | v2.6.0 | v2.7.0 |
|---|---|---|
| `SKILL.md` | 28 903 chars, 175 lines (~7k tokens; Agent Skills guidance is < 5k) | 23 961 chars, 152 lines |

The Chaos, `/ftd-azure`, `/ftd-azure-publish` and ADR sections repeated their entrypoint files.
They are now short sections that keep every hard rule (local-only `/ftd-azure`, explicit and
approval-gated publication, `PUBLISH <project> / <plan>`, no deletes, ADR authority) and point to
the entrypoint, which the agent reads before running that command (progressive disclosure). The
few rules that existed only in `SKILL.md` were first moved into `entrypoints/chaos.md`,
`entrypoints/adr.md` and `entrypoints/azure-publish.md`. A typical generation still also reads
`references/workflow.md`, `stage-contracts.md` and `method.md` (~62k chars); trimming those needs a
measured dogfood and is deferred.

## 5. Duplicate and dead code

Found by AST scan of `scripts/` (unreferenced top-level names; byte-identical function bodies):

| Finding | Action |
|---|---|
| `_text` identical in 5 modules | One `common.text`; modules alias it. |
| `state_contract` identical in `azure_export.py` and `procedures.py`; `STATE_CONTRACTS` vocabulary unused | One implementation in `procedures.py`, using the vocabulary. |
| `common.raise_if`, `workflow.persist_clarifications` never called | Removed. |
| `_canonical_digest` in `azure_publish.py` (semantic fingerprint) vs `challenge.py` (file digest) | Kept: same name, different contracts. Noted for a later rename. |
| `render.read_json` rejects a BOM, `common.read_json` accepts it | Kept (render reads only its own outputs). Noted. |
| Unused vocabularies `adr.STATES`, `DECISION_STATUSES`, `CORE_EXECUTION_TAGS`, `READING_STATUSES`, `SNAPSHOT_KINDS` | Kept as documented vocabularies; no behavior. |

## 6. Gate cost and false rejections

A complete synthetic run (start, design, expansion, procedures, finalize with the 8 gates, render
and manifest) takes **≈ 1.0 s** (`erp-sales-orders` 0.99 s, `iot-line-monitoring` 1.09 s, cProfile,
Windows, Python 3.12). Finalize validates three times (~0.1 s each): redundant but immaterial. The
runtime is not the bottleneck; the agent's context and resubmission loops are.

One **false rejection** was found and fixed: re-validating an unchanged, canonically accepted
oracle with the ADR compound-outcome check rejected a CORRECT that did not touch the oracle. Fields
a typed patch leaves untouched are now carried, not re-judged; a changed oracle is still checked in
full.
