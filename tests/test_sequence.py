import unittest

from experiments.sequence import verify
from resumeprobe import run_case
from resumeprobe.probe import evaluate


DOUBLE = ("ticket.lost_ack", "notify.lost_ack")


class SequenceTest(unittest.TestCase):
    def test_both_writes_duplicated_and_wrong_snapshot_detected(self):
        row = run_case(policy="checkpoint", cut=DOUBLE)
        verify(row, "lost_ack", "lost_ack")
        self.assertEqual(row["effects"], [(1, "ticket", None), (2, "ticket", None),
                                          (3, "notify", 2), (4, "notify", 2)])
        self.assertEqual(len(row["findings"]), 2)
        row["attempts"][1]["effects"][-1] = (3, "notify", 1)
        with self.assertRaises(ValueError):
            verify(row, "lost_ack", "lost_ack")

    def test_unknown_outcome_prevents_second_injection(self):
        row = run_case(policy="adaptive", cut=DOUBLE, lookup=False)
        self.assertTrue(row["held"])
        self.assertFalse(row["ok"])
        self.assertEqual([a["exit_code"] for a in row["attempts"]], [73, 75])
        self.assertEqual(row["effects"], [(1, "ticket", None)])

    def test_first_rollback_and_final_saved_notification(self):
        row = run_case(policy="new_key", cut=["ticket.before_commit", "notify.after_checkpoint"])
        verify(row, "before_commit", "after_checkpoint")
        self.assertEqual([len(a["effects"]) for a in row["attempts"]], [0, 2, 2])

    def test_invalid_order_and_remote_model_are_rejected_before_execution(self):
        for cut in (DOUBLE[::-1], DOUBLE[:1], DOUBLE + DOUBLE, ("ticket.bad", DOUBLE[1])):
            with self.assertRaises(ValueError):
                run_case(cut=cut)
        with self.assertRaises(ValueError):
            evaluate("checkpoint", DOUBLE, mode="model")
