# HANDOFF — PR #8 post-v2.8 hardening

**Session 5 (2026-12-18), ledger S.17–S.46.** It reconciled the work with the parallel Codex sessions (S.12–S.16), qualified `5b8e5ab` and later `2c54ed8` (1044 OK on 3.11 and 3.12, packs 6/6), and implemented the following, each with its own tests, all local.

After `2c54ed8`:
- **S.42:** attempt-trace classification for execution observations.
- **S.43:** resume of runs interrupted under v2.8.0 or any interrupted run, qualified on real v2.8.0 runs and once on a real host (T9).
- **S.44:** Spec Kit identifiers, source-qualified repeated identifiers, reader shards, faster scope.
- **S.45:** partitioned Design for large portfolios. Packets, per-packet preflight, fragment reuse on resume and on profile change, central merge; one real-host packet.
- **S.46:** audit of profiles, selections, parallelism, models and portability.

`119bb04` passed 1065 OK on 3.11. See the latest ledger section for the matrix of the final HEAD and for the next-version acceptance criteria (S.45).

| Front | Items |
| --- | --- |
| PM | PM-27 (localized Azure context), PM-21 (typed ADR patches), PM-16 (audited Question/Finding links), PM-15 (versioned coverage obligations), PM-37 (opt-in wrapped metadata), PM-38 (variant conditional oracles), PM-20 (read-only lineage comparison), PM-18 (reopen/abandon of an unfinalized round) |
| T | T07 (per-step fixture meaning), T09 (derived runs for a profile change), T04 (matrix rows reach the handoff and Azure) |
| DGF | DGF-01 (read-only `doctor.py` and an isolated Windows install); DGF-05 measured only |

The full matrix on `e5da307` found one unregistered intended difference (PM-15 metric), fixed in `3e288c2` (S.29). **The authoritative next step is the latest ledger section's "Next concrete step".** The last fully qualified commit is `5b8e5ab` (the `3e288c2` matrix found one offline-guard failure, fixed in S.30). Still BLOCKED: live Azure, real-host T10/EFF/SCALE/DGF-08 measurements, local inference, and human reviewer passes (T07/T13). Owner decisions: DGF-09 packaging and DGF-05 distribution.

