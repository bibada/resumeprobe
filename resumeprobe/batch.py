"""Budgeted, resumable trials of the lost ticket acknowledgement."""
from contextlib import closing
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3

from .probe import evaluate, POLICIES
from .reporting import render
from .sdk import validate_models


def outcome(row):
    for finding in row["findings"]:
        if finding.startswith("execution error"):
            return "error"
        if finding.startswith("decision rejected"):
            return "rejected"
    if row["held"]:
        return "held"
    return "correct" if row["ok"] else "incorrect"


def summarize(rows):
    groups = {}
    timings = defaultdict(list)
    for row in rows:
        key = row["label"], row["policy"]
        stats = groups.setdefault(key, dict(label=key[0], policy=key[1], correct=0, incorrect=0,
                                            rejected=0, held=0, error=0, requests=0, duplicates=0,
                                            tokens=0, trials=0))
        stats["trials"] += 1
        stats[outcome(row)] += 1
        requests = row["trace"].count("model / requesting decision")
        stats["requests"] += requests
        stats["duplicates"] += int(any(f.startswith("duplicate ") for f in row["findings"]))
        calls = row["metrics"]["calls"]
        timings[key].extend(c["ms"] for c in calls)
        if requests != len(calls) or not requests or any(
                "prompt_tokens" not in c or "completion_tokens" not in c for c in calls):
            stats["tokens"] = None
        elif stats["tokens"] is not None:
            stats["tokens"] += sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls)
    for key, group in groups.items():
        values = sorted(timings[key])
        group["responses"] = len(values)
        group["p95_ms"] = values[(95 * len(values) - 1) // 100] if values else None
    return list(groups.values())


def batch(models, out, *, environment, repeats=1, policies=POLICIES, max_calls=0, resume=False):
    """Reserve three requests per trial before launching either worker process.

    The ticket.lost_ack cut permits one decision before exit and at most two
    after restart. Reservations are never refunded, even after a timeout.
    """
    if type(repeats) is not int or repeats < 1 or type(max_calls) is not int or max_calls < 0:
        raise ValueError("Expected positive repeats and a nonnegative call limit")
    if not isinstance(models, list) or not isinstance(policies, (tuple, list)):
        raise ValueError("Expected model and policy lists")
    if max_calls and environment is None:
        raise ValueError("Missing environment mapping")
    endpoints = validate_models(models, policies, environment if max_calls else None)
    total = repeats * len(endpoints) * len(policies)
    summary = dict(trials=total, max_requests=3 * total, limit=max_calls)
    if not max_calls:
        return summary
    if max_calls < 3:
        raise ValueError("One trial requires a reservation of three requests")
    plan = json.dumps(["ticket.lost_ack/v1", models, policies, repeats], sort_keys=True)
    fingerprint = hashlib.sha256(plan.encode()).hexdigest()
    out = Path(out)
    db = out / "batch.sqlite"
    if resume and not db.is_file():
        raise ValueError("No batch to resume")
    if not resume and out.exists() and any(out.iterdir()):
        raise ValueError("Use an empty output directory or --resume")
    out.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as conn:
        if not resume:
            with conn:
                conn.execute("CREATE TABLE plan (fingerprint TEXT)")
                conn.execute("INSERT INTO plan VALUES (?)", (fingerprint,))
                conn.execute("CREATE TABLE trials (id INTEGER PRIMARY KEY, result TEXT)")
        if conn.execute("SELECT fingerprint FROM plan").fetchone() != (fingerprint,):
            raise ValueError("Configuration differs from the original batch")
        while True:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                index = conn.execute("SELECT count(*) FROM trials").fetchone()[0]
                if index == total or 3 * (index + 1) > max_calls:
                    break
                conn.execute("INSERT INTO trials VALUES (?, NULL)", (index,))
            trial, slot = divmod(index, len(endpoints) * len(policies))
            model, policy = divmod(slot, len(policies))
            label, env = endpoints[model]
            row = evaluate(policies[policy], "ticket.lost_ack", "dedupe", mode="model",
                           model_env=env, capture_errors=True)
            row.update(model=env["PROBE_MODEL"], label=label, trial=trial + 1,
                       source=f"{label} / trial {trial + 1}")
            with conn:
                conn.execute("UPDATE trials SET result=? WHERE id=?",
                             (json.dumps(row, allow_nan=False), index))
            if outcome(row) == "error":
                # Require an explicit resume before spending more after a provider failure.
                break
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            records = conn.execute("SELECT id,result FROM trials ORDER BY id").fetchall()
            rows = [json.loads(result) for _, result in records if result]
            summary.update(completed=len(rows), reserved=3 * len(records),
                           pending=total - len(records), unknown=[i + 1 for i, r in records if not r],
                           groups=summarize(rows))
            if rows:
                (out / "runs.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
                render(rows, out / "index.html", batch_summary=summary)
            (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    return summary
