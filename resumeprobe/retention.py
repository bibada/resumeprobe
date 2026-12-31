"""Run and independently verify a deduplication expiry boundary sweep."""
import argparse
import itertools
import json
from pathlib import Path

from .probe import evaluate
from .sdk import write_report


CUTS = ("ticket.lost_ack", "notify.lost_ack")
STRATEGIES = ("stable_key", "adaptive", "checkpoint", "new_key")


def verify_case(row):
    """Reconstruct all three ledgers from the contract without reading the trace verdict."""
    first, second = row["restart_ms"]
    policy = row["policy"]
    ttl = row["ttl_ms"]

    def duplicate(wait):
        return policy in ("checkpoint", "new_key") or (policy == "stable_key" and wait >= ttl)

    tickets = [[1, "ticket", None]]
    if duplicate(first):
        tickets.append([2, "ticket", None])
    target = len(tickets)
    sent = tickets + [[target + 1, "notify", target]]
    final = sent + ([[target + 2, "notify", target]] if duplicate(second) else [])
    attempts = row["attempts"]
    observed = [[list(effect) for effect in a["effects"]] for a in attempts]
    if not (
        row["contract"] == "dedupe" and row["cut"] == "+".join(CUTS)
        and [a["exit_code"] for a in attempts] == [73, 73, 0]
        and [a["service_ms"] for a in attempts] == [0, first, first + second]
        and observed == [tickets[:1], sent, final]
        and row["effects"] == attempts[-1]["effects"]
        and row["ok"] == (len(final) == 2)
    ):
        raise ValueError(f"Unexpected retention result for {policy} at {first}/{second} ms")


def verify_matrix(rows, ttl, modes):
    delays = (ttl - 1, ttl, ttl + 1)
    remaining = set(itertools.product(modes, STRATEGIES, delays, delays))
    for row in rows:
        case = (row["mode"], row["policy"], *row["restart_ms"])
        if row["ttl_ms"] != ttl or case not in remaining:
            raise ValueError(f"Unexpected or repeated case {case}")
        remaining.remove(case)
        verify_case(row)
    if remaining:
        raise ValueError(f"Missing {len(remaining)} retention cases")


def main(argv):
    parser = argparse.ArgumentParser(prog="resumeprobe retention", description=__doc__)
    parser.add_argument("--ttl-ms", type=int, default=1000, help="Virtual key lifetime in milliseconds")
    parser.add_argument("--out", type=Path, default=Path("report/retention"))
    parser.add_argument("--native", action="store_true", help="Also repeat all 36 cases with LangGraph SQLite")
    args = parser.parse_args(argv)
    ttl = args.ttl_ms
    if not 1 <= ttl <= 2**31 - 1:
        parser.error("Expected a positive 32-bit TTL")
    if args.native:
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: F401
        except ImportError:
            parser.error('Install the optional runtime with python -m pip install ".[langgraph]"')
    modes = ("scripted", "native") if args.native else ("scripted",)
    delays = (ttl - 1, ttl, ttl + 1)
    rows = []
    for mode, policy in itertools.product(modes, STRATEGIES):
        group = []
        for gaps in itertools.product(delays, repeat=2):
            row = evaluate(policy, CUTS, mode=mode, ttl_ms=ttl, restart_ms=gaps)
            verify_case(row)
            group.append(row)
        print(mode, policy, sum(r["ok"] for r in group), "/", len(group), flush=True)
        rows.extend(group)
    verify_matrix(rows, ttl, modes)
    page = write_report(rows, args.out)
    stored = json.loads((args.out / "runs.json").read_text(encoding="utf8"))
    embedded = page.read_text(encoding="utf8").split("const runs=", 1)[1].split(";\n", 1)[0]
    if json.loads(embedded) != stored:
        raise ValueError("HTML and JSON retention reports disagree")
    verify_matrix(stored, ttl, modes)
    print(f"Verified {len(rows)} cases and {len(rows) * 3} ledger snapshots in {page}")
