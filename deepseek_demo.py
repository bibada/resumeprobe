"""Run a single DeepSeek recovery case without storing credentials on disk."""
from getpass import getpass
import os
from pathlib import Path
import subprocess
import sys
import webbrowser


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Run from an interactive terminal.")
    compare = sys.argv[1:] == ["--compare"]
    output = "report-model/deepseek-compare" if compare else "report-model/deepseek"
    key = getpass(f"DeepSeek API key (hidden, up to {9 if compare else 3} paid calls): ").strip()
    if not key:
        sys.exit("Cancelled.")
    root = Path(__file__).resolve().parent
    env = dict(os.environ, PROBE_MODEL="deepseek-flash", PROBE_API_KEY=key,
               PROBE_ENDPOINT="https://api.deepseek.com/chat/completions")
    cmd = [sys.executable, "probe.py", "--model", "--out", output]
    if compare:
        cmd.append("--compare")
    status = subprocess.call(cmd, cwd=root, env=env)
    if status:
        sys.exit(status)
    webbrowser.open((root / output / "index.html").as_uri())
