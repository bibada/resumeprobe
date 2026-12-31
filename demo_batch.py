"""Generate a new, credential-free batch demo using only the loopback interface."""
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from resumeprobe.batch import batch
from resumeprobe.service import serve


class ScriptedChat(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        completed = json.loads(payload["messages"][0]["content"].split("IDs: ")[1])
        function = dict(name="ticket", arguments="{}")
        if "ticket" in completed:
            function = dict(name="notify", arguments=json.dumps({"target": completed["ticket"]}))
        response = {"choices": [{"message": {"tool_calls": [{"function": function}]}}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode())


def build_batch(destination):
    with TemporaryDirectory() as tmp, serve(ScriptedChat) as endpoint:
        models = [dict(name="Local HTTP fixture", model="scripted-tool-calls", endpoint=endpoint)]
        options = dict(environment={}, repeats=3, policies=("checkpoint", "stable_key", "adaptive"))
        first = batch(models, tmp, max_calls=9, **options)
        summary = batch(models, tmp, max_calls=27, resume=True, **options)
        if first["completed"] != 3 or summary["completed"] != 9:
            raise ValueError("Unexpected reservation or resume result")
        results = [(g["correct"], g["duplicates"], g["requests"]) for g in summary["groups"]]
        if results != [(0, 3, 9), (3, 0, 9), (3, 0, 6)]:
            raise ValueError("Unexpected local tool effects or request counts")
        page = (Path(tmp) / "index.html").read_text(encoding="utf8")
        if json.loads(page.split("const batchSummary=")[1].split(";\n")[0]) != summary:
            raise ValueError("Embedded batch metrics differ from observed results")
        destination.write_text(page, encoding="utf8")
