# v2.7.0 candidate — index and handoff

Status: **release candidate for v2.7.0, awaiting approval.** No merge to `main`, tag or release without separate approval.

| Document | Owns |
|---|---|
| [ledger.md](ledger.md) | Resumable progress: what is done, what is next |
| [audit.md](audit.md) | Repository and PR reconciliation, FTD-I/E gap matrix with dispositions |
| [research.md](research.md) | External research and ADOPT / ADAPT / EXPERIMENT / REJECT decisions |
| [activation.md](activation.md) | Why another skill was chosen over FTD; description, duplicate/dead code and gate-cost audit |
| [qualification.md](qualification.md) | Baseline, regression, reproductions, compatibility, release readiness and limits |
| [dogfood/](dogfood/README.md) | Synthetic generation dogfood: sources, answer key, comparison |
| [release-notes.md](release-notes.md) | Release notes, English and Portuguese |

Contract owners stay where they were: [entrypoints/adr.md](../../entrypoints/adr.md) for ADR
maintenance (including the new CORRECT / RETRACE / CONSOLIDATE intents),
[references/](../../references/) for stage and output contracts.

## Handoff for a new session

1. `git checkout feat/v2.7.0-maintenance-integrity`; read [ledger.md](ledger.md).
2. Run `python -m pytest -q -p no:cacheprovider` (≈ 6 min on Windows) and compare with
   [qualification.md](qualification.md).
3. Continue from the first ledger step that is not DONE. Never edit frozen fixtures or expected
   snapshots to make a test pass; never weaken a gate.
