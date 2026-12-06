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
| 3 | Reproduce ADR defects A–G on fictional fixtures (tests fail first) | DONE — 16/18 fail on v2.6.0 |
| 4 | Fix ADR traceability defects | DONE (09c667c) |
| 5 | Typed maintenance intents (correction, retrace, consolidation) | DONE (09c667c) |
| 6 | FTD-I01 version stamping | DONE |
| 7 | FTD-I07 shared status policy | DONE |
| 8 | FTD-I06 question/finding bodies in Azure | PARTIAL — question bodies; links and plan deferred |
| 9 | FTE execution handoff contract + fixtures | DONE (producer side) |
| 10 | External research | DONE — [research.md](research.md), [activation.md](activation.md) |
| 11 | Full regression (pypdf present/absent), firewall, Assertiva | DONE on Windows — see [qualification.md](qualification.md); Linux NOT_RUN |
| 12 | Dogfood | NOT_RUN — agent-led synthetic dogfood (bare agent vs v2.6.0 vs candidate) not yet executed |
| 13 | Docs, changelog, PR | DONE — draft PR to `develop` |
