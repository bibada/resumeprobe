# ResumeProbe 1.2.0

This release includes a Python SDK and CLI, local HTTP services, eight detailed reports and a bilingual replay. The core wheel has no runtime dependencies. Install the LangGraph extra for native SQLite experiments.

## Rebuild from a clean checkout

Use Python 3.10+ with pip, setuptools 77+ and Node 20+ for the optional static logic check. Run from the checkout root.

```console
python -m pip install ".[langgraph]"
python -m unittest -v
python -m resumeprobe
python -m resumeprobe --native
python -m scripts.verify_native
python -m experiments.sequence --native
python -m resumeprobe retention --native
python -m experiments.policy_lab
python -m experiments.uncertainty
python -m experiments.risk_lab
python -m scripts.make_site --native
node scripts/check_site.cjs --native
python -m pip wheel . --no-deps --wheel-dir dist
python -m scripts.check_wheel
python -m scripts.bundle
```

The site builder verifies the scripted and native experiments and generates a new batch with a loopback fixture. It writes nine pages to dist/site-full. The wheel check installs into a temporary environment and exercises the CLI, a zero-call batch preview and the SDK adapter outside the source checkout. The site check exercises 16 replay states with a minimal DOM stub. It does not assess browser layout.

## What was measured

- Eight restart boundaries per strategy and service contract. Each assertion uses the final business ledger.
- 64 native SQLite cases paired with the scripted baseline, including exact notification targets.
- 136 double-crash sequences with three snapshots per task.
- 72 deduplication expiry cases across scripted and native workers, with independent delays before each restart.
- Nine scripted chat trials across a budget pause and resume, with 24 local requests.
- Offline policy selection with 24 training runs and 36 paired evaluation runs.
- Delayed replica simulation with 24,000 held-out policy decisions.
- Five ordered streams of 10,000 tasks per policy. Audit lag and monitoring thresholds are defined in EXPERIMENTS.md.

SDK and local endpoint fixtures use the same worker subprocess and tool validator. No comparison of real providers is claimed. An external callback can retain state across restarts. In-flight concurrent writes, host crashes and third-party side effects are outside the benchmark.

## Distribution

Extract the entire demo ZIP and open index.html. The dist/assets directory contains the wheel, demo ZIP and SHA256SUMS.txt. Check both files with `sha256sum --check SHA256SUMS.txt` from that directory. The checksums apply to the published bytes. Fresh runs record new timings.

In this repository only the main branch push with the exact release commit message `Release ResumeProbe v1.2.0` triggers publication after all checks pass. The release job verifies the transferred files and targets the tested commit. Ordinary pushes build downloadable artifacts without publishing a release. Pages uses a separate manual workflow and requires GitHub Actions as the Pages source.
