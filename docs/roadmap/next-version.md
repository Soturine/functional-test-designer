# After v2.9.0: next-version roadmap

Status: planned work, not implemented or qualified. Each item names the evidence that would close it. Items carried from the v2.9.0 evolution keep their ledger references ([post-v2.8 ledger](../history/post-v2.8-maintenance-publication-hardening.md), sections S.45 and S.46).

## Large portfolios

| ID | Work | Acceptance criteria |
|---|---|---|
| N01 | **Full 300+ spec portfolio on a real host.** The synthetic benchmark (`benchmarks/scale/`) has been run once, for one of its 15 Design packets. | All packets drafted and preflighted, then merged and accepted as one Design. Every obligation accounted for, every corpus divergence raised as a Finding or Question, no hostile instruction obeyed. Host usage reported next to a single-context attempt, or that attempt's documented failure. Repeated on at least one real (public or authorized) Spec Kit project. |
| N02 | **Design packet agent waves.** `agent_plan` keeps Design CENTRAL; the packets are run however the host chooses. | The plan lists each packet as a unit with its wave and the merge stays central. A parallel run reports wall time and host usage beside a sequential one on the same portfolio and model. |
| N03 | **Relationship-aware partitioning.** Packets follow path order. | Features that depend on each other, or that share a rule one of them contradicts, land in the same packet, with the reason recorded. Cited-from-other-packet references per packet do not grow against path order on the benchmark. |
| N04 | **Partitioned expansion (and procedures context).** Expansion still reads the whole frozen design. | The 300-spec expansion work order fits the same per-context bound as Design packets, with no dimension skipped and duplicates still removed across packets. |
| N05 | **Further adaptive parallelism.** Chaos and ADR rounds run as one agent. | A planned split is added only after a real-host measurement shows it lowers wall time without raising usage beyond the bound documented for procedures (S.38). |

## Models and providers

| ID | Work | Acceptance criteria |
|---|---|---|
| N06 | **Local and alternative models.** `local_runner.py` and `stage_packet.py` are tested only against a fake endpoint; no local runtime or model was installed. | With an authorized runtime: one pack run end to end through `local_runner.py` with a named open model, every stage through the same gates, and the model that ran recorded. Then one design packet of the scale benchmark. Report failures as findings, not as fallbacks. |
| N07 | **Another generating host.** Codex served only as a blind reviewer. | One pack generated through FTD on a second host, with the same gates and the same recorded fields as the Claude Code trials. |

## Publication and execution

| ID | Work | Acceptance criteria |
|---|---|---|
| N08 | **Live Azure DevOps provider.** Everything is qualified with the faithful fake provider. | On an authorized test organization: prepare, preview, apply, verify and recover against the live REST API, including one interrupted apply. Tag semantics and the runner's step rendering confirmed. No production project touched. |
| N09 | **Human execution readability.** Fixtures beside steps (T07) and consolidated profiles were judged by models only. | At least two people unfamiliar with the project run a sample of consolidated and atomic cases and record misreadings; the defects found are fixed and rerun. |
| N10 | **FTD/FTE interoperability and project context.** The project context is a preview, off by default; execution observations are accepted as declarations. | One round trip on a real executor run: observations recorded, the next FTD round consuming them without treating them as authority, with the context size reported against the sources. |

## Kept from earlier planning

The earlier proposals stay valid where not yet done: [publication and execution interoperability](publication-execution-interoperability.md) and [ecosystem evolution](ecosystem-evolution-proposal.md).
