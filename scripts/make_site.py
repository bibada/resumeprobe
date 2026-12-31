"""Build an offline static demo using verified local experiments."""
import argparse
from pathlib import Path
import json

from scripts.verify import verify
from scripts.verify_delay import audit
from scripts.verify_risk import check
from experiments.policy_lab import report
from scripts.demo_batch import build_batch
from scripts.verify_native import compare
from resumeprobe.reporting import render
from resumeprobe.retention import verify_matrix
from experiments.sequence import verify as verify_sequence, BOUNDARIES, POLICIES, CONTRACTS
from itertools import product


def extended_reports(out):
    """Check both downloaded matrices and render locally from verified JSON."""
    timed = json.loads(Path("report/retention/runs.json").read_text(encoding="utf8"))
    verify_matrix(timed, 1000, ("scripted", "native"))
    sequence = json.loads(Path("report/sequence/matrix/runs.json").read_text(encoding="utf8"))
    expected = set()
    for mode in ("scripted", "native"):
        cuts = BOUNDARIES if mode == "scripted" else ("lost_ack",)
        for policy, contract, first, second in product(POLICIES, CONTRACTS, cuts, cuts):
            expected.add((mode, policy, contract, f"ticket.{first}+notify.{second}"))
    for row in sequence:
        expected.remove((row["mode"], row["policy"], row["contract"], row["cut"]))
        first, second = row["cut"].split("+")
        verify_sequence(row, first.split(".")[1], second.split(".")[1])
    if expected:
        raise ValueError("Incomplete double-crash matrix")
    render(timed, out / "retention.html")
    render(sequence, out / "sequence.html")


def build(native=False):
    out = Path("dist/site-full" if native else "dist/site")
    out.mkdir(parents=True, exist_ok=True)
    cases = Path("report" if native else "report/release")
    policy = Path("report/policy" if native else "report/policy-release")
    runs = verify(cases)
    report(policy)
    audit(Path("report/uncertainty"))
    check(Path("report/risk"))
    for name, folder in (("crash", cases), ("policy", policy), ("delay", Path("report/uncertainty")),
                         ("risk", Path("report/risk"))):
        (out / f"{name}.html").write_bytes((folder / "index.html").read_bytes())
    build_batch(out / "batch.html")
    if native:
        extended_reports(out)
        rows = verify(Path("report/native"), "native")
        print(compare(runs, rows))
        render(rows + runs, out / "native.html")
    demo = [r for r in runs if r["cut"] == "ticket.lost_ack"]
    if len(demo) != 8 or any(r["mode"] != "scripted" for r in demo):
        raise ValueError("Invalid demo slice")
    template = Path(__file__).with_name("site.html").read_text(encoding="utf8")
    payload = json.dumps(demo).replace("<", "\\u003c")
    template = template.replace("__NATIVE__", json.dumps(native))
    (out / "index.html").write_text(template.replace("__CASES__", payload), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true", help="Include all 64 LangGraph pairs")
    build(parser.parse_args().native)
