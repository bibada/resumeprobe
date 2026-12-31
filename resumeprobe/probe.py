"""Crash/restart harness for HTTP tool calls."""
import argparse
from contextlib import closing
from http.client import RemoteDisconnected
from urllib.error import HTTPError, URLError
import itertools
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from time import perf_counter
from resumeprobe.recovery import resolve
from resumeprobe.reporting import render, summarize

from resumeprobe.agent import InvalidDecision, choose, post
from resumeprobe.service import RetentionClock, event, tools

STEPS = ("ticket", "notify")
CUTS = ("before_commit", "lost_ack", "before_checkpoint", "after_checkpoint")
POLICIES = ("checkpoint", "new_key", "stable_key")
CONTRACTS = ("dedupe", "ignore")
CRASH = 73
REJECTED = 74
HELD = 75


def schedule_for(cut):
    if isinstance(cut, str) and cut in {f"{s}.{c}" for s in STEPS for c in CUTS}:
        return (cut,)
    if isinstance(cut, (list, tuple)) and len(cut) == len(STEPS) and all(
            point in [f"{step}.{boundary}" for boundary in CUTS]
            for step, point in zip(STEPS, cut)):
        return tuple(cut)
    raise ValueError("Expected one interruption or a ticket interruption followed by a notify interruption")


def ledger(root):
    with closing(sqlite3.connect(root / "service.db")) as db:
        created = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='effects'").fetchone()
        return db.execute("SELECT id,op,target FROM effects ORDER BY id").fetchall() if created else []


def save(state, task, step, ref):
    with state:
        state.execute("INSERT INTO progress VALUES(?,?,?)", (task, step, ref))
        state.execute("DELETE FROM pending WHERE task=?", (task,))


def reconcile(root, state, task, done, url, deadline=None):
    pending = state.execute("SELECT op,token FROM pending WHERE task=?", (task,)).fetchone()
    if not pending:
        return
    step, key = pending
    if step in done:
        # A native graph checkpoint may have committed since the intent was logged.
        with state:
            state.execute("DELETE FROM pending WHERE task=?", (task,))
        return
    def read(ms):
        try:
            return post(url.rsplit("/", 1)[0] + "/status",
                        dict(step=step, key=key, target=done.get("ticket"), at_ms=ms))
        except (OSError, ValueError):
            return {}

    action, ref, history = resolve(read, deadline)
    for ms, status in history:
        event(root, f"status / {ms} ms / {status}")
    if action == "retry":
        reason = "absent" if history[-1][1] == "absent" else "unconfirmed"
        event(root, f"recovery / {step} {reason}, retry")
    elif action == "restore":
        save(state, task, step, ref)
        done[step] = ref
        event(root, f"recovery / restored {step} #{ref}")
    else:
        event(root, "recovery / unknown, hold")
        raise SystemExit(HELD)


def worker(root, policy, attempt, url, cut="", mode="scripted", task="case-42"):
    with closing(sqlite3.connect(root / "worker.db")) as state:
        state.execute("CREATE TABLE IF NOT EXISTS progress(task TEXT, op TEXT, ref INTEGER, PRIMARY KEY(task,op))")
        state.execute("CREATE TABLE IF NOT EXISTS pending(task TEXT PRIMARY KEY, op TEXT, token TEXT)")
        native = mode == "native"
        done = {} if native else dict(state.execute("SELECT op,ref FROM progress WHERE task=?", (task,)))
        recovery = policy
        if policy == "learned" and state.execute("SELECT 1 FROM pending WHERE task=?", (task,)).fetchone():
            recovery = (root / "action").read_text(encoding="utf8")
            event(root, f"policy / {recovery}")
            if recovery == "hold":
                event(root, "recovery / unknown, hold")
                raise SystemExit(HELD)
        def recover():
            if recovery != "adaptive":
                return
            config = root / "deadline"
            deadline = json.loads(config.read_text()) if config.exists() else None
            reconcile(root, state, task, done, url, deadline)

        if not native:
            recover()

        def record(usage, ms):
            with (root / "usage").open("a", encoding="utf8") as log:
                print(json.dumps(dict(usage, ms=ms)), file=log)

        def execute(step):
            if native and step in done:
                # Reconciliation confirmed the pending node's external write.
                event(root, f"native / reuse confirmed {step}")
                return
            event(root, f"{mode} / {step}")
            key = None if policy == "checkpoint" else json.dumps([task, step, attempt if policy == "new_key" else 0])
            if policy in ("adaptive", "learned"):
                with state:
                    state.execute("INSERT OR REPLACE INTO pending VALUES(?,?,?)", (task, step, key))
            try:
                ref = post(url, dict(step=step, key=key, target=done.get("ticket")))["ref"]
            except RemoteDisconnected:
                if cut not in (step + ".before_commit", step + ".lost_ack"):
                    raise
                event(root, "HTTP / connection closed without response")
                os._exit(CRASH)
            event(root, f"{step} / received #{ref}")
            if cut == step + ".before_checkpoint":
                os._exit(CRASH)
            done[step] = ref
            if native:
                return
            save(state, task, step, ref)
            event(root, f"{step} / saved #{ref}")
            if cut == step + ".after_checkpoint":
                os._exit(CRASH)
        if native:
            from .graph import run_native
            event(root, f"native / start attempt {attempt}")
            if run_native(root, task, attempt, cut, done, execute, recover):
                os._exit(CRASH)
            return
        if mode == "langgraph":
            from .graph import run_graph
            event(root, f"langgraph / start attempt {attempt}")
            run_graph(done, execute)
            return

        while len(done) < len(STEPS):
            if mode in ("model", "adapter"):
                event(root, "model / requesting decision")
                try:
                    step = choose(done, record, adapter=mode == "adapter")
                except InvalidDecision as exc:
                    event(root, f"decision rejected / {exc}")
                    raise SystemExit(REJECTED)
                except HTTPError as exc:
                    event(root, f"model / HTTP {exc.code}")
                    raise SystemExit(2)
                except (TimeoutError, URLError) as exc:
                    event(root, f"model / network error {type(exc).__name__}")
                    raise SystemExit(2)
                except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                    event(root, "model / invalid response, tool choice or target")
                    raise SystemExit(2)
            else:
                step = STEPS[len(done)]
            execute(step)



