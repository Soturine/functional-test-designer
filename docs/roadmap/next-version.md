# After v2.9.0: next-version roadmap

Status on 2026-12-27 is in the first table. The tables after it keep each item's work and the evidence that closes it. Items carried from the v2.9.0 evolution keep their ledger references ([post-v2.8 ledger](../history/post-v2.8-maintenance-publication-hardening.md), sections S.45 and S.46).

## Status

| ID | Status | Evidence, and what is missing |
|---|---|---|
| N01 | **Partial** | All 15 packets of the 300-spec corpus preflighted, merged and accepted through Design and Expansion, with mechanical payloads ([record](../../benchmarks/scale/results/2026-12-27-pipeline.json)). Only one packet was ever designed by a model. The full semantic run costs about 15 such sessions and waits for the owner. |
| N02 | **Partial** | `agent_plan.py` lists packets as units with waves; the merge stays central. No parallel run was compared with a sequential one. |
| N03 | **Done** | Related sources share a packet, with the reason in `grouped_by`. Same 15 packets: dependencies cut 513 to 315 of 594, references to other packets 239 to 210 ([record](../../benchmarks/scale/results/2026-12-27.json)). A contradiction itself is not detected by the grouping: sources under the same rule are only brought together. |
| N04 | **Done for the runtime** | Expansion and Procedures by packet, no dimension skipped. The central expansion order goes from 1.12 MB to 31 KB. The largest expansion packet (141,000 characters) is still 1.5 times the largest Design packet, because it carries the sources and the frozen tests. No model run. |
| N05 | **Not started, on purpose** | It asks for a measurement that favours a split. None exists. |
| N06 | **Blocked** | No local model runtime on the machine; installing one needs the owner. |
| N07 | **Not run** | Needs a paid session on a second host. |
| N08 | **Blocked** | Needs a disposable Azure DevOps organization and the owner's authorization. |
| N09 | **Waiting for people** | Needs at least two people unfamiliar with the project. |
| N10 | **Done on one small project** | Real FTE run: two observations accepted by `contribute`, not treated as authority, and traced to the PBD story and criterion. An ADR changed 2 of 19 cases, and FTE re-ran only those. Corpus and limits: [FTE PR 6](https://github.com/Soturine/functional-test-executor/pull/6). Context size against the sources was not measured there. |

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

## To continue from here

State on 2026-12-27, reproducible from the repository alone.

- The work after v2.9.0 is in `main` since pull request [#16](https://github.com/Soturine/functional-test-designer/pull/16). It has not been released. `VERSION`, tags and releases were not changed.
- The owner decides the version (2.10.0 is proposed) and the release.
- Next, by what blocks them: N01 needs a full model run (its usage is the owner's to approve); N06 a local model or an authorized endpoint; N07 a second host; N08 a test organization in Azure DevOps; N09 two people.
