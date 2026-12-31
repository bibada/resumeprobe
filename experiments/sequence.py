"""Check both crash snapshots and the final ledger against the write contract."""
import argparse
import itertools
import json
from pathlib import Path

from resumeprobe import write_report
from resumeprobe.probe import evaluate


BOUNDARIES = ("lost_ack", "before_commit", "before_checkpoint", "after_checkpoint")
CONTRACTS = ("dedupe", "ignore")
POLICIES = ("checkpoint", "new_key", "stable_key", "adaptive")


def expected(contract, policy, ticket, notify):
    protected = policy == "adaptive" or (policy == "stable_key" and contract == "dedupe")

    def copies(boundary):
        return 2 if not protected and boundary in ("lost_ack", "before_checkpoint") else 1

    tickets = [[i + 1, "ticket", None] for i in range(copies(ticket))]
    target = len(tickets)
    notices = [[target + i + 1, "notify", target] for i in range(copies(notify))]
    first = [] if ticket == "before_commit" else tickets[:1]
    second = tickets if notify == "before_commit" else tickets + notices[:1]
    return first, second, tickets + notices


def verify(row, ticket, notify):
    steps = ["ticket." + ticket, "notify." + notify]
    stages = row["attempts"]
    ledgers = expected(row["contract"], row["policy"], ticket, notify)
    valid = (
        row["cut"] == "+".join(steps)
        and [a["planned_cut"] for a in stages] == steps + ["none"]
        and [a["exit_code"] for a in stages] == [73, 73, 0]
        and row["trace"].count("EXIT 73 / restart") == 2
        and all([list(effect) for effect in a["effects"]] == ledger
                for a, ledger in zip(stages, ledgers))
        and row["effects"] == stages[-1]["effects"]
        and row["ok"] == (len(ledgers[-1]) == 2)
    )
    if not valid:
        raise ValueError((row["mode"], row["contract"], row["policy"], row["cut"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="Also check eight native double lost responses")
    parser.add_argument("--out", type=Path, default=Path("report/sequence/matrix"))
    args = parser.parse_args()
    rows = []
    for mode in (("scripted", "native") if args.native else ("scripted",)):
        boundaries = BOUNDARIES if mode == "scripted" else ("lost_ack",)
        for contract, policy in itertools.product(CONTRACTS, POLICIES):
            group = []
            for ticket, notify in itertools.product(boundaries, repeat=2):
                row = evaluate(policy, ("ticket." + ticket, "notify." + notify), contract, mode)
                verify(row, ticket, notify)
                group.append(row)
            rows.extend(group)
            print(mode, contract, policy, sum(r["ok"] for r in group), "/", len(group), flush=True)
    page = write_report(rows, args.out)
    stored = json.loads((args.out / "runs.json").read_text(encoding="utf8"))
    embedded = page.read_text(encoding="utf8").split("const runs=", 1)[1].split(";\n", 1)[0]
    if json.loads(embedded) != stored or len(stored) != len(rows):
        raise ValueError("Sequence report differs from stored results")
    print(f"Verified {len(rows)} sequences and {3 * len(rows)} process snapshots")


if __name__ == "__main__":
    main()
