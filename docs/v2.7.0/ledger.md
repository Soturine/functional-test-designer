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
| PR #3 (draft) | 750104f | `docs/ecosystem-evolution-20261127`, two docs commits; closed as superseded after its docs were carried into `docs/roadmap/` (5528c8c) |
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
| 8 | FTD-I06 question/finding bodies in Azure | DONE — question bodies and `blocking_question_refs`; Tests links and plan creation opt-in (a1aa459) |
| 9 | FTE execution handoff contract + fixtures | DONE (producer side); lineage and blocking refs in `FTD_METADATA_V1` (5a26669), checked against the FTE v0.2.0 parser |
| 10 | External research | DONE — [research.md](research.md), [activation.md](activation.md) |
| 11 | Full regression (pypdf present/absent), firewall, Assertiva | DONE — Windows locally, Linux and Windows in CI; v2.6.0 baseline added (90e35be) |
| 12 | Dogfood | DONE — real selection in Claude Code ([activation.md](activation.md)); generation dogfood compared through Expansion, then stopped on token cost ([dogfood/](dogfood/README.md)) |
| 13 | Docs, changelog, PR | DONE — draft PR to `develop` |
| 14 | Activation defect found by the real router (invalid YAML) | DONE (d560e8a) |
| 15 | FTD-I08 protected reconciliation, I05 suite identity | DONE (a1aa459), mocked REST only |
| 16 | FTD-I02 source snapshots | DONE (cd2328a) |
| 17 | Multi-round maintenance qualification | DONE (205c24a) |
| 18 | Release preparation: VERSION, CHANGELOG, READMEs with install, migration, evidence, release notes | DONE — awaiting approval for merge, tag and release |
