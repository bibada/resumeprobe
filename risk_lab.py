"""Paired, ordered fault streams with delayed, synthetic shadow audits."""
import argparse
import json
from pathlib import Path

from resumeprobe.risk import Controller, WINDOW, DELAY, LIMIT, RECENT, ALARM_COUNT, COOLDOWN
from uncertainty import generate, replay, summarize

PHASES = ("normal", "moderate", "slow", "outage", "recovery")
METHODS = ("fixed", "strict", "audit", "alarm", "combined")


def stream(seed, size):
    for index, phase in enumerate(PHASES):
        source = {"moderate": "slow", "recovery": "normal"}.get(phase, phase)
        # Same V0.5 held-out cases for the original three profiles.
        phase_seed = seed + (100000 if phase == "recovery" else 200000 if phase == "moderate" else 0)
        for case in generate(phase_seed, size, source):
            if phase == "moderate":
                case["lag_ms"] //= 2
            yield index, case


def shadow(case):
    return tuple(replay(case, ms)["outcome"] == "duplicate" for ms in (350, 1000))


def run_stream(seed, size, log=None):
    controllers = {"audit": Controller(use_alarm=False), "alarm": Controller(use_audit=False),
                   "combined": Controller()}
    for case in generate(seed + 300000, WINDOW, "normal"):
        flags = shadow(case)
        for ctrl in controllers.values():
            ctrl.audit(*flags)
    pending = []
    batches = {p: {m: [] for m in METHODS} for p in PHASES}
    for t, (index, case) in enumerate(stream(seed, size)):
        if len(pending) == DELAY:
            ready = pending.pop(0)
            for ctrl in controllers.values():
                ctrl.audit(*ready)
        choices = {"fixed": (350, "fixed", []), "strict": (None, "strict", [])}
        choices.update({k: ctrl.select() for k, ctrl in controllers.items()})
        record = {}
        for method, (ms, reason, bounds) in choices.items():
            result = replay(case, ms)
            if method in controllers:
                controllers[method].observe(result["history"])
            row = dict(result, threshold=ms, reason=reason)
            batches[PHASES[index]][method].append(row)
            record[method] = row
        pending.append(shadow(case))
        if log:
            entry = dict(t=t, phase=PHASES[index], case=case, bounds=choices["combined"][2], results=record)
            print(json.dumps(entry, separators=(",", ":")), file=log)
    return batches


def describe(rows):
    change = next((i for i, r in enumerate(rows) if r["threshold"] != 350), None)
    first_alarm = next((i for i, r in enumerate(rows) if r["reason"] == "alarm"), None)
    return dict(summarize(rows), first_alarm=first_alarm, first_change=change,
                duplicates_before_change=sum(r["outcome"] == "duplicate" for r in rows[:change]),
                choices=[sum(r["threshold"] == ms for r in rows) for ms in (350, 1000, None)])


def run(out, seed=43, size=2000, repeats=5):
    out.mkdir(exist_ok=True, parents=True)
    trials = []
    timeline = []
    with (out / "events.jsonl").open("w", encoding="utf8") as log:
        for i in range(repeats):
            batches = run_stream(seed+i, size, log if i == 0 else None)
            trials.append({p: {m: describe(rows) for m, rows in group.items()} for p, group in batches.items()})
            if i == 0:
                for phase, group in batches.items():
                    for start in range(0, size, 50):
                        timeline.append(dict(phase=phase, start=start,
                            rows={m: describe(rows[start:start+50]) for m, rows in group.items()}))
    report = dict(seed=seed, size=size, repeats=repeats, trials=trials, timeline=timeline,
                  config=dict(window=WINDOW, delay=DELAY, limit=LIMIT, recent=RECENT,
                              alarm=ALARM_COUNT, cooldown=COOLDOWN))
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    template = Path(__file__).with_name("risk.html")
    page = template.read_text(encoding="utf8").replace("__DATA__", json.dumps(report, separators=(",", ":")))
    (out / "index.html").write_text(page, encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--size", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("report/risk"))
    args = parser.parse_args()
    if args.seed < 0 or not 1 <= args.size <= 10000 or not 1 <= args.repeats <= 30:
        parser.error("Use seed >= 0, size 1..10000, repeats 1..30")
    result = run(args.out, args.seed, args.size, args.repeats)
    for phase, methods in result["trials"][0].items():
        print(phase, methods["combined"])
