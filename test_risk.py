import json
from pathlib import Path
import tempfile
import unittest

from resumeprobe.risk import Controller, WINDOW
from risk_lab import run
from verify_risk import check


class RiskTest(unittest.TestCase):
    def test_insufficient_evidence_and_eviction(self):
        c = Controller()
        self.assertIsNone(c.select()[0])
        for _ in range(WINDOW):
            c.audit(False, False)
        self.assertEqual(c.select()[0], 350)
        c.audit(True, False)
        self.assertEqual(c.select()[0], 1000)
        c.audit(True, True)
        self.assertIsNone(c.select()[0])
        for _ in range(WINDOW):
            c.audit(False, False)
        self.assertEqual(c.select()[0], 350)

    def test_alarm_only_uses_visible_negative_reads(self):
        c = Controller(use_audit=False)
        for _ in range(14):
            c.observe([(350, "timeout")])
        for _ in range(9):
            c.observe([(350, "missing")])
        self.assertEqual(c.select()[0], 350)
        c.observe([(350, "missing")])
        self.assertIsNone(c.select()[0])
        for _ in range(54):
            c.observe([(0, "committed")])
        self.assertEqual(c.select()[0], 350)

    def test_prefix_audit_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run(out, seed=1, size=52, repeats=2)
            self.assertEqual(check(out), 1300)
            path = out / "events.jsonl"
            lines = path.read_text().splitlines()
            record = json.loads(lines[0])
            record["results"]["audit"]["threshold"] = None
            lines[0] = json.dumps(record)
            path.write_text("\n".join(lines))
            with self.assertRaisesRegex(ValueError, "prefix"):
                check(out)
