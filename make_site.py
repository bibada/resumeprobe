"""Build an offline static demo exclusively from verified scripted runs."""
from pathlib import Path
import json

from verify import verify
from verify_delay import audit
from verify_risk import check
from policy_lab import report


def build():
    out = Path("dist/site")
    out.mkdir(parents=True, exist_ok=True)
    cases = Path("report/release")
    policy = Path("report/policy-release")
    verify(cases)
    report(policy)
    audit(Path("report/uncertainty"))
    check(Path("report/risk"))
    for name, folder in (("crash", cases), ("policy", policy), ("delay", Path("report/uncertainty")),
                         ("risk", Path("report/risk"))):
        (out / f"{name}.html").write_bytes((folder / "index.html").read_bytes())
    runs = json.loads((cases / "runs.json").read_text(encoding="utf8"))
    demo = [r for r in runs if r["cut"] == "ticket.lost_ack"]
    if len(demo) != 8 or any(r["mode"] != "scripted" for r in demo):
        raise ValueError("Invalid demo slice")
    template = Path("site.html").read_text(encoding="utf8")
    payload = json.dumps(demo).replace("<", "\\u003c")
    (out / "index.html").write_text(template.replace("__CASES__", payload), encoding="utf8")


if __name__ == "__main__":
    build()
