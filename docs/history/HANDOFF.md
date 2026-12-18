# HANDOFF — PR #8 post-v2.8 hardening (paused 2026-12-17)

Implementation is **paused** by the owner. This file states exactly where the work stopped and how to continue on another machine. It does not replace the sources of truth:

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
| Intake head (before this session) | `3e601ea` |
| Last **qualified** checkpoint | `a415a33` |
| WIP commit (not fully qualified) | `9c71382` |
| HEAD | the commit that adds this file (on top of `9c71382`; documentation only) |

Session commits (oldest first):

1. `8d2fbd4` fix: run on Python 3.11 and pin honest damaged-PDF status (PM-25/DGF-02, DGF-11, DGF-12)
2. `6f32c84` fix(publish): honor ADR opt-ins and never hide a failed read-back (PM-06, PM-31 partial, PM-30 local rule)
3. `a415a33` docs: record implementation session 1 and the resume handoff (ledger section S, CHANGELOG Unreleased)
4. `9c71382` **WIP** wip(publish): representation-aware read-back for Steps and Description (PM-29 partial)
5. this commit: HANDOFF.md and the versioned directive

Not committed on purpose: the untracked `.claude/skills/` folder on the original machine (the owner's other local skills), virtual environments, caches and scratch logs.

## 2. What changed (summary; detail in ledger S.2)

- **PM-06 (P0):** `--link-requirements`, `--rename-suites` and `--rebase-unmanaged` work with `--adr` (they used to be silently dropped). Links come only from the current `/ftd-azure` mapping and are digest-bound. Prepare-only flags are refused on `--apply`/`--verify`.
- **PM-31 (P0, partial):** Verify records each case's read-back outcome in the mapping. Prepare proposes an approval-gated `VERIFY_MISMATCH_REPAIR` instead of a false UNCHANGED, keeps a duplicate key holder as a CONFLICT and ignores outdated plans. Opt-in `--strict` exit matrix 0/1/3/4/5/6; the default stays 0/1.
- **PM-30 (P0, local rule):** stale tags in FTD's exact namespaces converge on update; a bare prefix or a look-alike stays a manual tag. The provider's own tag semantics are not reproduced (needs a live org).
- **PM-25 / DGF-02:** v2.8.0 failed to import on Python 3.11 (an f-string backslash in `render.py`). Fixed with byte-identical output; READMEs claim 3.11+ (tested 3.11 and 3.12).
- **DGF-11:** damaged PDFs stay `FAILED` (pinned by a test). **DGF-12:** explicit import.
- **PM-29 (P0, WIP):** `compare_field` / `parse_steps` / `rendered_text` in `scripts/integrations/azure_devops.py`; Verify uses them for Steps and Description.

## 3. Validation actually completed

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

1. **Qualify `9c71382`** (it is the only unqualified code):
   ```text
   python -X utf8 -m unittest discover -s tests          # in the 3.12 and the 3.11 venv
   python -X utf8 scripts/benchmark.py packs            # 6/6 PASS expected
   ```
   If both are green, change ledger S.2 row PM-29 to "IMPLEMENTED_PARTIAL (Verify only), qualified" and update S.3. If anything fails, fix it before step 2.
2. **PM-29 → `three_way`:** `field_hashes()` stores only raw hashes, so a provider re-serialization still reads as `remote_changed_managed` after an unrelated revision change. Store a normalized hash per structured field (for Steps the `parse_steps` result, for Description `rendered_text`) next to `field_hashes`, compare with it in `three_way`, and fall back to raw for older mappings. Controls: A05/A06 plus a rebase after provider re-serialization.
3. **PM-01:** the `ADOPTED_BY_FTD_KEY` branch of `build_publication_plan` (the `len(by_key.get(key, [])) == 1` case) emits an UPDATE without comparing fields. Read the detail and use `compare_field`. Equal or representation-only → adopt without a write (apply must then create the mapping entry for an adopt-only operation). Different → CONFLICT listing the fields. Unreadable → CONFLICT. `LostCreateTests` must keep proving nothing is duplicated.
4. Then PM-39/40 (journal recovery, atomic local state, H01–H08), PM-03/34/11, and the Q/R measured baseline (directive §5; needs a real host).

Recorded finding, deliberately not implemented: the step-text writer escapes only for XML inside `isformatted="true"`, which the provider renders as HTML. Fixing it changes the published hash of cases containing `<`, `>` or `&`, so it needs a versioned contract and a named firewall allowance (ledger S.4).

## 5. Owner decisions pending

- Add a Python 3.11 CI job? (Roughly doubles CI minutes. Today 3.11 is qualified only locally on Windows.)
- Qualify Python 3.10 (uv-managed download, user-scoped, removable), or keep 3.11 as the minimum?
- A disposable Azure DevOps organization or project for the PM-30/PM-29 provider reproduction and the runner-rendering check?

## 6. Rebuild the environments with uv and reproduce

uv does not need to be on PATH; `python -m uv` works when uv is pip-installed for the user. Nothing below installs anything machine-wide. The venvs live under `.venv/` (git-ignored) or anywhere outside the clone.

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
