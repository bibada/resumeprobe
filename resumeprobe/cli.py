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
    elif sys.argv[1:2] == ["report"]:
        sys.argv.pop(1)
        report()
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
