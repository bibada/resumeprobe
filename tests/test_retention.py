import tempfile
import unittest
from pathlib import Path

from resumeprobe import run_case
from resumeprobe.retention import CUTS, verify_case, verify_matrix
from resumeprobe.service import RetentionClock, lookup, tool


class RetentionTest(unittest.TestCase):
    def test_reuse_does_not_refresh_ttl_or_erase_business_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            clock = RetentionClock(10, [9, 1], 2)

            def write():
                return tool(root, "ticket", "k", None, operation="op", clock=clock)

            self.assertEqual(write(), 1)
            clock.restart(0)
            self.assertEqual(write(), 1)
            clock.restart(1)
            self.assertEqual(lookup(root, "op", "ticket", None), {"status": "committed", "ref": 1})
            self.assertEqual(write(), 2)
            self.assertEqual(write(), 2)
            self.assertEqual(lookup(root, "op", "ticket", None), {"status": "unknown"})

    def test_each_write_has_its_own_expiration(self):
        for gaps, counts in (((9, 9), [1, 2, 2]), ((10, 9), [1, 3, 3]), ((9, 11), [1, 2, 3])):
            with self.subTest(gaps=gaps):
                row = run_case(cut=CUTS, ttl_ms=10, restart_ms=gaps)
                verify_case(row)
                self.assertEqual([len(a["effects"]) for a in row["attempts"]], counts)
                if not row["ok"]:
                    self.assertIn("deduplication key expired", row["findings"][0])

    def test_status_wait_can_cross_the_boundary(self):
        replica = dict(timeouts=[], lag_ms=350, proof=True)
        row = run_case(policy="adaptive", ttl_ms=150, restart_ms=50, deadline=100, replica=replica)
        self.assertFalse(row["ok"])
        self.assertIn("ticket / expired #1 at 150 ms, replay at 150 ms", row["trace"])
        self.assertEqual(row["attempts"][-1]["service_ms"], 150)
        safe = run_case(policy="adaptive", ttl_ms=150, restart_ms=50, replica=replica)
        self.assertTrue(safe["ok"])
        self.assertEqual(safe["attempts"][-1]["service_ms"], 400)

    def test_rejects_incomplete_or_invalid_experiments(self):
        for ttl, wait in ((None, 1), (1, None), (0, 1), (True, 1), (1, -1), (10, [1, 2])):
            with self.assertRaises(ValueError):
                run_case(ttl_ms=ttl, restart_ms=wait)
        with self.assertRaises(ValueError):
            run_case(contract="ignore", ttl_ms=100, restart_ms=1)
        with self.assertRaises(ValueError):
            verify_matrix([], 10, ("scripted",))
