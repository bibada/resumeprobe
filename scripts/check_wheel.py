"""Exercise the installed distribution outside the source checkout."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from resumeprobe import __version__


def main():
    root = Path(__file__).resolve().parents[1]
    wheel = root / f"dist/resumeprobe-{__version__}-py3-none-any.whl"
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PROBE_"))}

        def run(*args):
            subprocess.run(args, cwd=cwd, env=env, check=True, timeout=150)

        run(sys.executable, "-m", "venv", "--without-pip", "venv")
        windows = os.name == "nt"
        bin_dir = cwd / "venv" / ("Scripts" if windows else "bin")
        python = bin_dir / ("python.exe" if windows else "python")
        run(sys.executable, "-m", "pip", "--python", python, "install", "--no-index", "--no-deps", wheel)
        cli = bin_dir / ("resumeprobe.exe" if windows else "resumeprobe")
        version = subprocess.check_output([cli, "--version"], cwd=cwd, env=env, text=True).strip()
        if version != __version__:
            raise ValueError("Unexpected installed version")
        run(cli, "batch", root / "examples/deepseek.json", "--repeats", "3")
        run(cli, "retention", "--help")
        if (cwd / "report-model").exists():
            raise ValueError("Preview created model output")
        run(python, "-m", "resumeprobe", "--compare", "--adaptive")
        run(python, root / "examples/adapter.py")
        for folder in ("compare", "adapter"):
            path = cwd / "report" / folder
            rows = json.loads((path / "runs.json").read_text(encoding="utf8"))
            if [r["ok"] for r in rows] != [False, False, True, True] or not (path / "index.html").is_file():
                raise ValueError(folder)
        print("Wheel, console entry point, CLI and invoke example passed")


if __name__ == "__main__":
    main()
