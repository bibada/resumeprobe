"""Check every fixture outcome independently of the runner's verdict."""
import itertools
import json
from pathlib import Path


def verify(folder):
    rows = json.loads((folder / "runs.json").read_text(encoding="utf8"))
    page = (folder / "index.html").read_text(encoding="utf8")
    embedded = page.split("const runs=", 1)[1].split(";\n", 1)[0]
    if json.loads(embedded) != rows:
        raise ValueError("HTML and JSON disagree")
    expected = set(itertools.product(
        ("dedupe", "ignore"), ("checkpoint", "new_key", "stable_key", "adaptive"),
        ("ticket", "notify"), ("before_commit", "lost_ack", "before_checkpoint", "after_checkpoint")
    ))
    for row in rows:
        op, cut = row["cut"].split(".")
        case = row["contract"], row["policy"], op, cut
        expected.remove(case)
        duplicate = row["policy"] != "adaptive" and cut in ("lost_ack", "before_checkpoint") and case[:2] != ("dedupe", "stable_key")
        ledger = [[1, "ticket", None], [2, "notify", 1]]
        if duplicate and op == "ticket":
            ledger = [[1, "ticket", None], [2, "ticket", None], [3, "notify", 2]]
        elif duplicate:
            ledger.append([3, "notify", 1])
        if row["effects"] != ledger or row["ok"] != (not duplicate):
            raise ValueError(case)
        if row["trace"].count("EXIT 73 / restart") != 1 or row["mode"] != "scripted":
            raise ValueError(case)
    if expected:
        raise ValueError(expected)
    print("Verified 64 crash cases, exact ledgers and embedded report")


if __name__ == "__main__":
    verify(Path("report"))
