"""O/P/Q adaptive generation agents (EFF-C08, LOCAL-C04, LOCAL-C07 mechanics, LOCAL-C12, DGF-C05
mechanics): how many host agents may work on the pending FTD stage, on which units, with which
requested model, and why. These are the agents that GENERATE the suite, not the execution order
of its Test Cases (PM-33). A parallel procedures worker preflights only its batch; the central
agent submits the merged stage whole."""
from __future__ import annotations

import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import agent_plan  # noqa: E402
import pipeline  # noqa: E402
from common import StageError  # noqa: E402
from support import PackRun  # noqa: E402

GB = {"memory": {"available_gb": 16.0}, "gpu": {"devices": [{"free_gb": 8.0}]}}


class ConcurrencyBoundsTests(unittest.TestCase):
    def test_the_smallest_declared_bound_wins_and_is_explained(self) -> None:
        agents, bounds = agent_plan.concurrency(6, host_max_agents=None, max_agents=None, allowance="normal", slots=None)
        self.assertEqual(agent_plan.UNKNOWN_HOST_LIMIT, agents)  # unknown host limit: conservative
        self.assertTrue(next(b for b in bounds if b["bound"] == "host_limit")["binding"])
        agents, bounds = agent_plan.concurrency(6, host_max_agents=10, max_agents=3, allowance="normal", slots=5)
        self.assertEqual(3, agents)
        self.assertEqual(["user_cap"], [b["bound"] for b in bounds if b["binding"]])
        agents, _ = agent_plan.concurrency(2, host_max_agents=10, max_agents=None, allowance="normal", slots=None)
        self.assertEqual(2, agents)  # never more agents than units

    def test_a_limited_allowance_stops_admission_instead_of_maximizing_concurrency(self) -> None:
        agents, bounds = agent_plan.concurrency(8, host_max_agents=16, max_agents=None, allowance="limited", slots=None)
        self.assertEqual(1, agents)
        self.assertTrue(next(b for b in bounds if b["bound"] == "allowance")["binding"])

    def test_local_slots_count_weights_once_and_kv_per_request(self) -> None:
        small = agent_plan.local_slots(GB, 3, 4, 8192)
        self.assertEqual("FITS_GPU", small["verdict"])
        self.assertGreater(small["slots"], 1)
        need = small["weights_gb"] + small["slots"] * small["kv_per_slot_gb"]
        self.assertLessEqual(need, small["capacity_gb"] + 0.1)  # the shared weights are not multiplied
        self.assertGreater(small["weights_gb"] + (small["slots"] + 1) * small["kv_per_slot_gb"], small["capacity_gb"])
        longer = agent_plan.local_slots(GB, 3, 4, 32768)
        self.assertLess(longer["slots"], small["slots"])  # a longer context leaves fewer parallel requests
        self.assertEqual(0, agent_plan.local_slots(GB, 70, 4, 8192)["slots"])


class StagePlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.addCleanup(self.run.close)

    def test_design_and_expansion_stay_central(self) -> None:
        self.run.start()
        plan = agent_plan.plan(self.run.run_dir, host_max_agents=8)
        self.assertEqual(("design", "CENTRAL", 1), (plan["stage"], plan["mode"], plan["agents"]))
        self.run.submit("design")
        self.assertEqual("CENTRAL", agent_plan.plan(self.run.run_dir, host_max_agents=8)["mode"])
        self.assertTrue((self.run.run_dir / "agent-plan.json").is_file())

    def test_procedures_run_in_bounded_waves_with_area_models(self) -> None:
        self.run.through("expansion")
        plan = agent_plan.plan(self.run.run_dir, host_max_agents=2, min_items_per_agent=1, area_models={"Invitations": "small-model",
                                                                                 "Unknown area": "x"})
        self.assertEqual(("procedures", "PARALLEL", 2), (plan["stage"], plan["mode"], plan["agents"]))
        families = {u["unit"]: u for u in plan["units"]}
        self.assertEqual({"Invitations", "Role permissions", "Seat limit"}, set(families) - {None})
        self.assertEqual("small-model", families["Invitations"]["requested_model"])
        self.assertIsNone(families["Seat limit"]["requested_model"])  # no stage model: the host's main model
        self.assertEqual(["Unknown area"], plan["unused_area_models"])
        self.assertEqual(-(-len(plan["units"]) // 2), plan["waves"])
        self.assertTrue(any("not the execution order of Test Cases" in rule for rule in plan["rules"]))
        tests = sorted(t for u in plan["units"] for t in u["items"])
        self.assertEqual(len(tests), len(set(tests)))  # no Test Case owned by two workers

    def test_small_work_stays_sequential_by_default(self) -> None:
        self.run.through("expansion")
        plan = agent_plan.plan(self.run.run_dir, host_max_agents=16)
        items = sum(len(u["items"]) for u in plan["units"])
        self.assertLess(items, agent_plan.MIN_ITEMS_PER_AGENT)
        self.assertEqual(("SEQUENTIAL", 1), (plan["mode"], plan["agents"]))
        self.assertEqual(["workload"], [b["bound"] for b in plan["bounds"] if b["binding"] and b["value"] == 1
                                        and b["bound"] != "units"])
        agents, _ = agent_plan.concurrency(6, host_max_agents=16, max_agents=None, allowance="normal", slots=None,
                                           items=120)
        self.assertEqual(4, agents)  # a large portfolio still runs in parallel

    def test_a_local_model_that_does_not_fit_blocks_without_fallback(self) -> None:
        self.run.through("expansion")
        plan = agent_plan.plan(self.run.run_dir, local_model={"params_b": 70}, resources=GB)
        self.assertEqual("BLOCKED", plan["mode"])
        self.assertIn("no automatic cloud fallback", plan["reason"])
        fits = agent_plan.plan(self.run.run_dir, host_max_agents=16, min_items_per_agent=1, local_model={"params_b": 3}, resources=GB)
        self.assertTrue(any(b["bound"] == "local_slots" for b in fits["bounds"]))

    def test_invalid_limits_are_refused(self) -> None:
        self.run.start()
        with self.assertRaises(ValueError):
            agent_plan.plan(self.run.run_dir, host_max_agents=0)
        with self.assertRaises(ValueError):
            agent_plan.plan(self.run.run_dir, allowance="unlimited")
        with self.assertRaises(ValueError):
            agent_plan.plan(self.run.run_dir, min_items_per_agent=0)
        with self.assertRaises(ValueError):
            agent_plan.plan(self.run.run_dir, area_models={"Invitations": "bad model name"})


class BatchPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.run = PackRun("saas-accounts")
        self.addCleanup(self.run.close)
        self.run.through("expansion")
        self.full = deepcopy(self.run.pack["stages"]["procedures"])
        tests = pipeline._all_tests(self.run.run_dir)
        self.family = {t["key"]: t["family"] for t in tests}
        self.by_family: dict[str, dict] = {}
        for item in self.full["procedures"]:
            family = self.family.get(item["test"]) or next(t["family"] for t in tests if t["id"] == item["test"])
            self.by_family.setdefault(family, {"procedures": []})["procedures"].append(item)

    def test_each_worker_preflights_its_family_and_the_merge_is_submitted_whole(self) -> None:
        for family, payload in self.by_family.items():
            result = pipeline.submit_stage(self.run.run_dir, "procedures", payload, check=True, batch=[family])
            self.assertFalse(result["recorded"])
        self.assertFalse(pipeline.draft_path(self.run.run_dir, "procedures").is_file())
        merged = pipeline.merge_payloads(list(self.by_family.values()))
        with self.assertRaises(StageError):  # a batch alone is never the stage
            pipeline.submit_stage(self.run.run_dir, "procedures", next(iter(self.by_family.values())))
        pipeline.submit_stage(self.run.run_dir, "procedures", merged)

    def test_a_batch_cannot_reach_outside_its_scope_or_carry_plan_wide_fields(self) -> None:
        families = list(self.by_family)
        mine, other = self.by_family[families[0]], self.by_family[families[1]]
        stray = {"procedures": mine["procedures"] + other["procedures"][:1]}
        with self.assertRaisesRegex(StageError, "outside this batch"):
            pipeline.submit_stage(self.run.run_dir, "procedures", stray, check=True, batch=[families[0]])
        with self.assertRaisesRegex(StageError, "plan-wide"):
            pipeline.submit_stage(self.run.run_dir, "procedures", {**mine, "execution_plan": {"phases": []}},
                                  check=True, batch=[families[0]])
        with self.assertRaisesRegex(StageError, "unknown Scenario Family"):
            pipeline.submit_stage(self.run.run_dir, "procedures", mine, check=True, batch=["No such family"])
        incomplete = {"procedures": mine["procedures"][1:]}
        if incomplete["procedures"]:
            with self.assertRaisesRegex(StageError, "have no procedure"):
                pipeline.submit_stage(self.run.run_dir, "procedures", incomplete, check=True, batch=[families[0]])
        with self.assertRaises(ValueError):  # recording a batch is the central agent's job
            pipeline.submit_stage(self.run.run_dir, "procedures", mine, batch=[families[0]])


if __name__ == "__main__":
    unittest.main()
