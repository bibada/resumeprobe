"""Render stored runs without contacting a model or changing the source data."""
import argparse
import json
import math
import os
from pathlib import Path


def summarize(calls, elapsed_ms):
    metrics = dict(calls=calls, elapsed_ms=elapsed_ms)
    if not calls:
        return metrics
    for field in ("prompt_tokens", "completion_tokens"):
        if all(field in c for c in calls):
            metrics[field] = sum(c[field] for c in calls)
    rates = [os.getenv("PROBE_" + kind + "_USD_PER_M") for kind in ("INPUT", "OUTPUT")]
    if all(rates) and "prompt_tokens" in metrics and "completion_tokens" in metrics:
        price_in, price_out = map(float, rates)
        if not all(math.isfinite(x) and x >= 0 for x in (price_in, price_out)):
            raise ValueError("Expected non-negative finite USD rates per million tokens")
        metrics["rates"] = [price_in, price_out]
        metrics["estimated_usd"] = (metrics["prompt_tokens"] * price_in +
                                    metrics["completion_tokens"] * price_out) / 1_000_000
    return metrics


def render(rows, destination, *, batch_summary=None):
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
    data = json.dumps(rows, allow_nan=False).replace("<", "\\u003c")
    payload = json.dumps(batch_summary, allow_nan=False).replace("<", "\\u003c")
    destination.write_text(template.replace("const runs=__DATA__;", "const runs=" + data +
                                            ";\nconst batchSummary=" + payload + ";"), encoding="utf8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sources", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.suffix.lower() != ".html":
        parser.error("Use an HTML output file")
    rows = []
    for index, path in enumerate(args.sources, 1):
        batch = json.loads(path.read_text(encoding="utf8"))
        if not batch:
            parser.error(f"Empty run: {path}")
        for row in batch:
            rows.append(dict(row, source=f"{index} · {path.parent.name}"))
    render(rows, args.out)
