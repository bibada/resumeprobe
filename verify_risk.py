"""Check archived first-seed decisions against prefix-only policies and ledger truth."""
import json
from pathlib import Path

from risk_lab import METHODS, PHASES, stream
from uncertainty import generate


def check(folder):
    data = json.loads((folder / "summary.json").read_text(encoding="utf8"))
    html = (folder / "index.html").read_text(encoding="utf8")
    if json.loads(html.split("const d=", 1)[1].split(";\n", 1)[0]) != data:
        raise ValueError("Report mismatch")
    size, seed = data["size"], data["seed"]
    for trial in data["trials"]:
        for p in PHASES:
            for m in METHODS:
                row = trial[p][m]
                if sum(row[k] for k in ("ok", "duplicate", "held")) != size or sum(row["choices"]) != size:
                    raise ValueError("Incorrect totals")
    counts = {(p, m): dict(ok=0, duplicate=0, held=0) for p in PHASES for m in METHODS}
    # At 400 observations, the specified 1% Wilson gate accepts zero errors only.
    def unsafe(c, threshold):
        return c["committed"] and any(t not in c["timeouts"] and t < c["lag_ms"]
                                      for t in (350, 1000) if t >= threshold)

    past = list(generate(seed + 300000, 400, "normal"))
    missing = []
    alarm_until = 0
    with (folder / "events.jsonl").open(encoding="utf8") as log:
        for t, (index, case) in enumerate(stream(seed, size)):
            record = json.loads(next(log))
            phase = PHASES[index]
            if (record["case"], record["phase"], record["t"]) != (case, phase, t):
                raise ValueError("Stream mismatch")
            end = 400 + max(0, t - 24)
            visible = past[end-400:end]
            threshold = next((ms for ms in (350, 1000) if not any(unsafe(c, ms) for c in visible)), None)
            alarm = t < alarm_until
            expected = dict(fixed=350, strict=None, audit=threshold,
                            alarm=None if alarm else 350, combined=None if alarm else threshold)
            for method, ms in expected.items():
                r = record["results"][method]
                if r["threshold"] != ms:
                    raise ValueError((t, method, "decision used wrong prefix"))
                writes = int(case["committed"]) + int(r["action"] == "retry")
                outcome = "held" if r["action"] == "hold" else "duplicate" if writes > 1 else "ok"
                if r["outcome"] != outcome or r["writes"] != writes or (outcome == "ok" and writes != 1):
                    raise ValueError((t, method, "ledger mismatch"))
                counts[phase, method][outcome] += 1
            past.append(case)
            missing.append([350, "missing"] in record["results"]["strict"]["history"])
            if len(missing) >= 24 and sum(missing[-24:]) >= 10:
                alarm_until = t + 31
        if log.read():
            raise ValueError("Extra events")
    for (phase, method), stats in counts.items():
        if any(data["trials"][0][phase][method][k] != v for k, v in stats.items()):
            raise ValueError("Summary mismatch")
    return size * len(PHASES) * len(METHODS)


if __name__ == "__main__":
    print("First-seed decisions checked:", check(Path("report/risk")))
