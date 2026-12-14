# v2.8.0 candidate — disposition ledger and qualification

**Status: APPROVED WITH LIMITATIONS (candidate).** The independent final review follows the three engineering rounds:
- implementation (round 1);
- audit, dogfood with holdout and qualification (round 2);
- final engineering and qualification (round 3: semantic quality, published case context, a named firewall allowance, performance).

`VERSION` stays `2.7.0`. The version bump, tag and release wait for review. No real Azure call was made: it was not authorized and not required.

- Baseline: `v2.7.0` = `main` = `develop` = `ca67230`. Branch: `feat/v2.8.0-adaptive-design-maintenance`, PR #7.
- Sources reconciled, cherry-picked here with their authorship:
  - PR #5: [ADR dogfood findings](../history/adr-maintenance-dogfood-findings.md), [hardening plan](../history/adr-maintenance-hardening-plan.md), [publication follow-up](../history/adr-maintenance-publication-followup.md);
  - PR #6: [API proposal](../history/api-test-design-proposal-20261211.md);
  - [adaptive assurance research](../ADAPTIVE_ASSURANCE_RESEARCH_20261207.md).
- No subagent was used. Every publication test and the dogfood use the in-memory fake Azure.

## Disposition

States:
- `IMPLEMENTED` — qualified by a regression test;
- `ALREADY_MET` — with evidence;
- `CONSOLIDATED` — merged into another item;
- `REPLACED` — met by a different mechanism than proposed;
- `NOT_APPLICABLE`;
- `DEFERRED` — with a reason;
- `BLOCKING` — none.

