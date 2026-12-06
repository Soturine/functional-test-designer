# v2.7.0 external research and adoption decisions

Read on 2026-12-06 from public pages only (READMEs, SKILL.md files, official docs). This research improves
FTD itself. It never overrides the authority a user selects for a real run. Each entry was checked against
what FTD already does, so nothing is adopted twice. **UNVERIFIED** marks what the pages did not show.
Pages that failed to load are listed at the end.

Decisions: **ADOPT** (take as is), **ADAPT** (take the idea, reshape it to FTD's contracts), **EXPERIMENT**
(try on fixtures, measure first), **REJECT** (does not fit, with the reason). No new dependency was added
as a result of this research.

## 1. Direct peers: skills that design test cases from requirements

| Project | What it does | Better or different from FTD | FTD already has | Decision |
|---|---|---|---|---|
| [saleem-daqa/qa-test-case-generation](https://github.com/saleem-daqa/qa-test-case-generation) (MIT, 3 commits) | Prompt-only skill. Turns requirements, mockups and live URLs into manual cases in a 12-column table. | A named dedup key (feature, role, preconditions, action, input category, expected result); near-variants become rows of one case's Test Data. A per-case origin tag (`Requirement`, `Mockup`, `Inferred QA Risk`). Read-only comparison against a live UI. | Origin tag is already covered by `test_basis` (ACCEPTANCE / DERIVED / CHARACTERIZATION / EXPLORATORY). Advisory `merge_candidates` group cases by actor + state + trigger. | **ADAPT** the dedup key as an *advisory* duplicate signal for maintenance: same actor, state, trigger **and** failure domain → consolidation candidate (see §6, defect G). **EXPERIMENT** live-UI observation, only as implementation evidence that never becomes a selector. |
| [andifajriimaf/qa-testcase-skill](https://github.com/andifajriimaf/qa-testcase-skill) (MIT, 12 commits) | PRD → JSON suite → CSV + coverage report. Validator is stdlib-only and writes nothing on error. | Coverage report lists required case types with zero cases as warnings, and lists domain checks (money, idempotency, timeout) as *manual reminders, not obligations*. | 17 dimensions with mandatory zero-result justification; gap metrics; write-nothing-on-reject. | **REJECT** as a change (FTD is stricter). Keep the "reminder, not obligation" phrasing as a reference for Chaos seeds. |
| [jishavikram/agentskillsqa](https://github.com/jishavikram/agentskillsqa) (MIT, 2 commits) | Test-plan writer from a company template; missing details become `TBD` questions. | Test plan document, not cases. | Questions with blocking impact. | **REJECT** (scope). |
| [thetestingacademy/test-plan-generation](https://qaskills.sh/skills/thetestingacademy/test-plan-generation) (MIT, v1.0.0) | IEEE-style plan, EP/BVA/decision tables, risk = likelihood × impact. | Numeric risk score. Its own sample table computes the score wrongly (1 × 4 shown as 8), which shows why arithmetic must be checked by code. | Priority with mandatory reason, impact-based. | **EXPERIMENT** an optional likelihood × impact pair beside priority, computed by the runtime, never by the model. Not in v2.7.0. |
| [ssdeanx agentstack test-cases](https://www.skills.sh/ssdeanx/agentstack/test-cases), [tercel spec-forge test-plan](https://skills.sh/tercel/spec-forge/test-plan-generation) | PRD → Markdown cases / IEEE 829 plan. Most content UNVERIFIED (truncated pages). One trust audit **Fail** on agentstack. | — | — | **REJECT** (not enough verifiable content). |
| [TestingDojo Claude Code setup](https://dev.to/abigail_armijo/how-i-set-up-claude-code-as-my-testing-toolkit-issue-fixes-pr-reviews-and-skills-for-test-case-5db) (MIT) | Creates/updates ADO manual cases from a story through the Azure DevOps MCP; preview or before→after diff approved before any write. | Explicit create vs **update** mode with a diff before writing; rules against assertion-only steps and the `|` delimiter in step text. | Approval-gated publish, before/after per field in ADR, abstract-action/observation gates. | **ADOPT** a delimiter check is unnecessary (FTD writes steps as XML); **ADAPT** the before→after preview: v2.7.0 maintenance reports show the changed fields of every corrected, retraced and consolidated case. |
| [QuAIA / agentic-qa-framework](https://github.com/partarstu/agentic-qa-framework) (AGPL-3.0, 27 commits) | Multi-agent Jira/Zephyr/Xray flow: review requirements, design one case per acceptance criterion, iterate review/fix, publish automatically. | Similarity shortlist (≥ 0.85) + LLM judge against existing cases before writing, informational only. Review loop with explicit stop reasons (`converged`, `iteration_limit`, `no_progress`). Per-agent model/version logged. Publish resumable without double writes. | Deterministic gates instead of LLM review; approval before every write; revision checks. | **ADAPT** durable per-operation receipts for Azure apply (FTD-I08; deferred, see gap matrix). **ADAPT** provenance stamping (FTD-I01, done in v2.7.0). **REJECT** automatic publication and LLM-judged gates. |
| [MicrosoftDocs agent-skills azure-test-plans](https://skills.sh/microsoftdocs/agent-skills/azure-test-plans) | Reference skill that looks up Azure Test Plans limits and docs live. | — | — | **REJECT** (no design capability; useful only as reading material). |

The peers are small and young. None of the verifiable ones keeps an approved baseline, maintains a suite
incrementally, separates source authority from evidence, or validates semantics with deterministic gates.
Two ideas are worth taking: an advisory duplicate signal tied to an explicit consolidation, and a before→after
preview of every maintenance change. Both are part of v2.7.0.

## 2. Methods and frameworks

| Reference | Relevant finding | Decision |
|---|---|---|
| [BMAD TEA](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise) (MIT, v4.x) | Risk-based design (probability × impact, P0–P3), trace matrix with a PASS / CONCERNS / FAIL gate, **waivers recorded separately**. Docs say generated tests "still need review". | **ADAPT** the separately recorded waiver idea: v2.7.0 records every removed requirement link with its reason instead of dropping it silently. |
| [BMAD manual-testing](https://github.com/bmad-labs/skills/tree/main/skills/manual-testing) (MIT) | A harness gate before authoring: can the agent control and observe the product? `NOT RUN` kept distinct from PASS. Section on updating tests after feature changes. | Already equivalent: FTD's `MISSING_EXECUTION_SURFACE`, readiness ≠ execution. **No change.** |
| [Playwright Test Agents](https://playwright.dev/docs/test-agents) | Planner → generator → healer; spec ↔ test linkage by header. The healer may **skip** a test it believes is broken. | **ADAPT** the spec ↔ test linkage for the FTE handoff (stable case key + definition digest). **REJECT** any skip/heal that changes an oracle: FTE must report discrepancies. |
| [OpenSpec](https://github.com/Fission-AI/OpenSpec) (MIT) | Changes are deltas in `changes/<name>/` and archived when applied. | Already equivalent: ADR rounds are immutable deltas over a frozen suite. **ADAPT** the vocabulary of typed change intents (§9 of the directive). |
| [GitHub Spec Kit](https://github.com/github/spec-kit) (MIT) | `[NEEDS CLARIFICATION]` markers and checklists, enforced only by the model. | FTD already enforces this deterministically (Questions, unknowns, readiness). **No change.** |
| [NIST ACTS](https://csrc.nist.gov/projects/automated-combinatorial-testing-for-software) (public domain, Java) | t-way covering arrays; constraints need the advanced version. | **EXPERIMENT** later for DECISION_TABLE dimensions. Java dependency rejected for the runtime. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Example database replays past failures. | **ADAPT**: the v2.7.0 regression tests pin every reproduced defect (A–G) with its fictional fixture. |
| [Schemathesis](https://github.com/schemathesis/schemathesis) (MIT) | Baseline file: fail CI only on new failures; per-failure replay command. | Already equivalent in spirit: frozen v2.4.2 firewall. **No change.** |
| [Kiwi TCMS](https://github.com/kiwitcms/kiwitcms) (GPL-2.0) | Plan / case / run model. | **REJECT** code reuse (license); reference only. |
| [Promptfoo](https://github.com/promptfoo/promptfoo) (MIT) | Deterministic and model-graded assertions; red teaming. | **REJECT** model-graded pass/fail gates. **EXPERIMENT** for agent-level dogfood comparisons, outside the runtime. |
| [Agent Skills spec](https://agentskills.io/specification) | `name` ≤ 64, `description` ≤ 1024 chars, SKILL.md < 500 lines, references one level deep. | FTD complies (SKILL.md 175 lines). `tests/test_docs.py` already checks frontmatter. **No change.** |
| [Anthropic skill-creator](https://github.com/anthropics/skills) | With-skill vs without-skill (or old-skill) baselines, objective assertions, mean ± stddev, trigger evals with near-miss negatives. | **ADOPT** as the method for the A/B/C dogfood comparison; v2.7.0 runs it only partially (see qualification). |
| [Superpowers](https://github.com/obra/superpowers) (MIT) | "No completion claim without fresh verification evidence"; failing test first. | **ADOPT** as working practice: every defect fix in v2.7.0 starts with a test that fails on v2.6.0. |

## 3. Azure DevOps facts used

From the [link type reference](https://learn.microsoft.com/en-us/azure/devops/boards/queries/link-type-reference?view=azure-devops):
`Microsoft.VSTS.Common.TestedBy-Forward` ("Tested By") and `Microsoft.VSTS.Common.TestedBy-Reverse` ("Tests").
From [create test cases](https://learn.microsoft.com/en-us/azure/devops/test/create-test-cases?view=azure-devops):
static, requirement-based and query-based suites; creating a case inside a requirement-based suite links it to
the backlog item. The Test Plans REST 7.1 reference page returned 404, so request shapes for requirement-based
suites and plan creation are **UNVERIFIED** and FTD-I05/I06 link publication stays deferred.

## 4. Not read

`shellyyang1989/ai-skills` (404), `ntaksh42/agents azure-test-plans` (404), `testsmith-ai` (bot challenge),
Tesbo (403), arXiv 2606.06563 survey (PDF not decodable). Nothing is claimed about them.
