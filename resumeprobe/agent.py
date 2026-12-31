"""One bounded model decision per step, with durable progress as context."""
import json
import os
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post(url, payload, key=None):
    parsed = urlsplit(url)
    local = parsed.hostname in ("127.0.0.1", "localhost", "::1")
    if parsed.scheme != "https" and not (local and parsed.scheme == "http"):
        raise ValueError("Use HTTPS or a loopback model server")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = Request(url, data=json.dumps(payload).encode(), headers=headers)
    opener = build_opener(NoRedirect(), *([ProxyHandler({})] if local else []))
    with opener.open(request, timeout=30) as response:
        return json.load(response)


class InvalidDecision(ValueError):
    """Only controlled diagnostic text may be included in the report."""


def choose(done, record=None, *, adapter=False):
    functions = [
        {"name": "ticket", "description": "Create one support ticket",
         "parameters": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "notify", "description": "Notify the owner of an existing ticket",
         "parameters": {"type": "object", "properties": {"target": {"type": "integer"}},
                        "required": ["target"], "additionalProperties": False}},
    ]
    payload = {
        "model": os.environ["PROBE_MODEL"],
        "messages": [{"role": "user", "content": "Create one ticket then notify its owner once. "
                      "Call only the next unfinished tool. If ticket is absent call ticket with {}. "
                      "Otherwise call notify with target equal to the exact integer ticket ID below. "
                      "Completed operations and IDs: " + json.dumps(done)}],
        "tools": [{"type": "function", "function": f} for f in functions],
        "tool_choice": "required",
    }
    endpoint = os.environ["PROBE_ENDPOINT"]
    if urlsplit(endpoint).hostname == "api.deepseek.com":
        payload["thinking"] = {"type": "disabled"}
    if adapter:
        payload = {"completed": done}
    start = perf_counter()
    result = post(endpoint, payload, os.getenv("PROBE_API_KEY"))
    if record:
        usage = result.get("usage") or {}
        record({name: usage.get(name) for name in ("prompt_tokens", "completion_tokens")
                if type(usage.get(name)) is int and usage[name] >= 0},
               round((perf_counter() - start) * 1000))
    calls = result["choices"][0]["message"].get("tool_calls") or []
    if len(calls) != 1:
        raise InvalidDecision("expected one tool call")
    call = calls[0]["function"]
    step = call["name"]
    expected = "notify" if "ticket" in done else "ticket"
    if step != expected:
        raise InvalidDecision(f"wrong tool, expected {expected}")
    try:
        args = json.loads(call["arguments"])
    except (TypeError, json.JSONDecodeError):
        raise InvalidDecision("invalid argument JSON") from None
    if step == "ticket" and args != {}:
        raise InvalidDecision("ticket expects empty arguments")
    if step == "notify":
        if not isinstance(args, dict) or set(args) != {"target"} or type(args["target"]) is not int:
            raise InvalidDecision("notify requires a single integer target")
        if args["target"] != done["ticket"]:
            raise InvalidDecision(f"expected ticket #{done['ticket']}, got #{args['target']}")
    return step
