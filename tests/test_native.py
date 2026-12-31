import unittest
from importlib.util import find_spec

from resumeprobe.probe import evaluate


def has_saver():
    try:
        return find_spec("langgraph.checkpoint.sqlite") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(has_saver(), "requires LangGraph SQLite")
class NativeCheckpointTest(unittest.TestCase):
    def test_two_successive_native_restores(self):
        row = evaluate("adaptive", ("ticket.lost_ack", "notify.lost_ack"), "ignore", mode="native")
        self.assertTrue(row["ok"])
        self.assertEqual([line for line in row["trace"] if line.startswith("native / resume")],
                         ["native / resume ticket", "native / resume notify"])
        self.assertEqual([len(a["effects"]) for a in row["attempts"]], [1, 2, 2])

    def test_resume_from_persisted_boundary(self):
        for step, following in (("ticket", "notify"), ("notify", "finish")):
            with self.subTest(step=step):
                row = evaluate("checkpoint", step + ".after_checkpoint", mode="native")
                self.assertTrue(row["ok"])
                self.assertIn("native / persisted " + step, row["trace"])
                self.assertIn("native / resume " + following, row["trace"])
                self.assertEqual(row["trace"].count("native / " + step), 1)

    def test_uncertain_write_stays_held(self):
        row = evaluate("adaptive", "ticket.lost_ack", "ignore", mode="native", lookup_enabled=False)
        self.assertTrue(row["held"])
        self.assertFalse(row["ok"])
        self.assertEqual(row["effects"], [(1, "ticket", None)])

    def test_reconcile_pending_notification_without_replaying_it(self):
        row = evaluate("adaptive", "notify.lost_ack", "ignore", mode="native")
        self.assertTrue(row["ok"])
        self.assertIn("native / resume notify", row["trace"])
        self.assertIn("native / reuse confirmed notify", row["trace"])
        self.assertEqual(row["trace"].count("native / notify"), 1)
