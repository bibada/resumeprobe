import json
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import resumeprobe
from resumeprobe.service import serve


class SDKTest(unittest.TestCase):
    def test_invoke_adapter_gets_only_durable_progress(self):
        seen = []

        class Flow:
            def invoke(self, state):
                seen.append(state)
                done = state["completed"]
                if done:
                    return dict(name="notify", arguments={"target": done["ticket"]})
                return dict(name="ticket", arguments={})

        row = resumeprobe.run_case(decider=Flow())
        self.assertTrue(row["ok"])
        self.assertEqual(seen, [{"completed": {}}, {"completed": {}}, {"completed": {"ticket": 1}}])
        self.assertEqual(row["mode"], "adapter")

    def test_two_endpoints_and_no_secret_in_artifacts(self):
        seen = []

        class Chat(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, self.headers.get("Authorization"), data["model"]))
                done = json.loads(data["messages"][0]["content"].split("IDs: ")[1])
                call = dict(name="ticket", arguments="{}")
                if done:
                    call = dict(name="notify", arguments=json.dumps({"target": done["ticket"]}))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"tool_calls": [{"function": call}]}}],
                                             "usage": {"prompt_tokens": 8, "completion_tokens": 3}}).encode())

        with serve(Chat) as url, tempfile.TemporaryDirectory() as out:
            configs = [dict(name=k, model=k, endpoint=url + "/" + k, key_env=k) for k in ("one", "two")]
            rows = resumeprobe.benchmark(configs, out, environment={"one": "secret1", "two": "secret2"},
                                         policies=("stable_key",))
            self.assertEqual(seen, [("/one", "Bearer secret1", "one")] * 3 + [("/two", "Bearer secret2", "two")] * 3)
            self.assertEqual([r["metrics"]["prompt_tokens"] for r in rows], [24, 24])
            self.assertTrue(all(r["ok"] for r in rows))
            for path in Path(out).iterdir():
                self.assertNotIn("secret", path.read_text(encoding="utf8"))

    def test_rejects_unsupported_config_before_execution(self):
        with self.assertRaises(ValueError):
            resumeprobe.run_case(cut="invalid")
        with self.assertRaises(ValueError):
            resumeprobe.benchmark([dict(key="not-allowed")], ".", environment={})