def evaluate(policy, cut, contract="dedupe", mode="scripted", journal=None, lookup_enabled=True, action=None,
             replica=None, deadline=None, model_env=None, capture_errors=False, ttl_ms=None, restart_ms=None):
    schedule = schedule_for(cut)
    clock = None
    if ttl_ms is not None or restart_ms is not None:
        if contract != "dedupe" or mode == "model":
            raise ValueError("Finite retention requires a deduplicating service and local execution")
        clock = RetentionClock(ttl_ms, restart_ms, len(schedule))
    if len(schedule) > 1 and (mode == "model" or policy == "learned"):
        raise ValueError("Multiple interruptions require a local policy and decision source")
    cut = "+".join(schedule)
    start = perf_counter()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if deadline is not None:
            (root / "deadline").write_text(json.dumps(deadline))
        if policy == "learned":
            if action not in ("stable_key", "adaptive", "hold"):
                raise ValueError("Missing or invalid recovery action")
            (root / "action").write_text(action, encoding="utf8")
        rejected = False
        held = False
        failure = None
        attempts = []
        with tools(root, contract, schedule, lookup_enabled, replica, clock) as url:
            for attempt, point in enumerate((*schedule, "none")):
                if clock and attempt:
                    clock.restart(attempt - 1)
                    event(root, f"clock / restart at {clock.now} ms / TTL {clock.ttl} ms")
                exit_code = None
                try:
                    result = subprocess.run(
                        [sys.executable, "-m", "resumeprobe", "--worker", folder, policy, str(attempt),
                         url, point, mode], timeout=90,
                        env=dict(os.environ, **model_env) if model_env else None,
                    )
                    exit_code = result.returncode
                except subprocess.TimeoutExpired:
                    event(root, "worker / timeout")
                    if capture_errors and mode == "model":
                        failure = "worker timeout"
                        break
                    raise
                finally:
                    attempts.append(dict(attempt=attempt, planned_cut=point, exit_code=exit_code,
                                         effects=ledger(root)))
                    if clock:
                        attempts[-1]["service_ms"] = clock.now
                    if journal:
                        events = root / "events"
                        trace = events.read_text(encoding="utf8") if events.exists() else ""
                        journal.write_text(f"{contract} / {policy} / {cut} / attempt {attempt}\n{trace}", encoding="utf8")
                if result.returncode == HELD:
                    held = True
                    break
                if result.returncode == REJECTED:
                    rejected = True
                    break
                if result.returncode == 2 and capture_errors and mode == "model":
                    failure = "model request failed"
                    break
                if result.returncode != (CRASH if point != "none" else 0):
                    raise RuntimeError(f"{policy} at {cut}, attempt {attempt}: unexpected exit {result.returncode}")
                if result.returncode == CRASH:
                    event(root, "EXIT 73 / restart")
        effects = attempts[-1]["effects"]
        ok = not failure and not held and not rejected and len(effects) == 2 and effects[0][1:] == ("ticket", None) and effects[1][1:] == ("notify", effects[0][0])
        trace = (root / "events").read_text(encoding="utf8").splitlines()
        findings = ["unknown outcome / held"] if held else []
        if failure:
            findings.append("execution error / " + failure)
        if rejected:
            findings.append(trace[-1])
        for op in STEPS:
            if sum(effect[1] == op for effect in effects) > 1:
                reason = "no key" if policy == "checkpoint" else (
                    "server ignores key" if contract == "ignore" else
                    "key changed on restart" if policy == "new_key" else "unexpected replay")
                if any(line.startswith(f"{op} / expired #") for line in trace):
                    reason = "deduplication key expired"
                elif f"recovery / {op} unconfirmed, retry" in trace:
                    reason = "unconfirmed retry without deduplication"
                findings.append(f"duplicate {op} / {reason}")
        log = root / "usage"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        timing = dict(ttl_ms=clock.ttl, restart_ms=list(clock.gaps)) if clock else {}
        return dict(metrics=summarize(calls, round((perf_counter()-start)*1000)), held=held, **timing,
                    policy=policy, contract=contract, mode=mode, cut=cut, ok=ok, effects=effects,
                    restarted="EXIT 73 / restart" in trace, attempts=attempts, findings=findings, trace=trace)



