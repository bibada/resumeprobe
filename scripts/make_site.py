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
