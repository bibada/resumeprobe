"""The supervisor hosts the tool endpoint outside the disposable worker."""
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import sqlite3
from threading import Thread

from resumeprobe.recovery import observe


def event(root, text):
    with (root / "events").open("a", encoding="utf8") as log:
        print(text, file=log)


class DropResponse(Exception):
    pass


def tool(root, step, key, target, cut="", operation=None):
    with closing(sqlite3.connect(root / "service.db")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS effects(id INTEGER PRIMARY KEY, op TEXT, token TEXT UNIQUE, target INTEGER, operation TEXT)")
        with db:
            row = db.execute("SELECT id, op, target FROM effects WHERE token=?", (key,)).fetchone()
            if row:
                if row[1:] != (step, target):
                    raise ValueError("same key with different intent")
                event(root, f"{step} / reused #{row[0]}")
                return row[0]
            ref = db.execute("INSERT INTO effects(op,token,target,operation) VALUES(?,?,?,?)", (step, key, target, operation)).lastrowid
            if cut == step + ".before_commit":
                event(root, f"{step} / rollback")
                raise DropResponse
        event(root, f"{step} / committed #{ref}")
        if cut == step + ".lost_ack":
            raise DropResponse
        return ref


@contextmanager
def serve(handler):
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.03,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def lookup(root, operation, step, target):
    # Only a serialized, authoritative service may return a definitive negative.
    with closing(sqlite3.connect(root / "service.db")) as db:
        rows = db.execute("SELECT id,op,target FROM effects WHERE operation=?", (operation,)).fetchall()
    if not rows:
        return {"status": "absent"}
    if len(rows) != 1 or rows[0][1:] != (step, target):
        return {"status": "unknown"}
    return {"status": "committed", "ref": rows[0][0]}


@contextmanager
def tools(root, contract, cut, lookup_enabled=True, replica=None):
    schedule = (cut,) if isinstance(cut, str) else cut
    faults = {point.partition(".")[0]: point for point in schedule}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.connection.settimeout(5)
            if self.path not in ("/execute", "/status"):
                return self.send_error(404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    return self.send_error(400)
                data = json.loads(self.rfile.read(size))
                step, key, target = data["step"], data["key"], data["target"]
                if step not in ("ticket", "notify") or (key is not None and not isinstance(key, str)):
                    return self.send_error(400)
                if (step == "ticket" and target is not None) or (step == "notify" and type(target) is not int):
                    return self.send_error(400)
                if self.path == "/status":
                    reply = lookup(root, key, step, target) if lookup_enabled and key else {"status": "unknown"}
                    if replica is not None:
                        reply = observe(reply, replica, data.get("at_ms", 0))
                else:
                    ref = tool(root, step, key if contract == "dedupe" else None, target,
                               faults.get(step, ""), operation=key)
                    reply = {"ref": ref}
            except DropResponse:
                del faults[step]
                self.close_connection = True
                return
            except (KeyError, TypeError, ValueError):
                return self.send_error(400)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

    with serve(Handler) as url:
        yield url + "/execute"
