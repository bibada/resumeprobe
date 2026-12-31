import argparse
import json
import os
from pathlib import Path
import sys

from . import __version__, benchmark
from .probe import main as probe
from .reporting import main as report


def main():
    if sys.argv[1:2] == ["--version"]:
        print(__version__)
    elif sys.argv[1:2] == ["retention"]:
        from .retention import main as retention
        retention(sys.argv[2:])
    elif sys.argv[1:2] == ["report"]:
        sys.argv.pop(1)
        report()
    elif sys.argv[1:2] == ["batch"]:
        from .batch import batch
        from .probe import POLICIES
        parser = argparse.ArgumentParser(prog="resumeprobe batch", description="Preview by default. Each trial reserves three requests.")
        parser.add_argument("config", type=Path)
        parser.add_argument("--out", type=Path, default=Path("report-model/batch"))
        parser.add_argument("--repeats", type=int, default=1)
        parser.add_argument("--policies", nargs="+", choices=(*POLICIES, "adaptive"), default=POLICIES)
        parser.add_argument("--max-calls", type=int, default=0, help="Cumulative request limit, zero previews the plan")
        parser.add_argument("--resume", action="store_true")
        args = parser.parse_args(sys.argv[2:])
        try:
            configs = json.loads(args.config.read_text(encoding="utf8"))
            result = batch(configs, args.out, environment=os.environ, repeats=args.repeats,
                           policies=args.policies, max_calls=args.max_calls, resume=args.resume)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        if result.get("unknown") or any(g["error"] for g in result.get("groups", [])):
            raise SystemExit(1)
    elif sys.argv[1:2] == ["benchmark"]:
        parser = argparse.ArgumentParser(prog="resumeprobe benchmark")
        parser.add_argument("config", type=Path)
        parser.add_argument("--out", type=Path, default=Path("report-model/benchmark"))
        args = parser.parse_args(sys.argv[2:])
        configs = json.loads(args.config.read_text(encoding="utf8"))
        rows = benchmark(configs, args.out, environment=os.environ)
        print(f"{len(rows)} cases saved to {args.out}")
    else:
        probe()