| Item | State | Evidence / reason |
| --- | --- | --- |
| DF-01, DF-02, DF-19 (H01) | IMPLEMENTED | The root is derived from where the run is. The runtime fails closed outside `<root>/.ftd/runs/<id>`, or through a link that leads out. Writes are atomic: outputs, the HTML report, per-case Markdown, the challenge plan, manual-import files and the shared text cache. `tests/test_root_isolation.py`: the v2.7.0 scripts fail 7/7. |
| DF-03, DF-17 (H02) | IMPLEMENTED | Losing the last ACTIVE witness is refused, unless an APPROVED decision removes the rule or a Question names both the requirement and the case. An allowed loss is `uncovered` and never credited. A withdrawn claim can be restored (`RESTORED`). A round that answers the awaited Question must restore a witness or cite the removing decision. Consolidation moves the witness to the survivor. Round 3: a case only *anchored* to a claim (its basis observes nothing) never witnesses it, so passing within a limit no longer credits the refusal beyond it (§6.2). `tests/test_adr_hardening.py`. |
| DF-08, DF-18 (H06) | IMPLEMENTED | `oracle_step` is patchable. An inherited observing step moves only when it is word-for-word unique. A dropped mapping is announced (`CLAIM_MAPPING_DROPPED`). `claim_steps` credits each claim to the step that observes it. |
| DF-04 (H03) | IMPLEMENTED | A stage on a retired case is refused, and so is a changed component whose journey is not listed. A REVIEW_ONLY / AFFECTED_NO_CHANGE journey must give `stage_reviews`. |
| DF-06 (H05) | IMPLEMENTED | Typed `restoration`, validated against `cleanup`. Two warnings, not refusals, because whose state a write touches is a judgement: `SHARED_RESET_AS_SELF_CLEANING`, and in round 3 `READ_ONLY_WITH_TRACE` (a refused change can still write a log, audit or history entry, §6.5). `tests/test_restoration.py`. |
| Coherence after ADR (§6.3) | IMPLEMENTED | A kept case whose title, objective or expected results still state a value the round's decision changes (an `ORACLE_LITERAL` of the previous authority missing from the new one) is refused. The way out is to UPDATE it, or to list it in `keeps_literals` with a reason. The holdout hit exactly this (TC-002 and TC-003 kept "24"). `StaleWordingTests`. |
| DF-05, DF-23 (H04); §6.1, §6.4 | REPLACED by guidance + controls | Per the finding's own advice, there is no keyword classifier. `references/method.md` has a reviewer self-check covering causality, reachable observation, transient vs persistent observation, file contents, the real user path and variants instead of a direct URL, controlled concurrency, honest restoration, witnesses and stale wording. Navigation and causality are semantic and stay the agent's judgement. |
| Lexical heuristics (§6.6) | IMPLEMENTED | Calibrated in `tests/test_heuristic_calibration.py` (en/pt/es):<br>• **Oracle overlap:** 4 of 10 valid concrete oracles were refused at 0.4. They are recoverable with `oracle_alignment`, which now counts only when it names both what the step shows and what the oracle requires. A generic sentence is not evidence. A convincing but wrong statement that does name both sides passes and is surfaced (`ORACLE_ALIGNED_BY_AGENT`), never approved.<br>• **Contradiction:** an oracle step worded like the designed oracle (symmetric overlap ≥ 0.8) but negated is refused, whatever the alignment says. Containment overlap first refused a correct paraphrase ("no membership is created" / "EMAIL_OLD is absent from the member list"); now jaccard.<br>• **ALREADY_COVERED:** correct coverage worded differently is credited by a grounded `coverage_alignment` (`COVERAGE_ALIGNED_BY_AGENT`); an opposite outcome is never excused.<br>• **Negation:** read in the run's language. The holdout exposed Portuguese "no" (em + o) counted as a negation.<br>• **Compound claims:** English now knows "mark" and "sent" like Portuguese.<br>• **Prose:** interval and inch notation are no longer broken prose. |
| DF-07 | DEFERRED | Readiness, automation readiness and execution are separate fields, and readiness reasons say whether they block execution or only automation. Fixture availability states and alias namespacing need a schema decision with FTE. |
| DF-09 | IMPLEMENTED | `pipeline.py submit --check` validates and records nothing (byte-identical run directory, tested). |
| DF-10 | IMPLEMENTED | `effective_*` ADR totals; the round's own counts are labelled; the unchanged-case check is linear. |
| DF-11, DF-14, DF-16 (H08) | IMPLEMENTED | `--adr <id> --selection effective`. Retired cases are listed and never deleted. `tests/test_azure_effective.py`. |
| DF-13 | IMPLEMENTED | `--layout root-only`. |
| DF-15 | IMPLEMENTED | `--verify` checks every managed field and the full expected membership, flags stale FTD tags and duplicate `ftd-key` holders, and reports INCOMPLETE for unpublished cases. The journal and lost-response adoption have been ALREADY_MET since v2.7.0. |
| DF-21, DF-22, DF-24 | CONSOLIDATED into `--case-context` + one named allowance | Opt-in `--case-context` now carries: priority rationale, what is missing before execution (blocks execution or only automation), the Findings that name the case, and its source evidence. `--question-details` carries Question bodies and blocking state. Together the Azure case can be understood without the HTML (§7). Defaults stay byte-identical. The pt-BR "Coverage points" label is localized under a named v2.4.2 allowance (see below). Still English: the Azure description headings, because localizing them would re-UPDATE every published pt-BR case. That stays DEFERRED until a user asks, and can then be tied to an opt-in. |
| Question disposition in Azure (§7) | IMPLEMENTED for current open Questions | Both ADR selections support opt-in `--question-details`. Publication uses the selected effective state, follows both case references and the Question's own links, and excludes resolved Questions from the open list and blocking refs. Partly answered Questions stay open. Published history and a suite-level register remain deferred under DF-24. |
| DF-12, DF-20 | DEFERRED | Resumable semantic review needs a review-state contract. It was not built without a consumer. |
| FTD-API-01/02/03/05/07/08 (PR #6) | IMPLEMENTED as guidance | "API and event surfaces" in `references/method.md`. `request_contract` is unchanged. The responsibilities stay split: PBD (product authority), FTD (design), FTE (execution), Assertiva and Derivanta (not touched). |
| FTD-API-04/06 | DEFERRED | The proposal asks for the sidecar and tool exports only on demonstrated demand with a proven lossless subset. |
| FT-01…05 (research) | FT-01…03 exercised by the dogfood; FT-04/05 as DF-05 above | |
| FTD-I04, FTD-I09 | NOT_APPLICABLE to this round | Unchanged since v2.7.0. |

### Named firewall allowance (§8)

The v2.4.2 baseline (`tests/fixtures/regression-baseline.json`) was not re-recorded. `tests/regression_snapshot.py` declares `INTENDED_RENDER_CHANGES`: one entry, `since: v2.8.0`, reason "pt-BR coverage points label localized". It has exactly two forms, `- Pontos de cobertura: ` and `<dt>Pontos de cobertura</dt>`.

Before a rendered Markdown or HTML file is digested, those forms are put back to the frozen English. Every other byte, every JSON document, Azure field and package digest is still compared as it was.

With the allowance disabled, the snapshot differs in exactly 23 digests: the 21 per-case Markdown files and the 2 HTML reports of the two pt-BR packs (aerospace-inspection, logistics-storage). Nothing else differs: no JSON, Azure field or other pack. With it, the firewall passes. That proves the label is the only difference.

`IntendedRenderChangeTests` checks three things: the localized output; that English keeps the frozen label; and that the allowance reverts nothing but its exact forms (case, context and neighbouring labels untouched).

## Retrospective audit (rounds 2 and 3)

| Question | Result |
| --- | --- |
| `verify_publication` covers all links and fields, pre-existing placements, unchanged cases and no-op syncs | **Defect, fixed (r2).** A removed member, a stale `FTD_STATUS` tag or a duplicate key could read VERIFIED. |
| Conflicts and unpublished cases never VERIFIED | **Defect, fixed (r2).** Now INCOMPLETE. |
| Witnesses need a real observation | **Defects, fixed.** A withdrawn canonical case could never witness again (r2). A case only anchored to a claim counted as its witness (r3). |
| Coherence of kept cases after a rule change | **Defect, fixed (r3).** A kept case could still state the old value. |
| E2E review proves the stages | **Defect, fixed (r2).** `stage_reviews` are required. |
| Lexical refusals of correct text | **Defects, fixed (r3).** Oracle polarity on paraphrases, Portuguese "no", differently worded coverage. Each is now a calibration case. |
| Isolation of every writer | **Defect, fixed (r2).** |

## Dogfood with holdout

Two synthetic domains, written for this work:
- **library-loans** (en) is the development domain;
- **clinic-appointments** (pt-BR) is the holdout, written after the round 2 implementation and used to tune nothing.

Every stage payload was authored natively by the agent (Claude, this session) from the sources. Each domain went through generation, finalize, render, Azure export, one ADR round (CHANGES) and effective publication to the fake Azure with `--verify`.

This is **not an independent semantic review**: the reviewer of the procedures is the same model that wrote them, and the payloads are fixed. No independent reviewer (another person or another model) was available in this session.

Round 3 re-ran both domains on the final code:

| | library (dev) | clinic (holdout) |
| --- | --- | --- |
| Generation | accepted, no warnings | accepted, no warnings, after the negation fix. Before it, the final code refused T5 ("…criada **no** novo horário…") as contradicting its oracle: a false positive found by the holdout. |
| ADR round as authored in round 2 | accepted | **refused, correctly:** TC-002 and TC-003 kept stating "24" after D1 changed the notice period |
| ADR round with the two cases UPDATEd (`clinic-fixed`) | — | accepted |
| Effective publication + `--verify` | VERIFIED 7/7 cases, 7/7 placements | VERIFIED 7/7, 7/7 |
| Authored payload size (chars/4 estimate, not measured tokens) | about 6.4k tokens | about 6.0k tokens |

Seeded controls on the dev domain, final code. NC = must be refused or flagged; PC = must be accepted.

| Control | v2.7.0 | Candidate |
| --- | --- | --- |
| NC-A ADR rewords the sole witness's step without revalidation | accepted (silent loss) | refused: last witness |
| NC-B journey component changed, journey not listed | accepted | refused |
| NC-C journey kept with a bare REVIEW_ONLY | accepted | refused: `stage_reviews` |
| PC-C′ journey kept with `stage_reviews` | accepted | accepted |
| NC-D generation oracle step observes something else | refused | refused |
| NC-E READ_ONLY case that lists cleanup | not expressible | refused |
| PC-F valid concrete oracle in other words (+`oracle_alignment`) | refused (false rejection) | accepted, warned |
| NC-G shared reset declared SELF_CLEANING | no signal | warned |

## Qualification

Round 3 code `7d4ed52`, Windows 10, Python 3.12.6. Exit codes were captured from each command itself, never through a pipe. The independent review evidence appears below.

| Gate | v2.7.0 (`ca67230`) | Candidate |
| --- | --- | --- |
| `python -X utf8 -m unittest discover -s tests` with pypdf 6.15.0 | 711 OK (414 s) | **781 OK**, exit 0 (524 s) |
| Same suite with pypdf absent (`sys.modules["pypdf"] = None`, so `find_spec` returns None, as on a machine without it) | — | **781 OK, 4 pypdf-only tests skipped**, exit 0 (524 s) |
| `scripts/benchmark.py packs` | 6/6 PASS | 6/6 PASS, exit 0 |
| v2.4.2 firewall (packs, Azure fields, package digest, rendered outputs) | PASS | PASS, with the one named render allowance above |
| v2.6.0 baseline | PASS | PASS. The named intended differences are the `uncovered` disposition on CP-002 (authorized by ADR-007) and the additive `effective_*` metrics. |
| Skill activation, installation layout and FTE/PBD handoff contracts (`test_activation`, `test_handoff`, `test_native_first`) | PASS | PASS (inside the suite) |
| Multi-round ADR and simulated Azure (`test_adr*`, `test_azure*`, fake Azure) | PASS | PASS (inside the suite) |
| Seeded controls and holdout dogfood | — | as tabled above |
| CI on PR #7 (Ubuntu and Windows, Python 3.12, with pypdf) | — | PASS on `7d4ed52` |
| Other Python versions, macOS | — | NOT_RUN |
| Independent semantic review | — | NOT_RUN in round 3. See the independent final review below. |
| Real Azure | NOT_RUN | NOT_RUN (not authorized) |

The first no-pypdf attempt in round 3 is invalid: 3 failures and 5 errors, exit 1. It blocked pypdf with a stub package that raised on import. `find_spec` still found that stub, so the pypdf-only tests ran instead of skipping. Blocking it as above, which is the same method as round 2, gives the result in the table.

## Performance

Measured on the same machine, as the median of 3 runs over the same payloads:

| | v2.7.0 library / clinic | Candidate library / clinic |
| --- | --- | --- |
| Generation (design → finalize) | 0.549 s / 0.497 s | 0.547 s / 0.535 s |
| Render | 0.289 s / 0.235 s | 0.271 s / 0.251 s |
| ADR round (analysis → finalize) | 0.249 s / 0.228 s | 0.263 s / 0.230 s |
| Publication planning, 4000 cases × 40 suites | 0.598 s | 0.195 s (indexed by export key) |

A round 3 profile (cProfile) of one full dev-domain drive took 2.22 s in all. It covered generation, render, export, an ADR round, publication and verify.

- **File I/O dominates:** 890 opens account for 0.75 s on Windows; that is filesystem cost, not FTD logic.
- **`file_digest`:** 406 integrity re-hashes, 0.37 s cumulative. Caching them by mtime and size would weaken tamper detection, so they are kept.
- **JSON Schema validation:** about 0.21 s.

No algorithmic hotspot remains. Runtime cost is unchanged within noise, so the cost that matters is agent rework and tokens. In the holdout, the rework the runtime caused was:
- one unclear message, fixed in r2;
- one lexical coverage refusal, now recoverable with `coverage_alignment`;
- one false contradiction, fixed in r3.

## Independent final review

Reviewed PR [#7](https://github.com/Soturine/functional-test-designer/pull/7) at `42a1b06` against `v2.7.0` (`ca67230`), [#5](https://github.com/Soturine/functional-test-designer/pull/5) and [#6](https://github.com/Soturine/functional-test-designer/pull/6). Confirmed the earlier Ubuntu and Windows CI results against the runtime commit `7d4ed52`. The PR #6 contract remains guidance in `references/method.md`, including the boundaries for tool exports and execution.

| Existing item | Independent finding and disposition |
| --- | --- |
| Lexical heuristics (§6.6) | Fixed false contradictions from negative concord in pt-BR and Spanish, and counted negation outside quoted text. Multiple markers now leave polarity undetermined. `coverage_alignment` can bridge differing expected wording only when actor, state, trigger and failure domain already align. Controls cover equivalent negative concord, direct contradictions and an incompatible trigger. The heuristic can still miss contradictions involving scope, reordered clauses, paraphrases or changed literals. Shared tokens alone can also support an incorrect alignment. Review the action, the actual observation and its authority. |
| DF-03/08/17/18 | A claim used to retain credit when the action changed but its expected text was copied. ADR inheritance now requires the same procedure steps or a uniquely matching action and expected result. Explicit `claim_steps` and ADR revalidation require a step with an expected result. These structural controls still need source-based review of the actual action and assertion. ADR decision-level coverage groups can contain several claims and require semantic review of the individual claim dispositions. |
| DF-11/14/15/16 | ADR publication now reuses the canonical write journal and checkpoints lineage with each synchronized case. The effective-suite test loses a CREATE response, rejects reapplying the old plan, adopts the same remote item on reprepare and reads back the complete suite. A selected older round cannot overwrite a mapped case whose published round lies outside its lineage. Read-back verifies expected memberships and reports unpublished cases; additional unrelated memberships remain permitted by the non-destructive contract. |
| DF-21/22/24 | Both ADR selections now accept `--case-context` and `--question-details` during prepare through the CLI and host dispatcher. The plan binds those options to the package digest. The effective-suite regression applies the change to already published cases, compares fields and identities, reads back the updated descriptions and checks that another prepare is a no-op. The synchronized definition keeps its execution-history protection for later semantic changes. Azure heading localization and publishing resolved Question history remain deferred. |
| DF-01/02/19 | The qualified relocation and link checks cover the normal CLI/dispatcher paths and linked top-level artifact folders. Direct Python callers must pass a run path already resolved by `pipeline.resolve_run`. This is a local artifact layout contract, not containment for arbitrary linked descendants or concurrent untrusted writers. |

### Independent semantic reading of the synthetic scenarios

Reopened the source and authored payloads for both domains and read each canonical and ADR procedure against them. Replayed the existing synthetic fixtures. Library and the corrected clinic holdout each reached `VERIFIED` for 7 cases and 7 placements on the fake Azure. The original clinic round was refused for the stale 24-hour statements in TC-002 and TC-003.

- **Library.** The limit test seeds five active non-overdue loans so the sixth attempt reaches the intended rule. The neighboring positive control and overdue case cover separate reasons. Several procedures assert facts that their named screen does not establish, such as copy availability while looking only at the member's active loans. The return can restore availability and still leave a loan-history entry. Fixture reset or an explicit observation would make the procedure repeatable and auditable when those states matter.
- **Clinic.** The ADR covers acceptance at 13 hours, rejection at 10 and the unchanged 3-day path. It leaves the exact 12-hour boundary unobserved. The 13-hour case checks the cancellation state, while the assertion that the slot became free requires a further calendar observation. The rescheduling journey's cleanup cancels the replacement but does not restore its original appointment. Treat these as limits of the synthetic procedure evidence under DF-05/06/07/23, and review clock control, persistence and restoration before execution.

The synthetic results qualify artifact generation, ADR maintenance and publication, with the semantic limits above. Real Azure, macOS and Python versions other than 3.12 remain outside the evidence. Fixture availability, localized Azure headings and a published suite-level register keep their existing dispositions.

The final review reran all six domain packs and the two frozen regression baselines (10 tests). Candidate-specific cases are in `test_adr_hardening`, `test_azure_effective`, `test_azure_publish`, `test_expansion` and `test_heuristic_calibration`. The [PR checks](https://github.com/Soturine/functional-test-designer/pull/7/checks) record CI against the reviewed head.

## Final release

The independent review closed the version. No further development, audit or refactoring was done: the release round only bumped `VERSION` to 2.8.0, finalized the changelog, the READMEs and the migration guide, and added the [release notes](release-notes.md). This ledger, the evidence and the historical baselines are otherwise unchanged.

| Gate | Result on `f7474ea` (runtime identical to the reviewed `aed2c6c`; only version and documentation differ) |
| --- | --- |
| `unittest discover -s tests` with pypdf 6.15.0 | **787 OK**, exit 0 (449 s) |
| Same suite with pypdf absent | **787 OK**, 4 pypdf-only tests skipped, exit 0 (408 s) |
| `scripts/benchmark.py packs` | 6/6 PASS, exit 0 |
| v2.4.2 firewall and v2.6.0 baseline | PASS, run again after the version bump (the generator stamp does not enter either baseline) |
| CI (Ubuntu and Windows, Python 3.12) | PASS on `f7474ea` |
| Version consistency | `common.VERSION` and the generator stamp read `2.8.0`; remaining `2.7.0` mentions are historical statements ("added in v2.7.0") and the v2.7.0 records |

The tag `v2.8.0` and the GitHub release point at the final commit of the branch, which adds this section. The commit hash, the tag and the release URL are recorded on PR #7 and in the release itself, because a commit cannot contain its own hash.

Known limitations are those of the independent final review above, and the *Known limits* of the release notes: heuristic signals are not proofs; structural coverage checks need source-based review; root isolation is a local layout contract; real Azure, macOS and Python versions other than 3.12 are outside the evidence. Deferred: DF-07, localized Azure headings, a published suite-level register and Question history (DF-24), DF-12/20, FTD-API-04/06.