def main():
    parser = argparse.ArgumentParser(description="ResumeProbe - local crash lab", epilog="Subcommands: retention, batch CONFIG, benchmark CONFIG, report SOURCES --out PAGE, --version")
    parser.add_argument("--worker", nargs=6, help=argparse.SUPPRESS)
    parser.add_argument("--out", type=Path)
    engine = parser.add_mutually_exclusive_group()
    engine.add_argument("--langgraph", action="store_true", help="Execute tool nodes in a LangGraph worker")
    engine.add_argument("--native", action="store_true", help="Resume LangGraph from its own SQLite checkpoints")
    engine.add_argument("--model", action="store_true", help="Use a configured Chat Completions endpoint")
    parser.add_argument("--adaptive", action="store_true", help="Include reconciliation in model or comparison runs")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--compare", action="store_true", help="Compare policies on a lost ticket acknowledgement")
    selection.add_argument("--full", action="store_true", help="Run all baseline cases with the model")
    selection.add_argument("--sequence", nargs=2, metavar=("TICKET_CUT", "NOTIFY_CUT"),
                           help="Crash twice, e.g. ticket.lost_ack notify.lost_ack (offline only)")
    args = parser.parse_args()
    if args.worker:
        folder, policy, attempt, url, cut, mode = args.worker
        worker(Path(folder), policy, int(attempt), url, cut, mode)
        return
    if args.sequence:
        if args.model:
            parser.error("--sequence does not support --model")
        try:
            schedule_for(args.sequence)
        except ValueError as exc:
            parser.error(str(exc))
    if args.model and not all(os.getenv(k) for k in ("PROBE_MODEL", "PROBE_ENDPOINT")):
        parser.error("Set PROBE_MODEL and PROBE_ENDPOINT first")
    mode = "model" if args.model else "scripted"
    if args.langgraph or args.native:
        from importlib.util import find_spec
        try:
            installed = find_spec("langgraph.checkpoint.sqlite" if args.native else "langgraph.graph")
        except ModuleNotFoundError:
            installed = None
        if installed is None:
            parser.error('Install the optional runtime with python -m pip install ".[langgraph]"')
        mode = "native" if args.native else "langgraph"
    policies = POLICIES + ("adaptive",) if args.adaptive or not (args.model or args.compare) else POLICIES
    cuts = [f"{s}.{c}" for s in STEPS for c in CUTS]
    contracts = CONTRACTS
    if args.compare:
        contracts, cuts = ("dedupe",), ["ticket.lost_ack"]
    elif args.sequence:
        cuts = [args.sequence]
    elif args.model and not args.full:
        contracts, cuts = ("dedupe",), ["ticket.lost_ack"]
        policies = ("adaptive" if args.adaptive else "stable_key",)
    out = args.out or Path("report-model" if args.model else "report")
    if (args.langgraph or args.native) and not args.out:
        out = out / mode
    if args.compare and not args.out:
        out = out / "compare"
    if args.sequence and not args.out:
        out = out / "sequence" / "+".join(args.sequence)
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    for contract, policy, cut in itertools.product(contracts, policies, cuts):
        journal = out / "status.txt"
        label = "+".join(schedule_for(cut))
        print(f"Running {contract} / {policy} / {label}", flush=True)
        journal.write_text(f"Starting {policy} / {label}", encoding="utf8")
        try:
            row = evaluate(policy, cut, contract, mode, journal)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            print(journal.read_text(encoding="utf8"), file=sys.stderr)
            raise SystemExit(f"Run interrupted. See {journal} ({type(exc).__name__})")
        if args.model:
            row["model"] = os.environ["PROBE_MODEL"]
        rows.append(row)
        (out / "runs.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
    render(rows, out / "index.html")
    journal.write_text(f"Completed {len(rows)} cases. See runs.json", encoding="utf8")
    for contract, policy in itertools.product(CONTRACTS, policies):
        group = [r for r in rows if r["contract"] == contract and r["policy"] == policy]
        if group:
            print(contract, policy, sum(r["ok"] for r in group), "/", len(group))


if __name__ == "__main__":
    main()
