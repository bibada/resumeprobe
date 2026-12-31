import unittest

from policy_lab import ACTIONS, decide, fit, scenarios
from resumeprobe.probe import evaluate


class PolicyTest(unittest.TestCase):
    def test_training_boundary(self):
        for rows in ([], [{"contract": "ignore", "lookup": False, "cut": "notify.lost_ack",
                          "policy": "stable_key"}]):
            with self.assertRaises(ValueError):
                fit(rows)

    def test_empirical_outcomes_control_the_choice(self):
        rows = []
        for c, q, cut in scenarios("ticket"):
            for action in ACTIONS:
                rows.append(dict(contract=c, lookup=q, cut=cut, policy=action, restarted=True,
                                 mode="scripted", ok=True, held=False, effects=[[1, "ticket", None]]))
        self.assertEqual(decide(fit(rows), "dedupe", True), "stable_key")
        for row in rows:
            if row["policy"] == "stable_key":
                row.update(ok=False, effects=[[1, "ticket", None], [2, "ticket", None]])
        table = fit(rows)
        self.assertEqual(decide(table, "dedupe", True), "adaptive")
        self.assertEqual(decide(table, "unknown", True), "hold")
        self.assertEqual(decide(table, "dedupe", None), "hold")

    def test_hold_preserves_effect_without_claiming_success(self):
        row = evaluate("learned", "notify.lost_ack", "ignore", lookup_enabled=False, action="hold")
        self.assertTrue(row["held"])
        self.assertFalse(row["ok"])
        self.assertEqual(row["effects"], [(1, "ticket", None), (2, "notify", 1)])
        self.assertEqual(row["trace"].count("scripted / notify"), 1)
