import unittest

from resumeprobe.probe import evaluate
from resumeprobe.recovery import resolve


class ReplicaTest(unittest.TestCase):
    def run_case(self, cut, deadline=None, lag=350, proof=True, timeouts=()):
        return evaluate("adaptive", "notify." + cut, "ignore", deadline=deadline,
                        replica=dict(lag_ms=lag, proof=proof, timeouts=timeouts))

    def test_stale_negative_causes_duplicate_under_immediate_retry(self):
        row = self.run_case("lost_ack", 0)
        self.assertEqual(row["effects"], [(1, "ticket", None), (2, "notify", 1), (3, "notify", 1)])
        self.assertIn("duplicate notify / unconfirmed retry without deduplication", row["findings"])

    def test_replica_catches_up_after_timeout(self):
        row = self.run_case("lost_ack", timeouts=(100,))
        self.assertTrue(row["ok"])
        self.assertEqual([t for t in row["trace"] if t.startswith("status /")],
                         ["status / 0 ms / missing", "status / 100 ms / timeout", "status / 350 ms / committed"])
        self.assertEqual(row["trace"].count("scripted / notify"), 1)

    def test_visible_absence_and_inconclusive_absence(self):
        self.assertTrue(self.run_case("before_commit")["ok"])
        row = self.run_case("before_commit", proof=False)
        self.assertTrue(row["held"])
        self.assertEqual(row["effects"], [(1, "ticket", None)])

    def test_unknown_and_invalid_replies_never_trigger_write(self):
        for reply in ({"status": "committed", "ref": True}, {"status": "timeout"}, None, {}):
            self.assertEqual(resolve(lambda ms: reply, 0)[0], "hold")


class SimulationTest(unittest.TestCase):
    def test_lag_at_boundary_and_lag_just_beyond(self):
        from uncertainty import replay

        case = dict(committed=True, lag_ms=350, proof=False, timeouts=[])
        self.assertEqual(replay(case, 350)["action"], "restore")
        case["lag_ms"] += 1
        self.assertEqual(replay(case, 350)["outcome"], "duplicate")
        self.assertEqual(replay(case, None)["action"], "restore")

    def test_seed_and_audit(self):
        import json
        import tempfile
        from pathlib import Path
        from uncertainty import generate, run
        from verify_delay import audit

        self.assertEqual(list(generate(0, 8, "normal")), list(generate(0, 8, "normal")))
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            run(1, 10, out)
            self.assertEqual(audit(out), 120)
            path = out / "cases.jsonl"
            lines = path.read_text().splitlines()
            row = json.loads(lines[0])
            row["results"]["strict"]["writes"] += 1
            lines[0] = json.dumps(row)
            path.write_text("\n".join(lines))
            with self.assertRaises(ValueError):
                audit(out)

