"""Large portfolios (SCALE-C03/C04, directive context-scale-resume §5): a Spec-Kit-shaped project
restarts its numbering in every feature, so FR-001 is defined hundreds of times. Each definition
stays its own source-qualified requirement, a bare repeated identifier is refused as ambiguous,
the `- **FR-001**:` form is a definition, and a large selector is read in shards, not by one
reader holding the whole portfolio nor by one reader per file."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "benchmarks" / "scale"))

import agent_plan  # noqa: E402
import design  # noqa: E402
import design_packets  # noqa: E402
import expansion  # noqa: E402
import pipeline  # noqa: E402
import sources  # noqa: E402
import speckit_corpus  # noqa: E402
import stage_packet  # noqa: E402
from common import StageError  # noqa: E402
from sources import ScopeError  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
from support import PackRun  # noqa: E402


class SpecKitIdentifierTests(unittest.TestCase):
    def test_emphasized_identifiers_are_definitions(self) -> None:
        text = ("- **FR-001**: System MUST let an Owner cancel an order.\n"
                "- **SC-002:** Users finish checkout in under a minute.\n"
                "**BR-3** - Refunds need a reason\n"
                "The flow is covered by FR-001 above.\n")
        found = {e["identifier"]: e["title"] for e in sources.extract_identifiers(text, "spec.md")}
        self.assertEqual({"FR-001", "SC-002", "BR-3"}, set(found))
        self.assertTrue(found["FR-001"].startswith("System MUST let an Owner"))

    def test_repeated_identifiers_are_qualified_by_source_and_unique_ones_stay_plain(self) -> None:
        texts = {"specs/001-checkout/spec.md": "- **FR-001**: System MUST take payment.\n",
                 "specs/002-refunds/spec.md": "- **FR-001**: System MUST refund within 7 days.\n"
                                              "- **FR-002**: System MUST log the refund reason.\n"}
        records = [{"path": p, "role": "FUNCTIONAL_AUTHORITY"} for p in texts]
        index = {e["identifier"]: e for e in sources.index_authority(records, texts)}
        self.assertEqual({"001-checkout/FR-001", "002-refunds/FR-001", "FR-002"}, set(index))
        self.assertEqual("FR-001", index["002-refunds/FR-001"]["local_identifier"])
        self.assertEqual("specs/002-refunds/spec.md", index["002-refunds/FR-001"]["source"])
        self.assertNotIn("local_identifier", index["FR-002"])

    def test_qualifiers_never_merge_two_sources(self) -> None:
        self.assertEqual({"a/spec.md": "a", "b/spec.md": "b"}, sources.source_qualifiers(["a/spec.md", "b/spec.md"]))
        same_tail = sources.source_qualifiers(["x/y/req.md", "z/y/req.md", "x/w/req.md"])
        self.assertEqual(3, len(set(same_tail.values())))

    def test_a_bare_repeated_identifier_is_ambiguous_and_names_the_qualified_forms(self) -> None:
        index = [{"identifier": f"{n:03d}-f/FR-001", "local_identifier": "FR-001"} for n in range(1, 8)]
        message = design.repeated_identifiers(index)["FR001"]
        self.assertIn("defined in 7 authority sources", message)
        self.assertIn("001-f/FR-001", message)
        self.assertIn(", ...", message)


class ReaderShardTests(unittest.TestCase):
    def order(self, lines: list[int]) -> dict:
        files = [{"path": f"specs/{n:03d}/spec.md", "line_count": count} for n, count in enumerate(lines)]
        return {"next_stage": "reading", "reader_assignments": [
            {"selector_id": "S1", "selector_path": "specs/*/spec.md", "files_pending": files},
            {"selector_id": "S2", "selector_path": "README.md", "files_pending": [{"path": "README.md", "line_count": 9}]}]}

    def test_a_large_selector_becomes_balanced_shards_of_the_same_selector(self) -> None:
        units = agent_plan._units(self.order([40] * 300), max_reader_lines=5000)
        shards = [u for u in units if u["selector_id"] == "S1"]
        self.assertEqual(["1/3", "2/3", "3/3"], [u["shard"] for u in shards])
        self.assertEqual(300, sum(len(u["items"]) for u in shards))
        self.assertEqual(300, len({p for u in shards for p in u["items"]}))  # no file in two shards
        self.assertLessEqual(max(u["lines"] for u in shards) - min(u["lines"] for u in shards), 40)
        small = [u for u in units if u["selector_id"] == "S2"]
        self.assertEqual(("S2", None), (small[0]["unit"], small[0].get("shard")))

    def test_a_selector_under_the_bound_stays_one_reader(self) -> None:
        units = agent_plan._units(self.order([10] * 20), max_reader_lines=5000)
        self.assertEqual(2, len(units))

    def test_a_single_oversized_file_stays_whole(self) -> None:
        units = agent_plan._units(self.order([9000, 10]), max_reader_lines=5000)
        self.assertEqual([[0], [1]], [[int(p.split("/")[1]) for p in u["items"]] for u in units if u["selector_id"] == "S1"])


class PortfolioStartTests(unittest.TestCase):
    """End to end through the runtime start: the synthetic portfolio's every identifier is indexed."""

    def test_every_feature_identifier_is_indexed_once_and_qualified(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "project"
            manifest = speckit_corpus.build(workspace, features=24, seed=3)
            selected = [{"path": "specs/*/spec.md", "role": "FUNCTIONAL_AUTHORITY"},
                        {"path": "specs/*/tasks.md", "role": "TECHNICAL_CONTEXT"},
                        {"path": "specs/*/checklists/requirements.md", "role": "TECHNICAL_CONTEXT"}]
            result = pipeline.start_run(workspace=workspace, sources_selected=selected,
                                        artifact_root=Path(temp) / "out", run_id="scale-1")
            state = json.loads((Path(result["run_dir"]) / "sources.json").read_text(encoding="utf-8"))
            got = {e["identifier"] for e in state["authority_index"]}
            expected = ({f"{f['slug']}/{i}" for f in manifest["features"] for i in f["identifiers"]}
                        | {r["id"] for r in manifest["shared_rules"]})
            self.assertEqual(expected, got)
            plan = json.loads((Path(result["run_dir"]) / "reading" / "task-plan.json").read_text(encoding="utf-8"))
            paths = {t["path"] for t in plan["tasks"]}
            self.assertEqual(24 * 3 + 1, len([p for p in paths if p.startswith("specs/")]))

    def test_identical_requirements_in_two_sources_no_longer_stop_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "project"
            for name in ("a", "b"):
                (workspace / name).mkdir(parents=True)
                (workspace / name / "spec.md").write_text("- **FR-001**: System MUST log in.\n", encoding="utf-8")
            try:
                result = pipeline.start_run(workspace=workspace, artifact_root=Path(temp) / "out", run_id="dup",
                                            sources_selected=[{"path": "*/spec.md", "role": "FUNCTIONAL_AUTHORITY"}])
            except ScopeError as error:  # pragma: no cover - the old behaviour
                self.fail(f"refused: {error}")
            self.assertEqual(2, result["authority_identifiers"])


SESSIONS = "# Sessions\n\nXR-01 - Idle Logout\nThe system signs out a session left idle for 30 minutes.\n"
FRAGMENT = {
    "domain_model": {"actors": ["Member"], "entities": ["session"], "operations": ["sign out idle session"]},
    "requirements": [{"key": "P2-XR-01", "source_identifier": "XR-01",
                      "source_statement": "The system signs out a session left idle for 30 minutes."}],
    "claims": [{"key": "P2-C1", "requirement": "P2-XR-01", "text": "A session left idle for 30 minutes is signed out."}],
    "tests": [{"key": "P2-T1", "claims": ["P2-C1"], "title": "Idle session is signed out after 30 minutes",
               "objective": "Verify that the system signs out a session left idle for 30 minutes.", "family": "Sessions",
               "actor": "Member", "state": "signed-in session idle for 30 minutes",
               "trigger": "the idle time reaches 30 minutes",
               "expected": "The session is signed out and the next action asks the member to sign in again.",
               "failure_domain": "idle session expiry", "primary_type": "FUNCTIONAL", "priority": "MEDIUM",
               "priority_reason": "Protects accounts left open on shared devices."}],
}


class DesignPacketTests(unittest.TestCase):
    """Partitioned Design: packets of whole authority sources, each preflighted through the full
    gates on its own obligations, kept for resume, merged, and accepted only as a whole."""

    def setUp(self) -> None:
        self.run = PackRun("saas-accounts", mutate=lambda pack: pack["sources"].update(
            {"docs/sessions.md": {"role": "FUNCTIONAL_AUTHORITY", "text": SESSIONS}}))
        self.addCleanup(self.run.close)
        main = sources.extract_identifiers(self.run.pack["sources"]["docs/requirements.md"]["text"], "docs/requirements.md")
        selected = [{"path": p, "role": s["role"]} for p, s in self.run.pack["sources"].items()]
        result = pipeline.start_run(workspace=self.run.workspace, sources_selected=selected,
                                    artifact_root=self.run.artifacts, run_id="packets", reading={"strategy": "SEQUENTIAL"},
                                    packet_obligations=len(main))
        self.run_dir = Path(result["run_dir"])
        self.order = json.loads(Path(result["work_order"]).read_text(encoding="utf-8"))

    def test_partitioned_design_is_checked_per_packet_and_accepted_whole(self) -> None:
        packets = self.order["design_packets"]["packets"]
        self.assertEqual([["docs/requirements.md"], ["docs/sessions.md"]], [p["sources"] for p in packets])
        self.assertNotIn("authority_identifiers", self.order)  # the central context holds the plan, not the list
        whole = self.run.pack["stages"]["design"]

        checked = pipeline.submit_stage(self.run_dir, "design", whole, check=True, batch=["P1"])
        self.assertTrue(checked["valid"])
        with self.assertRaises(StageError) as refused:  # the same payload is not the whole stage
            pipeline.submit_stage(self.run_dir, "design", whole, check=True)
        self.assertIn("XR-01", " ".join(refused.exception.errors))

        packet = stage_packet.build(self.run_dir, packet="P2")
        self.assertEqual(["XR-01"], [e["identifier"] for e in packet["work_order"]["authority_identifiers"]])
        self.assertNotIn("excerpt", packet["work_order"]["authority_identifiers"][0])
        self.assertEqual(["docs/sessions.md"], [s["path"] for s in packet["sources"]])
        with self.assertRaises(StageError):  # a fragment must cover its own packet
            pipeline.submit_stage(self.run_dir, "design", whole, check=True, batch=["P2"])
        pipeline.submit_stage(self.run_dir, "design", FRAGMENT, check=True, batch=["P2"])

        states = {s["packet"]: s["fragment"] for s in pipeline.design_packet_states(self.run_dir)}
        self.assertEqual({"P1": "VALID", "P2": "VALID"}, states)
        run, source_state = pipeline._load(self.run_dir)
        changed = pipeline.design_packet_states(self.run_dir, {**run, "profile": {"granularity": "ATOMIC"}}, source_state)
        self.assertEqual({"STALE"}, {s["fragment"] for s in changed})  # a change reaching Design is not reused
        kept = pipeline.design_packet_states(self.run_dir, {**run, "profile": {"modality": "MANUAL",
                                                                               "design_scope": "RISK_FOCUSED"}}, source_state)
        self.assertEqual({"VALID"}, {s["fragment"] for s in kept})  # modality/scope do not reach Design

        merged = Path(self.run.root) / "design.json"
        report = pipeline.merge_design_packets(self.run_dir, merged)
        self.assertEqual((["P1", "P2"], [], []), (report["merged"], report["stale"], report["pending"]))
        payload = json.loads(merged.read_text(encoding="utf-8"))
        self.assertIn("session", payload["domain_model"]["entities"])
        self.assertIn("account", payload["domain_model"]["entities"])
        pipeline.submit_stage(self.run_dir, "design", payload)
        self.assertEqual("expansion", json.loads((self.run_dir / "run-state.json").read_text(encoding="utf-8"))["next_stage"])

    def to_expansion(self) -> dict:
        design = pipeline.merge_payloads([self.run.pack["stages"]["design"], FRAGMENT])
        pipeline.submit_stage(self.run_dir, "design", design)
        return json.loads((self.run_dir / "work-order.json").read_text(encoding="utf-8"))

    def test_expansion_is_evaluated_per_packet_and_accepted_whole(self) -> None:
        order = self.to_expansion()
        self.assertEqual([("P1", 8, "PENDING"), ("P2", 1, "PENDING")],
                         [(p["packet"], p["tests"], p["fragment"]) for p in order["expansion_packets"]["packets"]])
        self.assertFalse({"frozen_tests", "claims", "use_cases"} & set(order))  # the central context holds the plan
        whole = self.run.pack["stages"]["expansion"]
        first = {"dimensions": whole["dimensions"]}

        packet = stage_packet.build(self.run_dir, packet="P2")["work_order"]
        self.assertEqual((["P2-T1"], ["P2-C1"], []), ([t["key"] for t in packet["frozen_tests"]],
                                                      [c["key"] for c in packet["claims"]], packet["use_cases"]))
        with self.assertRaisesRegex(StageError, "suite-wide"):
            pipeline.submit_stage(self.run_dir, "expansion", whole, check=True, batch=["P1"])
        with self.assertRaisesRegex(StageError, "anchored outside packet P2"):
            pipeline.submit_stage(self.run_dir, "expansion", first, check=True, batch=["P2"])
        pipeline.submit_stage(self.run_dir, "expansion", first, check=True, batch=["P1"])
        nothing = self.nothing_applies()
        skipped = {"dimensions": [d for d in nothing["dimensions"] if d["dimension"] != "RECOVERY"]}
        with self.assertRaisesRegex(StageError, "dimensions were not evaluated: RECOVERY"):
            pipeline.submit_stage(self.run_dir, "expansion", skipped, check=True, batch=["P2"])
        pipeline._work_order(self.run_dir)
        self.assertEqual(["P2"], [u["unit"] for u in agent_plan.plan(self.run_dir)["units"]])
        pipeline.submit_stage(self.run_dir, "expansion", nothing, check=True, batch=["P2"])

        merged = Path(self.run.root) / "expansion.json"
        self.assertEqual((["P1", "P2"], [], []), tuple(pipeline.merge_expansion_packets(self.run_dir, merged)[k]
                                                       for k in ("merged", "stale", "pending")))
        payload = json.loads(merged.read_text(encoding="utf-8"))
        operator = next(d for d in payload["dimensions"] if d["dimension"] == "OPERATOR_ERROR")
        states = {r["items"][0]: r for r in operator["patterns_reviewed"]}
        self.assertEqual("CANDIDATES", states["WRONG_ACTOR"]["status"])  # one packet found one
        self.assertIn("P2: ", states["WRONG_SEQUENCE"]["reason"])        # both said why not
        with self.assertRaisesRegex(StageError, "no challenge disposition"):  # suite-wide work is still due
            pipeline.submit_stage(self.run_dir, "expansion", payload, check=True)
        payload["test_assets"] = whole["test_assets"]
        pipeline.submit_stage(self.run_dir, "expansion", payload)

        order = json.loads((self.run_dir / "work-order.json").read_text(encoding="utf-8"))
        self.assertNotIn("tests", order)
        family = stage_packet.build(self.run_dir, packet="Sessions")
        self.assertEqual(["P2-T1"], [t["key"] for t in family["work_order"]["tests"]])
        self.assertEqual(["docs/sessions.md"], [s["path"] for s in family["sources"]])
        with self.assertRaisesRegex(stage_packet.PacketError, "UNKNOWN_PACKET"):
            stage_packet.build(self.run_dir, packet="Nothing")

    def nothing_applies(self) -> dict:
        reason = "an idle session has one timer and no input from the member in this source"
        payload = {"dimensions": [{"dimension": d, "summary": "The idle session rule was reviewed.", "candidates": []}
                                  for d in expansion.DIMENSIONS]}
        for dimension, key, catalog in (("OPERATOR_ERROR", "patterns_reviewed", expansion.OPERATOR_PATTERNS),
                                        ("CHAOS", "surfaces_reviewed", expansion.FAILURE_SURFACES)):
            next(d for d in payload["dimensions"] if d["dimension"] == dimension)[key] = [
                {"items": list(catalog), "status": "NOT_APPLICABLE", "reason": reason}]
        return payload

    def test_an_expansion_fragment_is_stale_when_the_risk_scope_changes(self) -> None:
        self.to_expansion()
        pipeline.submit_stage(self.run_dir, "expansion", self.nothing_applies(), check=True, batch=["P2"])
        run, state = pipeline._load(self.run_dir)
        design = pipeline._result(self.run_dir, "design")
        now = {p["packet"]: p["fragment"] for p in pipeline.expansion_packet_states(self.run_dir, run, state, design)}
        self.assertEqual({"P1": "PENDING", "P2": "VALID"}, now)
        focused = {**run, "profile": {"design_scope": "RISK_FOCUSED"}}
        later = {p["packet"]: p["fragment"] for p in pipeline.expansion_packet_states(self.run_dir, focused, state, design)}
        self.assertEqual("STALE", later["P2"])

    def test_agents_draft_the_packets_and_one_agent_reconciles(self) -> None:
        plan = agent_plan.plan(self.run_dir, host_max_agents=8, min_items_per_agent=1)
        self.assertEqual(("PARALLEL", 2, ["P1", "P2"]), (plan["mode"], plan["agents"], [u["unit"] for u in plan["units"]]))
        self.assertIn("design-merge", plan["reconciliation"])
        self.assertEqual("SEQUENTIAL", agent_plan.plan(self.run_dir, allowance="limited", min_items_per_agent=1)["mode"])
        pipeline.submit_stage(self.run_dir, "design", FRAGMENT, check=True, batch=["P2"])
        pipeline._work_order(self.run_dir)
        self.assertEqual(["P1"], [u["unit"] for u in agent_plan.plan(self.run_dir)["units"]])  # a checked packet is not redone
        pipeline.submit_stage(self.run_dir, "design", self.run.pack["stages"]["design"], check=True, batch=["P1"])
        pipeline._work_order(self.run_dir)
        self.assertEqual("CENTRAL", agent_plan.plan(self.run_dir)["mode"])  # only the reconciliation is left

    def test_a_run_started_in_path_order_keeps_its_packets(self) -> None:
        run, state = pipeline._load(self.run_dir)
        self.assertIn("grouped_by", pipeline.run_packets(self.run_dir, run, state)[0])
        earlier = pipeline.run_packets(self.run_dir, {k: v for k, v in run.items() if k != "packet_order"}, state)
        self.assertEqual(design_packets.plan(state["authority_index"], run["packet_obligations"]), earlier)

    def test_a_batch_names_exactly_one_known_packet(self) -> None:
        whole = self.run.pack["stages"]["design"]
        for batch in (["P9"], ["P1", "P2"]):
            with self.assertRaises(ValueError):
                pipeline.submit_stage(self.run_dir, "design", whole, check=True, batch=batch)
        with self.assertRaises(ValueError):
            pipeline.submit_stage(self.run_dir, "design", whole, batch=["P1"])  # never recorded as the stage

    def portfolio(self, bodies: dict[str, str], bound: int = 2) -> list[dict]:
        texts = {f"specs/{name}/spec.md": f"- **FR-001**: Rule of {name}.\n{body}" for name, body in bodies.items()}
        index = [{"identifier": f"{name}/FR-001", "local_identifier": "FR-001", "source": f"specs/{name}/spec.md"}
                 for name in bodies]
        return design_packets.plan(index, bound, texts)

    def test_features_that_need_each_other_share_a_packet(self) -> None:
        packets = self.portfolio({"001-cart": "", "002-stock": "", "003-pay": "- Requires feature 001.\n",
                                  "004-lots": "- See specs/002-stock/spec.md.\n"})
        self.assertEqual([["specs/001-cart/spec.md", "specs/003-pay/spec.md"],
                          ["specs/002-stock/spec.md", "specs/004-lots/spec.md"]], [p["sources"] for p in packets])
        self.assertEqual([1, 1], [p["grouped_by"]["dependencies_inside"] for p in packets])
        self.assertEqual([0, 0], [p["grouped_by"]["dependencies_on_other_packets"] for p in packets])

    def test_sources_under_the_same_rule_share_a_packet_and_every_source_is_kept_once(self) -> None:
        texts = {"a.md": "SR-01: Limit. SR-02: Tone.", "b.md": "X-1", "c.md": "Applies SR-02. X-2", "d.md": "X-3"}
        index = [{"identifier": i, "source": s} for s, i in
                 (("a.md", "SR-01"), ("a.md", "SR-02"), ("b.md", "X-1"), ("c.md", "X-2"), ("d.md", "X-3"))]
        packets = design_packets.plan(index, 3, texts)
        self.assertEqual([["a.md", "c.md"], ["b.md", "d.md"]], [p["sources"] for p in packets])
        self.assertEqual(1, len(packets[0]["grouped_by"]["shared_identifiers"]))

    def test_a_cycle_and_a_group_larger_than_the_bound_still_partition(self) -> None:
        ring = {f"{n:03d}-f": f"- Requires feature {(n % 5) + 1:03d}.\n" for n in range(1, 6)}
        packets = self.portfolio(ring)
        self.assertEqual(sorted(f"specs/{n}/spec.md" for n in ring), sorted(s for p in packets for s in p["sources"]))
        self.assertTrue(all(p["obligations"] <= 2 for p in packets))
        self.assertEqual(3, len(packets))

    def test_small_runs_have_no_packets(self) -> None:
        self.assertEqual([], design_packets.plan([{"identifier": "A-1", "source": "a.md"}] * 5, 10))
        self.assertEqual([], design_packets.plan([{"identifier": f"A-{n}", "source": "a.md"} for n in range(50)], 10))


if __name__ == "__main__":
    unittest.main()
