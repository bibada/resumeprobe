"""Offline policy selection on ticket failures, paired validation on notification failures."""
import argparse
import itertools
import json
from pathlib import Path

from resumeprobe.probe import CONTRACTS, evaluate

ACTIONS = ("stable_key", "adaptive")
PENDING = ("before_commit", "lost_ack", "before_checkpoint")


def scenarios(step):
    for contract, lookup, cut in itertools.product(CONTRACTS, (True, False), PENDING):
        yield contract, lookup, f"{step}.{cut}"


def collect(step, destination):
    rows = []
    for contract, lookup, cut in scenarios(step):
        for action in ACTIONS:
            row = evaluate(action, cut, contract, lookup_enabled=lookup)
            rows.append(dict(row, lookup=lookup))
        print(step, contract, lookup, cut, flush=True)
    destination.write_text(json.dumps(rows, indent=2), encoding="utf8")
    return rows



def profile(contract, lookup):
    return contract + ("+lookup" if lookup else "+offline")


def metrics(rows):
    return {
        "cases": len(rows),
        "completed": sum(r["ok"] for r in rows),
        "duplicates": sum(len({e[1] for e in r["effects"]}) < len(r["effects"]) for r in rows),
        "held": sum(r["held"] for r in rows),
        "queries": sum(r["policy"] == "adaptive" or r.get("action") == "adaptive" for r in rows),
    }


def score(values):
    return (values["completed"] - 4 * values["duplicates"] - 0.05 * values["queries"]) / values["cases"]


def check_split(rows, step):
    expected = {(c, q, cut, a) for c, q, cut in scenarios(step) for a in ACTIONS}
    for row in rows:
        key = (row["contract"], row["lookup"], row["cut"], row["policy"])
        if key not in expected or row["mode"] != "scripted" or not row["restarted"]:
            raise ValueError(f"Unexpected or duplicate {step} case: {key}")
        expected.remove(key)
    if expected:
        raise ValueError(f"Missing {step} cases: {len(expected)}")


def fit(train):
    check_split(train, "ticket")
    table = {}
    for contract, lookup in itertools.product(CONTRACTS, (True, False)):
        group = [r for r in train if r["contract"] == contract and r["lookup"] == lookup]
        scores = {"hold": 0.0}
        for action in ACTIONS:
            scores[action] = score(metrics([r for r in group if r["policy"] == action]))
        table[profile(contract, lookup)] = {"action": max(scores, key=scores.get), "scores": scores}
    return table


def decide(table, contract, lookup):
    if contract not in CONTRACTS or type(lookup) is not bool:
        return "hold"
    return table.get(profile(contract, lookup), {}).get("action", "hold")


def rule(contract, lookup):
    if contract == "dedupe":
        return "stable_key"
    return "adaptive" if lookup else "hold"


def validate(table):
    rows = []
    for contract, lookup, cut in scenarios("notify"):
        action = decide(table, contract, lookup)
        row = evaluate("learned", cut, contract, lookup_enabled=lookup, action=action)
        if f"policy / {action}" not in row["trace"]:
            raise RuntimeError("Recovery branch was not executed")
        rows.append(dict(row, lookup=lookup, action=action))
    return rows


def experiment(out, cached_train=False):
    out.mkdir(parents=True, exist_ok=True)
    path = out / "train.json"
    train = json.loads(path.read_text(encoding="utf8")) if cached_train else collect("ticket", path)
    table = fit(train)
    (out / "policy.json").write_text(json.dumps(table, indent=2), encoding="utf8")
    baseline = collect("notify", out / "baseline.json")
    check_split(baseline, "notify")
    learned = validate(table)
    (out / "learned.json").write_text(json.dumps(learned, indent=2), encoding="utf8")
    return table, baseline, learned


def report(out):
    def read(name):
        return json.loads((out / f"{name}.json").read_text(encoding="utf8"))

    table, baseline, learned = read("policy"), read("baseline"), read("learned")
    check_split(baseline, "notify")
    if table != fit(read("train")):
        raise ValueError("Policy does not match training evidence")
    expected = set(scenarios("notify"))
    matches = 0
    for row in learned:
        c, q, cut = row["contract"], row["lookup"], row["cut"]
        expected.remove((c, q, cut))
        action = decide(table, c, q)
        matches += action == rule(c, q)
        if row["action"] != action or row["policy"] != "learned" or not row["restarted"]:
            raise ValueError("Invalid recovery trace")
        if action == "hold":
            ledger = [[1, "ticket", None]]
            if cut != "notify.before_commit":
                ledger.append([2, "notify", 1])
            if not row["held"] or row["ok"] or row["effects"] != ledger:
                raise ValueError("Unexpected write after hold")
        else:
            peer = next(r for r in baseline if (r["contract"], r["lookup"], r["cut"], r["policy"]) ==
                        (c, q, cut, action))
            if any(row[k] != peer[k] for k in ("effects", "ok", "held")):
                raise ValueError("Recovery differs from paired baseline")
    if expected:
        raise ValueError("Incomplete test coverage")
    groups = {a: [r for r in baseline if r["policy"] == a] for a in ACTIONS}
    groups["learned"] = learned
    summary = {k: metrics(v) for k, v in groups.items()}
    for row in baseline + learned:
        op = row.get("action", row["policy"])
        queried = any(t.startswith("recovery /") for t in row["trace"]) and op != "hold"
        if queried != (op == "adaptive"):
            raise ValueError("Unexpected query trace")
        # Reconstruct the service ledger from the fault and declared capabilities.
        committed = row["cut"] != "notify.before_commit"
        paused = op == "hold" or (op == "adaptive" and not row["lookup"])
        duplicate = committed and op == "stable_key" and row["contract"] == "ignore"
        count = int(committed) if paused else 1 + int(duplicate)
        ledger = [[1, "ticket", None]] + [[2 + i, "notify", 1] for i in range(count)]
        if row["effects"] != ledger or row["held"] != paused or row["ok"] != (not paused and not duplicate):
            raise ValueError("Ledger or verdict mismatch")
    results = {"summary": summary, "policy": table, "groups": groups, "rule_matches": matches}
    data = json.dumps(results).replace("<", "\\u003c")
    template = Path(__file__).with_name("policy.html").read_text(encoding="utf8")
    (out / "index.html").write_text(template.replace("__DATA__", data), encoding="utf8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("report/policy"))
    parser.add_argument("--report-only", action="store_true", help="Validate archived results without rerunning workers")
    args = parser.parse_args()
    if not args.report_only:
        experiment(args.out)
    report(args.out)

