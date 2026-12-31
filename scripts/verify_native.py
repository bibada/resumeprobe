"""Compare exact external effects across two independently executed matrices."""
import os
from pathlib import Path

from scripts.verify import verify
from resumeprobe.reporting import render


def key(row):
    return row["contract"], row["policy"], row["cut"]


def compare(baseline, native):
    reference = {key(row): row["effects"] for row in baseline}
    for row in native:
        step, cut = row["cut"].split(".")
        resume = step
        if cut == "after_checkpoint":
            resume = "notify" if step == "ticket" else "finish"
        trace = row["trace"]
        restart = trace.index("EXIT 73 / restart")
        if trace[restart + 1:restart + 3] != ["native / start attempt 1", "native / resume " + resume]:
            raise ValueError(f"Incorrect resume point: {key(row)}")
        if reference.pop(key(row)) != row["effects"]:
            raise ValueError(f"Ledger mismatch: {key(row)}")
    if reference:
        raise ValueError("Unpaired scripted cases")
    lines = ["## Native SQLite recovery", "",
             f"All {len(native)} ledgers match the scripted baseline. Counts show correct final ledgers.",
             "", "| Policy | Deduplicates | Ignores keys |", "|---|---:|---:|"]
    for policy in ("checkpoint", "new_key", "stable_key", "adaptive"):
        counts = []
        for contract in ("dedupe", "ignore"):
            rows = [r for r in native if r["contract"] == contract and r["policy"] == policy]
            counts.append(f"{sum(r['ok'] for r in rows)}/{len(rows)}")
        lines.append(f"| {policy} | {counts[0]} | {counts[1]} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    folder = Path("report/native")
    baseline = verify(Path("report"))
    native = verify(folder, "native")
    summary = compare(baseline, native)
    render(native + baseline, folder / "paired.html")
    print(summary)
    (folder / "summary.md").write_text(summary, encoding="utf8")
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as target:
            target.write(summary)
