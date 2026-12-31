import sqlite3
import tempfile
import unittest
from pathlib import Path

import json
import os
from http.server import BaseHTTPRequestHandler
from unittest.mock import patch

from resumeprobe.agent import choose
from resumeprobe.probe import evaluate, worker
from resumeprobe.service import serve, tool, tools


class RecoveryTest(unittest.TestCase):
    def test_lost_ack_has_observable_duplicate(self):
        for policy in ("checkpoint", "new_key"):
            self.assertEqual(evaluate(policy, "ticket.lost_ack")["effects"],
                             [(1, "ticket", None), (2, "ticket", None), (3, "notify", 2)])
        self.assertEqual(evaluate("stable_key", "ticket.lost_ack")["effects"],
                         [(1, "ticket", None), (2, "notify", 1)])

    def test_rollback_and_completed_checkpoint(self):
        for cut in ("notify.before_commit", "notify.after_checkpoint"):
            self.assertTrue(evaluate("checkpoint", cut)["ok"])

    def test_task_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            with tools(Path(folder), "dedupe", "") as url:
                for task in ("a", "a", "b"):
                    worker(Path(folder), "stable_key", 0, url, task=task)
            db = sqlite3.connect(Path(folder) / "service.db")
            self.assertEqual(db.execute("SELECT target FROM effects WHERE op='notify' ORDER BY id").fetchall(),
                             [(1,), (3,)])
            db.close()

    def test_conflicting_key(self):
        with tempfile.TemporaryDirectory() as folder:
            tool(Path(folder), "notify", "same", 1)
            with self.assertRaises(ValueError):
                tool(Path(folder), "notify", "same", 2)

    def test_contract_changes_outcome(self):
        row = evaluate("stable_key", "notify.lost_ack", "ignore")
        self.assertFalse(row["ok"])
        self.assertEqual(row["effects"], [(1, "ticket", None), (2, "notify", 1), (3, "notify", 1)])
        self.assertIn("HTTP / connection closed without response", row["trace"])

    def test_model_replans_from_checkpoint(self):
        seen = []

        class Fixture(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(data)
                pending = len(seen) == 1
                action = {"name": "ticket" if pending else "notify",
                          "arguments": "{}" if pending else '{"target": 1}'}
                msg = {"tool_calls": [{"type": "function", "function": action}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": msg}], "usage": {"prompt_tokens": 12, "completion_tokens": 3}}).encode())

        with serve(Fixture) as url, patch.dict(os.environ, PROBE_MODEL="fixture", PROBE_ENDPOINT=url,
                                                PROBE_API_KEY=""):
            row = evaluate("stable_key", "notify.lost_ack", mode="model")
            self.assertTrue(row["ok"])
            self.assertIn("notify / reused #2", row["trace"])
            self.assertEqual(len(seen), 3)
            self.assertEqual(row["metrics"]["prompt_tokens"], 36)
            self.assertEqual(row["metrics"]["completion_tokens"], 9)
            self.assertEqual(seen[1], seen[2])
            self.assertIn('"ticket": 1', seen[2]["messages"][0]["content"])
            with self.assertRaises(ValueError):
                choose({"ticket": 99})

    def test_wrong_ticket_does_not_abort_comparison(self):
        import subprocess
        import sys

        class WrongTarget(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                pending = '"ticket":' not in data["messages"][0]["content"]
                action = {"name": "ticket" if pending else "notify",
                          "arguments": "{}" if pending else '{"target": 1}'}
                msg = {"tool_calls": [{"type": "function", "function": action}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": msg}]}).encode())

        with tempfile.TemporaryDirectory() as out, serve(WrongTarget) as url:
            subprocess.run([sys.executable, str(Path(__file__).with_name("probe.py")),
                            "--model", "--compare", "--out", out], check=True,
                           env=dict(os.environ, PROBE_MODEL="fixture", PROBE_ENDPOINT=url, PROBE_API_KEY=""))
            rows = json.loads((Path(out) / "runs.json").read_text())
            self.assertEqual([row["ok"] for row in rows], [False, False, True])
            for row in rows[:2]:
                self.assertTrue(row["restarted"])
                self.assertEqual(row["effects"], [[1, "ticket", None], [2, "ticket", None]])
                self.assertIn("decision rejected / expected ticket #2, got #1", row["findings"])
            self.assertIn("expected ticket #2", (Path(out) / "index.html").read_text(encoding="utf8"))

    def test_uncertain_lookup_stops_before_duplicate(self):
        row = evaluate("adaptive", "ticket.lost_ack", "ignore", lookup_enabled=False)
        self.assertTrue(row["held"])
        self.assertFalse(row["ok"])
        self.assertEqual(row["effects"], [(1, "ticket", None)])

    def test_reconciliation_restores_without_replaying(self):
        row = evaluate("adaptive", "notify.before_checkpoint", "ignore")
        self.assertTrue(row["ok"])
        self.assertIn("recovery / restored notify #2", row["trace"])
        self.assertEqual(row["trace"].count("scripted / notify"), 1)
        retry = evaluate("adaptive", "ticket.before_commit", "ignore")
        self.assertIn("recovery / ticket absent, retry", retry["trace"])
        self.assertTrue(retry["ok"])

    def test_missing_usage_is_not_zero_cost(self):
        from resumeprobe.reporting import summarize
        with patch.dict(os.environ, PROBE_INPUT_USD_PER_M="1", PROBE_OUTPUT_USD_PER_M="3"):
            calls = [{"ms": 1, "prompt_tokens": 200, "completion_tokens": 50}]
            self.assertAlmostEqual(summarize(calls, 10)["estimated_usd"], 0.00035)
            self.assertNotIn("estimated_usd", summarize(calls + [{"ms": 2}], 12))
