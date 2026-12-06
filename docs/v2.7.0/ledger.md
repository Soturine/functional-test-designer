# v2.7.0 candidate — progress ledger

Resumable record of the v2.7.0 evolution work. Newest entries last. A new session reads this file,
then [README.md](README.md), then continues from the first item that is not DONE.

Branch: `feat/v2.7.0-maintenance-integrity` (from `main` f3099dd, which is `develop` 4b5af7c plus
one roadmap commit). PR target: `develop`. No merge, tag or release without separate approval.

## Starting state (2026-12-06)

| Ref | Commit | Note |
|---|---|---|
| `main` | f3099dd | v2.6.0 + roadmap `docs/roadmap/publication-execution-interoperability.md` |
| `develop` | 4b5af7c | v2.6.0 evidence commit |
| tag `v2.6.0` | c8dfb7f | stable release |
| PR #3 (draft) | 750104f | `docs/ecosystem-evolution-20261127`, two docs commits, not merged |
| `docs/maintenance-integrity-followup` | f3099dd | no own commits |
| `feat/native-first-reading`, `docs/qe-lessons-agent-boundaries-20261125` | merged (PR #1, #2) | |

## Steps

| # | Step | Status |
|---|---|---|
| 1 | Reconcile repo, PRs, branches, gap lists | DONE |
| 2 | Freeze baseline: full suite on Windows + pypdf | DONE — 648 passed, 274 subtests, 360 s |
| 3 | Reproduce ADR defects A–G on fictional fixtures (tests fail first) | see below |
| 4 | Fix ADR traceability defects | |
| 5 | Typed maintenance intents (correction, retrace, consolidation) | |
| 6 | FTD-I01 version stamping | |
| 7 | FTD-I07 shared status policy | |
| 8 | FTD-I06 question/finding bodies in Azure | |
| 9 | FTE execution handoff contract + fixtures | |
| 10 | External research | |
| 11 | Full regression (pypdf present/absent), firewall, Assertiva | |
| 12 | Dogfood | |
| 13 | Docs, changelog, PR | |