> **The evolution is not complete.** The first v2.9.0 release candidate (`4252592`) was qualified but **not approved** by the owner. The refreshed candidate `28a77c3` (ledger S.10) also waits for approval. Both are preserved checkpoints and evidence, not declarations of completion. Current status, reconciliation of A–R, T01–T13, PM-01–40, DGF-01–14 and controls, blockers: **ledger [S.9](post-v2.8-maintenance-publication-hardening.md#s9-session-3-after-the-release-candidate--owner-response-work-done-reconciliation-transfer-2026-12-18)**. Latest work, the consolidated matrix and the next step: **ledger [S.11](post-v2.8-maintenance-publication-hardening.md#s11-session-4-continuation-directive-2026-12-18-qr-reuse-t07-fixtures-eff-c04-repair-pm-36-register)** (S.10 before it). No merge, tag or final release without the owner's final approval.

This file states where the work stands and how to continue on another machine. Session 1 ran on the first machine; session 2 continued on a second one (ledger S.6–S.7). It does not replace the sources of truth:

- Directive (operating instructions, verbatim): [directive-post-v2.8-evolution.md](directive-post-v2.8-evolution.md)
- Addendum (front T: generation profiles, granularity, self-explanatory cases; controls T01–T13, all NOT_RUN; continuity rules): [directive-post-v2.8-addendum-profiles.md](directive-post-v2.8-addendum-profiles.md). Its §1 asks for an adversarial review of the PM-29 structural comparison before PM-29 closes, and its §5 asks that front T shape Q/R and PM-26/32/33 before those contracts freeze.
- Ledger (acceptance criteria A–R, item status, evidence): [post-v2.8-maintenance-publication-hardening.md](post-v2.8-maintenance-publication-hardening.md), especially [section S](post-v2.8-maintenance-publication-hardening.md#s-implementation-record-and-handoff--session-1-2026-12-17)
- PR: https://github.com/Soturine/functional-test-designer/pull/8 (draft, `docs/post-v2.8-maintenance-publication-hardening` → `develop`)

It lives in `docs/history/` because the repository root is reserved for entry-point files (`tests/test_docs.py`).

## 1. Repository state

| | |
| --- | --- |
| Branch | `docs/post-v2.8-maintenance-publication-hardening` (tracks `origin`) |
| Base | `develop`; tag `v2.8.0` = `788f444` |
| Last commit fully qualified locally on 3.11 **and** green in CI | `9c71382`/`e083f59` (812 OK, 6/6 packs on 3.11; CI pass) and `362ea15` on 3.11 (817 OK, 6/6), whose CI Windows run failed (fixed in `2a5d39e`, see S.6) |
| Latest implementation commit, qualified | `e86b026` (PM-01): 825 OK and 6/6 packs on 3.11 (Windows 10); CI pass on Ubuntu and Windows (3.12) |
| Session 3 qualification | `ad62179` (front T slice 1): full suite on 3.11 = 851 run, 1 error (a test stub missing the new `step_text` keyword, fixed in `2623820`); packs 6/6 PASS. Later commits: targeted modules only (firewall, Azure modules, handoff, profiles, docs), all OK |
| Release candidate (last fully qualified checkpoint) | `4252592` (v2.9.0, untagged): 875 OK on 3.11.18 and on 3.12.6, packs 6/6 on both, CI pass (Ubuntu, Windows). **Not approved** by the owner; kept as a checkpoint |
| After the RC | `7ce5ef3` · `81e3144` · `a4b679f` · `c20dbcf` · `5cd3f5b` · `8686d2d` · `3689c87` · `4e078b4`: targeted modules only, all OK (ledger S.9). Full matrix NOT_RUN since the RC. CI was in progress for `c20dbcf`…`3689c87` at transfer; `4e078b4` not yet checked |
| HEAD | the commit that updates this file (documentation only), on top of `4e078b4` |

Session 2 commits (oldest first): `7084a89` addendum rev. 1 · `e6a1c00` addendum rev. 2 · `362ea15` PM-29 structure-aware comparison and UNVERIFIABLE never rewrites · `03abf3d` PM-29 in three-way · `2a5d39e` HTML canonical form independent of the CPython patch · `e86b026` PM-01 adoption compares before it writes · then the ledger S.7 audit and this update.

Not committed on purpose: personal `.claude/skills/`, virtual environments, caches, scratch logs and snapshot worktrees.

## 2. What changed (summary; detail in ledger S.2)

Session 3 (ledger S.2 rows PM-03, PM-11, PM-34 and section S.8):

- **Front T:** `scripts/profiles.py` (presets and axes; the default is byte-identical). `BALANCED`/`CONSOLIDATED` consolidated cases are materialized directly, with one check per claim (own failure domain, expected result and step). `--publish-consolidated` (opt-in, fake provider). `handoff.py --execution-selection full|critical|smoke|impacted` with an inventory of the excluded cases.
- **PM-03:** sealed plan (`plan_digest`), the phrase `PUBLISH <project> / <plan> #<digest12>`, `PLAN_CHANGED`/`PLAN_UNBOUND`. The preview lists each UPDATE's fields and steps (mapping `step_hashes`).
- **PM-11:** `publication-snapshot-<digest>.json` before the first write; `SNAPSHOT_FAILED` stops before writing.
- **PM-34:** order preserved by construction (append only), now tested; placement inflation measured.

Session 2 (detail in S.2 rows PM-29 and PM-01, and S.6):

- **PM-29:** the session-1 comparison read HTML as visible text only and certified link-target, image, hidden-text, table/list, `<pre>`, step-child and `isformatted` changes as representation. Now only the same canonical structure verifies; same text with another structure is UNVERIFIABLE. Three-way uses a versioned `structure_hashes` base.
- **Repair authority:** a standing UNVERIFIABLE read-back is a `VERIFY_UNVERIFIABLE` conflict, never a rewrite.
- **PM-01:** adoption by `ftd-key` compares first: equal → adopt without a write; different → `ADOPTION_DIFFERS`; unreadable → `ADOPTION_UNREADABLE`. Apply rechecks the revision of no-write adopt and rebase operations.

Session 1:

- **PM-06 (P0):** `--link-requirements`, `--rename-suites` and `--rebase-unmanaged` work with `--adr` (they used to be silently dropped). Links come only from the current `/ftd-azure` mapping and are digest-bound. Prepare-only flags are refused on `--apply`/`--verify`.
- **PM-31 (P0, partial):** Verify records each case's read-back outcome in the mapping. Prepare proposes an approval-gated `VERIFY_MISMATCH_REPAIR` instead of a false UNCHANGED, keeps a duplicate key holder as a CONFLICT and ignores outdated plans. Opt-in `--strict` exit matrix 0/1/3/4/5/6; the default stays 0/1.
- **PM-30 (P0, local rule):** stale tags in FTD's exact namespaces converge on update; a bare prefix or a look-alike stays a manual tag. The provider's own tag semantics are not reproduced (needs a live org).
- **PM-25 / DGF-02:** v2.8.0 failed to import on Python 3.11 (an f-string backslash in `render.py`). Fixed with byte-identical output; READMEs claim 3.11+ (tested 3.11 and 3.12).
- **DGF-11:** damaged PDFs stay `FAILED` (pinned by a test). **DGF-12:** explicit import.
- **PM-29 (P0, WIP):** `compare_field` / `parse_steps` / `rendered_text` in `scripts/integrations/azure_devops.py`; Verify uses them for Steps and Description.

## 3. Validation actually completed

Session 2's runs (Windows 10, CPython 3.11.18 via a standard `venv`, isolated worktrees of each commit, and CI) are in [ledger S.6](post-v2.8-maintenance-publication-hardening.md#s6-session-2-2026-12-17-second-machine). Session 1's table follows; its "interrupted" `9c71382` runs were completed in session 2 (812 OK, 6/6 on 3.11; CI pass on 3.12).

All local runs were on Windows 11 with isolated uv venvs, run from isolated copies of the tree so that no run mixed revisions.

| What | Tree | Python | Result |
| --- | --- | --- | --- |
| Full unittest suite | v2.8.0 (`3e601ea`) | 3.12.10 | 787 OK |
| Domain packs | v2.8.0 | 3.12.10 | 6/6 PASS |
| Full unittest suite | v2.8.0 | 3.11.18 | 709 discovered, 1 failure + 317 errors (import failure) |
| Domain packs | v2.8.0 | 3.11.18 | 0/6 (same import failure) |
| Full unittest suite | `a415a33` tree | 3.12.10 | **805 OK** |
| Full unittest suite | `a415a33` tree | 3.11.18 | **805 OK** |
| Domain packs | `a415a33` tree | 3.12.10 and 3.11.18 | **6/6 PASS** on both |
| New tests against v2.8.0 (discrimination) | v2.8.0 + new tests | 3.12.10 | PM-06: 7 of 8 fail as intended. PM-31/30: 5 of 6 fail as intended. The passing control is a preserved negative control. |
| GitHub CI | `a415a33` | 3.12 (Ubuntu, Windows) | **pass / pass** |
| Targeted PM-29 tests | `9c71382` tree | 3.12.10 | 7 OK (`RepresentationAwareComparisonTests`, `RepresentationAwareVerifyTests`) |

**Interrupted, NOT passed:** the full suite and domain packs for the `9c71382` tree on 3.12 and 3.11, stopped at the owner's request before completion. Also not run on `9c71382`: the rest of `test_azure_reconciliation`, all other modules, and Python 3.11 at all.

**CI for the WIP push:** see the PR checks. If they fail, the failure belongs to `9c71382` and must be fixed before anything else.

Never run: live Azure DevOps (not authorized), Linux locally, Python 3.10, real-host FTD generation, Q/R usage measurement, human runner walkthroughs.

## 4. Next exact point of implementation

**Authoritative next step:** the latest ledger sections (now S.45–S.46: next-version acceptance criteria for partitioned Design; last fully qualified commit `2c54ed8`: 1044 OK on 3.11 and 3.12, packs 6/6). S.9's steps (1)–(5) are done in S.10. The refreshed release candidate `28a77c3` (915 OK on 3.11 and 3.12, 6/6 packs) waits for the owner's review and approval; it is not a declaration of completion. Priorities stay: P0 safety and integrity; Q/R real economy of tokens, context, sources and strategies; O/P model independence, local and hybrid execution (Gemma, Qwen, Llama) and hardware adaptation; front T modes, panel, human ergonomics, aliases, FTE and agent-led generalization; remaining dogfood and PR #8 gaps. Reuse existing evidence; do not rerun qualified tests or audits without a code change that affects them.

**Resume on another machine:**

```sh
git clone https://github.com/Soturine/functional-test-designer.git && cd functional-test-designer
git switch docs/post-v2.8-maintenance-publication-hardening && git pull --ff-only
git log --oneline -12   # HEAD should match the remote SHA in the PR #8 description
# rebuild the venvs as in section 6, then targeted check of the last slice:
cd tests && python -X utf8 -m unittest test_profiles test_expansion test_render test_regression_firewall test_instructions
```

Then read this file, ledger S.9 and S.10, and continue with the latest next step.

Session 3 status: the v2.9.0 release candidate is qualified (section 1). Nothing is tagged, released or merged. After the owner approves: (1) set the CHANGELOG date and the README/README.pt-BR "Published version" and `--branch v2.9.0` lines; (2) merge PR #8 into `develop`, then follow the repository's usual develop→main flow; (3) tag `v2.9.0` on the merged commit and publish the GitHub release from `docs/v2.9.0/release-notes.md`. Open items that need a real host, a live organization or owner decisions: the Q/R measured baseline, PM-30 provider semantics, T04/T07/T10, DGF-04 licensing, an opt-in single primary placement, and a 3.11 CI job.

Earlier session 3 status: items 1–5 below are done except the Q/R measured baseline (needs a real host). Next: (a) a full 3.11 matrix on the current HEAD and CI; (b) directive sections O/P (modes, local models) and the remaining front T items (ADR path carrying `consolidation`, the `risk-focused`/`hybrid` presets, T01–T13 status); (c) release preparation for the owner's approval.

Session 2 list (kept for reference):

1. If the branch moved after `e86b026`, rerun the affected modules and CI. Otherwise the gates are green (ledger S.6).
2. **PM-39/40** (journal recovery, atomic local state, H01–H08). Note: an adopt-only operation now journals `adopt_test_case`; recovery must accept it.
3. **The S.4 writer finding** (step text escaped only for XML inside `isformatted="true"`): needs a versioned contract and a named firewall allowance before the writer changes. Session 2 made Verify, three-way and adoption refuse to *certify* such text, but the runner still renders it lossy.
4. **Front T** (addendum rev. 2): step 1, the audit, is ledger S.7. Before freezing Q/R or PM-26/32/33 contracts, design the axis and profile contract from S.7's proposed direction and get the two owner decisions listed there.
5. PM-03/34/11 and the Q/R measured baseline (directive §5; needs a real host).

## 5. Owner decisions pending

- (Session 2, resolved in session 3 under the owner's standing instruction) The option is `--execution-selection` on the handoff, and consolidated publication is opt-in (`--publish-consolidated`), qualified with the fake provider only.
- (Session 3) An opt-in single primary Azure placement (today 0–2 extra placements per pack, from execution views).
- (Session 2) Whether a provider-side attribute addition, if a live organization ever shows one, should be added to the representation allowlist. Until then such cases read UNVERIFIABLE, never VERIFIED.

- Add a Python 3.11 CI job? (Roughly doubles CI minutes. Today 3.11 is qualified only locally on Windows.)
- Qualify Python 3.10 (uv-managed download, user-scoped, removable), or keep 3.11 as the minimum?
- A disposable Azure DevOps organization or project for the PM-30/PM-29 provider reproduction and the runner-rendering check?

## 6. Rebuild the environments with uv and reproduce

uv does not need to be on PATH; `python -m uv` works when uv is pip-installed for the user. Without uv, the standard library works too: `py -V:<tag> -m venv .venv/311` (Windows; `python3.11 -m venv` elsewhere) then `pip install -r requirements.txt pypdf` inside it (used in session 2). Nothing below installs anything machine-wide. The venvs live under `.venv/` (git-ignored) or anywhere outside the clone.

```text
git clone https://github.com/Soturine/functional-test-designer.git
cd functional-test-designer
git switch docs/post-v2.8-maintenance-publication-hardening

uv python install 3.11            # only if no 3.11 exists; user-scoped, `uv python uninstall 3.11` removes it
uv venv .venv/312 --python 3.12
uv venv .venv/311 --python 3.11
uv venv .venv/312-nopdf --python 3.12
uv pip install --python .venv/312 -r requirements.txt pypdf
uv pip install --python .venv/311 -r requirements.txt pypdf
uv pip install --python .venv/312-nopdf -r requirements.txt

# Windows: .venv\312\Scripts\python    Linux/macOS: .venv/312/bin/python
.venv/312/Scripts/python -X utf8 -m unittest discover -s tests
.venv/312/Scripts/python -X utf8 scripts/benchmark.py packs
```

Reference versions used: jsonschema 4.26.0, PyYAML 6.0.5, pypdf 7.4.1, uv 0.13.7. The full suite takes about 14–15 minutes on the reference machine. While iterating, run the affected modules first (`test_adr_azure`, `test_azure_publish`, `test_azure_reconciliation`, `test_azure_effective`, `test_sources`, `test_docs`).

Reproduce the Python 3.11 finding: `git switch --detach v2.8.0`, then run the suite in `.venv/311`. Expect the import error from `render.py`.

**Pitfalls seen in session 1:**
- Line endings are mixed (no `.gitattributes`): preserve each file's own LF or CRLF when editing.
- An isolated copy of the tree must include the tracked `.claude/commands/`, which `test_activation` and `test_workflow` read.
- Don't edit files while a full run reads the working tree: the result mixes revisions.

## 7. Rules carried over (from the directive)

Commit and push only to this PR branch, with small commits, no force push, no `Co-Authored-By` or other AI attribution. No merge, tag, release or version bump. No live Azure writes, and no publication of private material, credentials, venvs or caches. Report NOT_RUN / BLOCKED / UNKNOWN honestly; an interrupted run is never a pass.
