# ResumeProbe 1.0.0

This release contains a Python SDK and CLI, the local worker and HTTP simulator, four research reports and a bilingual trace explorer. The wheel has no runtime dependencies. The source archive also includes the training, simulation and verification scripts.

## Rebuild from a clean checkout

Use Python 3.10+ with pip, setuptools 77+ and Node 20+ for the optional static logic check. Run from the checkout root.

```console
python -m unittest -v
python probe.py --out report/release
python policy_lab.py --out report/policy-release
python uncertainty.py
python risk_lab.py
python make_site.py
node check_site.cjs
python -m pip wheel . --no-deps --wheel-dir dist
python check_wheel.py
```

The site builder verifies the four local batches and writes five static files to dist/site. Only the scripted runs are packaged. The wheel check installs into a temporary environment and runs the console entry point, crash comparison and adapter example outside the source checkout. The site logic check uses a minimal DOM stub, not a visual browser test.

## What was measured

- Eight restart boundaries per strategy and service contract. Each assertion uses the final business ledger.
- Offline policy selection with 24 training runs and 36 paired evaluation runs.
- Delayed replica simulation with 24,000 held-out policy decisions.
- Five ordered streams of 10,000 tasks per policy. Audit lag and monitoring thresholds are defined in EXPERIMENTS.md.

SDK and local endpoint fixtures use the same worker subprocess and tool validator. No comparison of real providers is claimed. An external callback can retain state across restarts. In-flight concurrent writes, host crashes and third-party side effects are outside the benchmark.

## Distribution

For the offline demo, extract the entire site ZIP and open index.html. To host, serve the five files from the same directory. The manual Pages workflow builds from source, verifies the local study and deploys only the site directory. Select GitHub Actions as the repository Pages source before running it. Registry publication, GitHub release creation and site deployment are separate from building this distribution.
