from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumeprobe.batch import batch, summarize
from resumeprobe.service import serve


@contextmanager
def fixture(fail_at=None, reject_at=None):
    seen = []

    class Chat(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(data["model"])
            if len(seen) == fail_at:
                self.send_error(503, "private-response")
                return
            completed = json.loads(data["messages"][0]["content"].split("IDs: ")[1])
            call = dict(name="ticket", arguments="{}")
            if completed:
                call = dict(name="notify", arguments=json.dumps({"target": completed["ticket"]}))
            if len(seen) == reject_at:
                call["name"] = "private-response"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": {"tool_calls": [{"function": call}]}}]}).encode())

    with serve(Chat) as url, tempfile.TemporaryDirectory() as tmp:
        yield seen, dict(models=[dict(name="local", model="test", endpoint=url + "/private-path",
                                      key_env="KEY")], out=Path(tmp), environment={"KEY": "private-secret"},
                         policies=("stable_key",), repeats=2)


class BatchTest(unittest.TestCase):
    def test_usage_and_latency_only_count_observed_responses(self):
        row = dict(label="local", policy="checkpoint", findings=["duplicate ticket / no key"],
                   trace=["model / requesting decision"] * 20, held=False, ok=False,
                   metrics=dict(calls=[dict(ms=i, prompt_tokens=2, completion_tokens=1) for i in range(1, 21)]))
        stats = summarize([row])[0]
        self.assertEqual((stats["tokens"], stats["p95_ms"], stats["duplicates"]), (60, 19, 1))
        row["metrics"]["calls"].pop()
        self.assertIsNone(summarize([row])[0]["tokens"])

    def test_report_escapes_labels_and_keeps_negative_control(self):
        with fixture() as (_, opts):
            opts["models"][0]["name"] = "</script><script>alert(1)</script>"
            opts.update(policies=["checkpoint", "adaptive"], repeats=1)
            summary = batch(**opts, max_calls=6)
            self.assertEqual([x["duplicates"] for x in summary["groups"]], [1, 0])
            self.assertEqual([x["requests"] for x in summary["groups"]], [3, 2])
            page = (opts["out"] / "index.html").read_text(encoding="utf8")
            self.assertNotIn("<script>alert", page)
            self.assertEqual(json.loads(page.split("const batchSummary=")[1].split(";\n")[0]), summary)

    def test_preview_and_validation_do_not_call_any_endpoint(self):
        with fixture() as (seen, opts):
            opts["environment"] = {}
            self.assertEqual(batch(**opts)["max_requests"], 6)
            with self.assertRaises(ValueError):
                batch(**opts, max_calls=3)
            opts["environment"] = {"KEY": "ok"}
            opts["models"].append(dict(name="invalid", model="b", endpoint="http://example.org"))
            with self.assertRaises(ValueError):
                batch(**opts, max_calls=6)
            self.assertEqual(seen, [])
            self.assertEqual(list(opts["out"].iterdir()), [])

    def test_budget_and_resume(self):
        with fixture() as (seen, opts):
            first = batch(**opts, max_calls=5)
            self.assertEqual((first["pending"], len(seen)), (1, 3))
            with self.assertRaises(ValueError):
                batch(**opts, max_calls=6)
            with self.assertRaises(ValueError):
                batch(**dict(opts, repeats=3), max_calls=6, resume=True)
            batch(**opts, max_calls=5, resume=True)
            self.assertEqual(len(seen), 3)
            final = batch(**opts, max_calls=6, resume=True)
            self.assertEqual((final["completed"], final["reserved"], len(seen)), (2, 6, 6))
            self.assertEqual(final["groups"][0]["correct"], 2)
            rows = json.loads((opts["out"] / "runs.json").read_text())
            self.assertEqual([r["trial"] for r in rows], [1, 2])
            self.assertNotEqual(rows[0]["source"], rows[1]["source"])

    def test_provider_error_keeps_partial_ledger_and_pauses(self):
        with fixture(fail_at=2) as (seen, opts):
            first = batch(**opts, max_calls=6)
            self.assertEqual((first["pending"], len(seen)), (1, 2))
            row = json.loads((opts["out"] / "runs.json").read_text())[0]
            self.assertEqual(row["effects"], [[1, "ticket", None]])
            self.assertFalse(row["ok"])
            self.assertIn("model / HTTP 503", row["trace"])
            stats = batch(**opts, max_calls=6, resume=True)["groups"][0]
            self.assertEqual((stats["error"], stats["correct"], stats["requests"]), (1, 1, 5))
            for path in opts["out"].iterdir():
                self.assertNotIn(b"private-", path.read_bytes())

    def test_uncertain_reservation_is_not_replayed(self):
        with fixture(reject_at=1) as (seen, opts):
            with patch("resumeprobe.batch.evaluate", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    batch(**opts, max_calls=6)
            summary = batch(**opts, max_calls=6, resume=True)
            self.assertEqual(summary["unknown"], [1])
            self.assertEqual(summary["groups"][0]["rejected"], 1)
            self.assertEqual(len(seen), 1)
