"""Run the same crash harness against Python policies or named chat endpoints."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path

from .probe import CONTRACTS, CUTS, POLICIES, STEPS, evaluate
from .reporting import render
from .service import serve


@contextmanager
def bridge(decider):
    """Translate a trusted callable or invoke(state) object into a local tool-choice endpoint."""
    invoke = getattr(decider, "invoke", decider)
    if not callable(invoke):
        raise TypeError("Expected a callable or an object with invoke(state)")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.connection.settimeout(5)
            size = int(self.headers.get("Content-Length", "0"))
            if self.path != "/decision" or not 0 < size <= 16384:
                return self.send_error(400)
            request = json.loads(self.rfile.read(size))
            decision = invoke({"completed": request["completed"]})
            function = {"name": decision["name"], "arguments": json.dumps(decision["arguments"])}
            message = {"tool_calls": [{"type": "function", "function": function}]}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": message}]}).encode())

    with serve(Handler) as url:
        yield url + "/decision"


def run_case(policy="stable_key", cut="ticket.lost_ack", contract="dedupe", *,
             decider=None, lookup=True, replica=None, deadline=None):
    """Replay one isolated case. A supplied decision callback lives in the supervisor."""
    if policy not in (*POLICIES, "adaptive") or contract not in CONTRACTS:
        raise ValueError("Unknown policy or service contract")
    if cut not in {f"{s}.{c}" for s in STEPS for c in CUTS}:
        raise ValueError("Unknown interruption point")
    if deadline is not None and (policy != "adaptive" or deadline not in (0, 100, 350, 1000)):
        raise ValueError("Retry threshold requires adaptive and a supported virtual time")
    options = dict(lookup_enabled=lookup, replica=replica, deadline=deadline)
    if decider is None:
        return evaluate(policy, cut, contract, **options)
    with bridge(decider) as endpoint:
        env = dict(PROBE_MODEL="python-adapter", PROBE_ENDPOINT=endpoint, PROBE_API_KEY="")
        row = evaluate(policy, cut, contract, mode="adapter", model_env=env, **options)
    return dict(row, model="python-adapter", mode="adapter")


def write_report(rows, out):
    """Write local, self-contained HTML and machine-readable runs."""
    if not rows:
        raise ValueError("At least one case is required")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "runs.json").write_text(json.dumps(rows, indent=2, allow_nan=False), encoding="utf8")
    render(rows, out / "index.html")
    return out / "index.html"


def validate_models(models, policies, environment):
    from urllib.parse import urlsplit

    if not models or not policies or any(p not in (*POLICIES, "adaptive") for p in policies):
        raise ValueError("Expected models and valid policies")
    if len(set(policies)) != len(policies):
        raise ValueError("Duplicate policies")
    validated = []
    labels = set()
    for config in models:
        if not isinstance(config, dict) or set(config) - {"name", "model", "endpoint", "key_env"}:
            raise ValueError("Only name, model, endpoint and key_env are supported")
        if not {"name", "model", "endpoint"} <= set(config) or not all(
                isinstance(v, str) and v.strip() for v in config.values()):
            raise ValueError("Expected nonempty model name, model ID and endpoint")
        url = urlsplit(config["endpoint"])
        local = url.hostname in ("127.0.0.1", "localhost", "::1")
        if not url.hostname or url.username is not None or url.fragment or not (
                url.scheme == "https" or (local and url.scheme == "http")):
            raise ValueError("Expected HTTPS or a loopback HTTP endpoint without credentials")
        if url.port == 0:
            raise ValueError("Invalid endpoint port")
        label = config["name"]
        if not label or label in labels:
            raise ValueError("Model names must be distinct")
        labels.add(label)
        key = ""
        if "key_env" in config and environment is not None:
            key = environment.get(config["key_env"])
            if not key or not key.strip():
                raise ValueError("Required model credential is missing")
        validated.append((label, dict(PROBE_ENDPOINT=config["endpoint"], PROBE_MODEL=config["model"],
                                     PROBE_API_KEY=key)))
    return validated


def benchmark(models, out, *, environment, policies=POLICIES):
    """Compare one lost acknowledgement across explicit endpoints. Secrets stay in process environments."""
    if environment is None:
        raise ValueError("Expected an environment mapping")
    validated = validate_models(models, policies, environment)
    rows = []
    for label, env in validated:
        for policy in policies:
            row = evaluate(policy, "ticket.lost_ack", "dedupe", mode="model", model_env=env)
            rows.append(dict(row, model=env["PROBE_MODEL"], source=label))
            write_report(rows, out)
    return rows
