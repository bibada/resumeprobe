"""Audit saved observations, decisions and aggregate counts without running a worker."""
import json
from pathlib import Path


def audit(folder):
    data = json.loads((folder / "summary.json").read_text(encoding="utf8"))
    page = (folder / "index.html").read_text(encoding="utf8")
    if json.loads(page.split("const data=", 1)[1].split(";\n", 1)[0]) != data:
        raise ValueError("Report data mismatch")
    best = max((r for r in data["training"] if r["duplicate"] <= data["limit"] * r["n"]),
               key=lambda r: r["utility"])
    if best["threshold"] != data["selected"]:
        raise ValueError("Threshold selection mismatch")
    limits = {"immediate": 0, "fixed": 100, "fitted": data["selected"], "strict": None}
    batches = data["scenarios"]
    counts = {(p, k): dict(ok=0, held=0, duplicate=0, reads=0, wait=0) for p in batches for k in limits}
    seen = set()
    with (folder / "cases.jsonl").open(encoding="utf8") as file:
        for line in file:
            record = json.loads(line)
            c, profile = record["case"], record["profile"]
            key = profile, c["id"]
            if key in seen or not 0 <= c["id"] < data["size"] or record["results"].keys() != limits.keys():
                raise ValueError(key)
            seen.add(key)
            for policy, result in record["results"].items():
                history = result["history"]
                if not history or [t for t, _ in history] != data["times"][:len(history)]:
                    raise ValueError(key)
                decision = "hold"
                for i, (t, status) in enumerate(history):
                    if decision != "hold":
                        raise ValueError("Query after decision")
                    synced = t >= c["lag_ms"]
                    expected = "missing"
                    if t in c["timeouts"]:
                        expected = "timeout"
                    elif synced and c["committed"]:
                        expected = "committed"
                    elif synced and c["proof"]:
                        expected = "absent"
                    if status != expected:
                        raise ValueError((key, policy, i))
                    if status == "committed":
                        decision = "restore"
                    elif status == "absent" or (status == "missing" and limits[policy] is not None
                                                and t >= limits[policy]):
                        decision = "retry"
                if decision == "hold" and len(history) != len(data["times"]):
                    raise ValueError("Early hold")
                writes = int(c["committed"]) + int(decision == "retry")
                outcome = "duplicate" if writes == 2 else "held" if decision == "hold" else "ok"
                if (decision, writes, outcome) != (result["action"], result["writes"], result["outcome"]):
                    raise ValueError((key, policy))
                total = counts[profile, policy]
                total[outcome] += 1
                total["reads"] += len(history)
                total["wait"] += history[-1][0]
    if len(seen) != len(batches) * data["size"]:
        raise ValueError("Incomplete scenarios")
    for (profile, policy), total in counts.items():
        row = batches[profile]["summary"][policy]
        if row["n"] != data["size"] or any(row[k] != total[k] for k in ("ok", "duplicate", "held")):
            raise ValueError("Incorrect outcome counts")
        if row["mean_reads"] != total["reads"] / row["n"] or row["mean_ms"] != total["wait"] / row["n"]:
            raise ValueError("Incorrect recovery budget")
    return len(seen) * len(limits)


if __name__ == "__main__":
    print("Verified paired decisions:", audit(Path("report/uncertainty")))
