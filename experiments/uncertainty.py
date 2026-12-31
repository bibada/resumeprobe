"""Paired simulation for a pending, non-idempotent notification."""
import argparse
import json
from pathlib import Path
from random import Random

from resumeprobe.recovery import TIMES, observe, resolve

PROFILES = {
    # commit probability, timeout probability per read, upper bound on lag
    "normal": (0.65, 0.08, 300),
    "slow": (0.65, 0.08, 1800),
    "outage": (0.65, 0.60, 300),
}
LIMIT = 0.01


def generate(seed, size, profile):
    rng = Random(seed)
    commit, timeout, upper = PROFILES[profile]
    for i in range(size):
        yield dict(id=i, committed=rng.random() < commit, lag_ms=int(rng.random() ** 2 * upper),
                   proof=rng.random() < 0.5, timeouts=[ms for ms in TIMES if rng.random() < timeout])


def replay(case, threshold):
    truth = {"status": "committed", "ref": 2} if case["committed"] else {"status": "absent"}
    action, _, history = resolve(lambda ms: observe(truth, case, ms), threshold)
    writes = int(case["committed"]) + int(action == "retry")
    outcome = "held" if action == "hold" else "duplicate" if writes > 1 else "ok"
    return dict(action=action, history=history, writes=writes, outcome=outcome)


def summarize(results):
    n = len(results)
    counts = {k: sum(r["outcome"] == k for r in results) for k in ("ok", "duplicate", "held")}
    if sum(counts.values()) != n:
        raise ValueError("Invalid outcome")
    wait = sum(r["history"][-1][0] for r in results) / n
    queries = sum(len(r["history"]) for r in results) / n
    utility = (counts["ok"] - 4 * counts["duplicate"]) / n - 0.0001 * wait - 0.01 * queries
    return dict(counts, n=n, mean_ms=wait, mean_reads=queries, utility=utility)


def train(cases):
    candidates = []
    for threshold in (*TIMES, None):
        row = summarize([replay(c, threshold) for c in cases])
        candidates.append(dict(row, threshold=threshold))
    eligible = [r for r in candidates if r["duplicate"] / r["n"] <= LIMIT]
    return max(eligible, key=lambda r: r["utility"])["threshold"], candidates


def run(seed, size, out):
    out.mkdir(parents=True, exist_ok=True)
    selected, candidates = train(list(generate(seed, size, "normal")))
    policies = {"immediate": 0, "fixed": 100, "fitted": selected, "strict": None}
    report = dict(seed=seed, size=size, limit=LIMIT, selected=selected, training=candidates,
                  profiles=PROFILES, times=TIMES, scenarios={})
    with (out / "cases.jsonl").open("w", encoding="utf8") as file:
        for name in PROFILES:
            results = {k: [] for k in policies}
            examples = {}
            for case in generate(seed + 1, size, name):
                outcomes = {k: replay(case, threshold) for k, threshold in policies.items()}
                for k, result in outcomes.items():
                    results[k].append(result)
                record = dict(profile=name, case=case, results=outcomes)
                print(json.dumps(record, separators=(",", ":")), file=file)
                key = outcomes["fitted"]["outcome"]
                if key not in examples or (key == "ok" and outcomes["immediate"]["outcome"] == "duplicate"
                                           and examples[key]["results"]["immediate"]["outcome"] != "duplicate"):
                    examples[key] = record
            summary = {k: summarize(v) for k, v in results.items()}
            report["scenarios"][name] = dict(summary=summary, examples=examples)
    data = json.dumps(report, indent=2, allow_nan=False)
    (out / "summary.json").write_text(data, encoding="utf8")
    template = Path(__file__).with_name("uncertainty.html").read_text(encoding="utf8")
    (out / "index.html").write_text(template.replace("__DATA__", data), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--size", type=int, default=2000)
    parser.add_argument("--out", type=Path, default=Path("report/uncertainty"))
    args = parser.parse_args()
    if not 1 <= args.size <= 100000 or args.seed < 0:
        parser.error("Expected size 1..100000 and a non-negative seed")
    result = run(args.seed, args.size, args.out)
    print("Selected retry threshold (ms, None = require proof):", result["selected"])
    for name, batch in result["scenarios"].items():
        print(name, batch["summary"]["fitted"])
