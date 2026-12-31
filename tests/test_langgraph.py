import importlib.util
import unittest

from resumeprobe.graph import route
from resumeprobe.probe import evaluate


class RoutingTest(unittest.TestCase):
    def test_resume_after_each_durable_step(self):
        self.assertEqual(route({"completed": {}}), "ticket")
        self.assertEqual(route({"completed": {"ticket": 7}}), "notify")
        self.assertEqual(route({"completed": {"ticket": 7, "notify": 8}}), "finish")


@unittest.skipUnless(importlib.util.find_spec("langgraph"), "requires the langgraph extra")
class GraphCrashTest(unittest.TestCase):
    def test_ledger_after_restart(self):
        for step in ("ticket", "notify"):
            for policy, contract, duplicate in (
                ("checkpoint", "dedupe", True),
                ("new_key", "dedupe", True),
                ("stable_key", "dedupe", False),
                ("stable_key", "ignore", True),
                ("adaptive", "ignore", False),
            ):
                with self.subTest(step=step, policy=policy, contract=contract):
                    row = evaluate(policy, step + ".lost_ack", contract, mode="langgraph")
                    self.assertTrue(row["restarted"])
                    self.assertIn("langgraph / start attempt 1", row["trace"])
                    self.assertEqual(row["ok"], not duplicate)
                    self.assertEqual(sum(op == step for _, op, _ in row["effects"]), 1 + duplicate)

    def test_completed_graph_restarts_without_writing(self):
        row = evaluate("checkpoint", "notify.after_checkpoint", mode="langgraph")
        self.assertTrue(row["ok"])
        self.assertEqual(row["trace"][-1], "langgraph / start attempt 1")

    def test_ambiguous_write_is_held_before_graph_restart(self):
        row = evaluate("adaptive", "ticket.lost_ack", "ignore", mode="langgraph", lookup_enabled=False)
        self.assertTrue(row["held"])
        self.assertEqual(row["effects"], [(1, "ticket", None)])
