#!/usr/bin/env python3
"""The exact input a model needs for the next model stage of a run, in one deterministic packet
(sections Q and P): the stage's work order, only that stage's part of the stage contract, and the
run's own snapshots of the selected sources. Read-only, and it never contacts anything.

It is how a model without file tools (a local model behind a chat endpoint) can run a stage, and
how any host can load one bounded packet instead of the whole skill, every reference and every
original file. It never narrows the input to fit: when a packet exceeds the budget it is refused
with the size of each part, so a person or the host can split the work (for example by family
batches) instead of losing evidence. The run's validation gates are unchanged: whatever the model
returns is submitted through `pipeline.py submit`, which accepts or rejects it as always.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import SKILL_ROOT, read_json, stable_digest  # noqa: E402

MODEL_STAGES = ("design", "expansion", "procedures")
PACKET_DUTY = {"design": "covering every obligation in authority_identifiers",
               "expansion": "evaluating every dimension and both checklists for frozen_tests",
               "procedures": "one procedure for each test of the batch"}
CONTRACT = SKILL_ROOT / "references" / "stage-contracts.md"


class PacketError(ValueError):
    def __init__(self, code: str, message: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code, self.detail = code, detail or {}


def contract_slice(stage: str, text: str | None = None) -> str:
    """The shared introduction of the stage contract plus the one section of this stage."""
    text = CONTRACT.read_text(encoding="utf-8") if text is None else text
    lines = text.splitlines()
    starts = [n for n, line in enumerate(lines) if line.startswith("## ")]
    intro = lines[:starts[0]] if starts else lines
    for position, start in enumerate(starts):
        if lines[start][3:].split()[0] == stage:
            end = starts[position + 1] if position + 1 < len(starts) else len(lines)
            return "\n".join([*intro, *lines[start:end]]).strip() + "\n"
    raise PacketError("CONTRACT_SECTION_MISSING", f"references/stage-contracts.md has no '## {stage}' section")


def build(run_dir: Path, max_chars: int | None = None, packet: str | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    state = read_json(run_dir / "run-state.json")
    stage = state.get("next_stage")
    if state.get("status") != "IN_PROGRESS" or stage not in MODEL_STAGES:
        raise PacketError("NOT_A_MODEL_STAGE", f"the next step of this run is {stage!r}, not a model stage")
    order = read_json(run_dir / "work-order.json")
    catalog = read_json(run_dir / "evidence" / "source-catalog.json")["sources"]
    wanted = None
    if packet is not None:
        order, wanted = _packet_order(run_dir, stage, order, packet)
        catalog = [entry for entry in catalog if entry["path"] in wanted]
    sources = []
    for entry in catalog:
        if not entry.get("text_ref"):
            sources.append({"path": entry["path"], "role": entry["role"], "status": entry["status"], "text": None})
            continue
        sources.append({"path": entry["path"], "role": entry["role"], "status": entry["status"],
                        "content_digest": entry.get("content_digest"),
                        "text": (run_dir / "evidence" / entry["text_ref"]).read_text(encoding="utf-8")})
    reconciliation = run_dir / "stages" / "reading.reconciliation.json"
    packet_name = packet
    packet = {
        "schema": "ftd-stage-packet/1", "run_id": run_dir.name, "stage": stage,
        **({f"{stage}_packet": packet_name} if packet_name else {}),
        "contract": contract_slice(stage), "work_order": order, "sources": sources,
        **({"reading_reconciliation": read_json(reconciliation)} if reconciliation.is_file() else {}),
        "answer": (f"Return one JSON object: the {stage} fragment of packet {packet_name} (the {stage} payload shape, "
                   f"{PACKET_DUTY[stage]}). No prose." if packet_name else
                   f"Return one JSON object: the {stage} stage payload described by the contract. No prose."),
    }
    sizes = {"contract": len(packet["contract"]), "work_order": len(json.dumps(order, ensure_ascii=False)),
             **{f"source:{s['path']}": len(s["text"] or "") for s in sources}}
    packet["size_chars"] = sum(sizes.values())
    if max_chars is not None and packet["size_chars"] > max_chars:
        raise PacketError("PACKET_TOO_LARGE", f"{packet['size_chars']} characters exceed the budget of {max_chars}; "
                                              "split the work (e.g. family batches) instead of narrowing the evidence",
                          {"sizes": sizes})
    packet["packet_digest"] = stable_digest({k: v for k, v in packet.items() if k != "size_chars"})
    return packet


def _packet_order(run_dir: Path, stage: str, order: dict[str, Any], name: str) -> tuple[dict[str, Any], set[str]]:
    """The work order of one unit and the sources it travels with: a packet of a large portfolio
    (design, expansion) or one Scenario Family (procedures). The unit's own authority and the
    non-authority sources of the same folders travel whole. Global context is listed by path for
    the worker to open when it needs it, never silently dropped."""
    import design_packets
    import pipeline
    run, source_state = pipeline._load(run_dir)
    records, index = source_state["records"], source_state["authority_index"]
    texts = pipeline._authority_texts(run_dir, records)
    submit = f"python scripts/pipeline.py submit --run \"{run_dir}\" --stage {stage} --check --batch \"{name}\" --file <fragment.json>"
    if stage == "procedures":
        tests = [t for t in pipeline._all_tests(run_dir) if t["family"] == name]
        if not tests:
            raise PacketError("UNKNOWN_PACKET", f"no Scenario Family {name!r}; this run has "
                                                f"{sorted(b['family'] for b in order['batches'])}")
        used = {r["source"] for t in tests for r in t["source_refs"]}
        own = sorted(used & {r["path"] for r in records if r["role"] == "FUNCTIONAL_AUTHORITY"})
        scope = design_packets.scope(own, index, texts, records)
        trimmed = {k: v for k, v in order.items() if k not in {"tests", "tests_by_batch", "evidence_index"}}
        trimmed.update({"batches": [b for b in order["batches"] if b["family"] == name],
                        "tests": pipeline.procedure_tests(run_dir, source_state, tests),
                        "global_context": scope["global_context"], "submit": submit})
        return trimmed, used | set(scope["related_sources"])
    try:
        design_packets.find(pipeline.run_packets(run_dir, run, source_state, texts), [name])
    except ValueError as exc:
        raise PacketError("UNKNOWN_PACKET", str(exc)) from exc
    if stage == "expansion":
        design = pipeline._result(run_dir, "design")
        chosen = design_packets.find(pipeline.expansion_packet_states(run_dir, run, source_state, design, texts), [name])[0]
        around = design_packets.scope(chosen["sources"], index, texts, records)
        scope = chosen["scope"]
        trimmed = {k: v for k, v in order.items() if k not in {"expansion_packets", "design_result_file", "test_assets"}}
        trimmed.update({
            "expansion_packet": {k: chosen[k] for k in ("packet", "sources", "fragment")},
            "frozen_tests": [pipeline._expansion_test(t) for t in scope["tests"]],
            "claims": [pipeline._expansion_claim(c) for c in scope["claims"]],
            "use_cases": scope["use_cases"],
            "related_tests": [{k: t[k] for k in ("id", "key", "title", "actor", "state", "trigger", "expected",
                                                 "failure_domain")} for t in scope["related_tests"]],
            "global_context": around["global_context"], "submit": submit})
        return trimmed, set(chosen["sources"]) | set(around["related_sources"])
    chosen = pipeline.design_packet_states(run_dir, run, source_state, texts, only={name})[0]
    scope = chosen["scope"]
    trimmed = {k: v for k, v in order.items() if k not in {"design_packets", "authority_identifiers_file", "sources",
                                                          "sources_omitted"}}
    trimmed.update({
        "design_packet": {k: chosen[k] for k in ("packet", "sources", "obligations", "fragment")},
        # The packet carries its authority sources whole, so an obligation names its line instead of
        # repeating the excerpt; identifiers cited from other packets keep theirs.
        "authority_identifiers": [{k: v for k, v in e.items() if k != "excerpt"} for e in scope["obligations"]],
        "cited_identifiers": scope["references"],
        "global_context": scope["global_context"],
        "submit": submit,
    })
    return trimmed, set(chosen["sources"]) | set(scope["related_sources"])


def as_prompt(packet: dict[str, Any]) -> str:
    """The packet as one plain-text prompt for a chat endpoint."""
    parts = [f"# FTD stage: {packet['stage']} (run {packet['run_id']})", "", "## Contract", packet["contract"],
             "## Work order", json.dumps(packet["work_order"], indent=1, ensure_ascii=False), "", "## Sources"]
    for source in packet["sources"]:
        parts += [f"### {source['path']} ({source['role']}, {source['status']})",
                  source["text"] if source["text"] is not None else "(no text snapshot)", ""]
    if packet.get("reading_reconciliation"):
        parts += ["## Reading reconciliation", json.dumps(packet["reading_reconciliation"], indent=1, ensure_ascii=False), ""]
    parts += ["## Answer", packet["answer"]]
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the input packet of a run's next model stage (read-only)")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    parser.add_argument("--max-chars", type=int, help="refuse (never truncate) a packet larger than this")
    parser.add_argument("--packet", help="one packet of the work order (design, expansion) or one Scenario Family (procedures)")
    args = parser.parse_args(argv)
    try:
        packet = build(args.run, args.max_chars, args.packet)
    except PacketError as exc:
        print(json.dumps({"errors": [str(exc)], **exc.detail}, indent=2, ensure_ascii=False))
        return 1
    sys.stdout.write(as_prompt(packet) if args.format == "text" else json.dumps(packet, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
