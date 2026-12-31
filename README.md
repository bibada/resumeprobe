![ResumeProbe — After a lost response, a blind replay creates two tickets. A status lookup keeps one.](docs/assets/recovery.svg)

<p align="center">
  <a href="https://github.com/bibada/resumeprobe/releases/download/v1.2.0/resumeprobe-1.2.0-demo.zip"><strong>Download offline demo</strong></a> &nbsp; · &nbsp;
  <a href="docs/README.zh-CN.md">中文说明</a> &nbsp; · &nbsp;
  <a href="docs/GUIDE.md">SDK &amp; CLI</a> &nbsp; · &nbsp;
  <a href="docs/EXPERIMENTS.md">Experiments</a> &nbsp; · &nbsp;
  <a href="https://github.com/bibada/resumeprobe/releases/tag/v1.2.0">Release</a>
</p>

<p align="center">
  <a href="https://github.com/bibada/resumeprobe/actions/workflows/test.yml"><img alt="Recovery checks" src="https://github.com/bibada/resumeprobe/actions/workflows/test.yml/badge.svg"></a>
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/Python-3.10%2B-3377a6">
  <img alt="LangGraph SQLite" src="https://img.shields.io/badge/LangGraph-SQLite-146b61">
  <img alt="No API key needed for demo" src="https://img.shields.io/badge/demo-offline-146b61">
</p>

**ResumeProbe tests whether an AI agent repeats a tool call after a crash.** A local HTTP service commits a ticket, then drops the response. The worker exits with code 73. A new process resumes the task. ResumeProbe checks every committed write, including which ticket the notification points to.

## Replay a failure

**Without Python** · [Download the demo ZIP](https://github.com/bibada/resumeprobe/releases/download/v1.2.0/resumeprobe-1.2.0-demo.zip), extract it and open `index.html`. Select **Server ignores keys**. Switch from **Stable key** to **Check status** and watch the second ticket disappear. The landing page supports English and Chinese. Detailed reports are in Chinese.

**From source** · With Python 3.10+ in the repository root, run this offline comparison. No installation or model key is needed.

```console
python -m resumeprobe --compare --adaptive
```

Open `report/compare/index.html` or double-click [Quickstart.cmd](scripts/windows/Quickstart.cmd) on Windows.

### Two crashes in one task

From the current checkout, drop both the ticket response and the notification response.
Open the report to step through three snapshots of the same ledger.

```console
python -m resumeprobe --sequence ticket.lost_ack notify.lost_ack --out report/twice
```

In `report/twice/index.html`, choose **Checkpoint only** (仅检查点). The first process creates one ticket. The second creates another ticket and sends a notification. The third repeats that notification. [Run all 16 fault combinations](docs/GUIDE.md#two-crashes-in-one-task).

### What if the service forgets the key?

```console
python -m resumeprobe retention --ttl-ms 1000
```

Open `report/retention/index.html`. Pick a cell in the stable-key grid. With the first restart at 999 ms and the second at 1,000 ms, the service creates one ticket but sends two notifications. Each write has its own expiry time. [Explore the retention experiment](docs/GUIDE.md#deduplication-key-lifetime).

## When does a checkpoint fall short?

A checkpoint can tell the worker where to resume. When a response gets lost, the service may already have committed a write that the worker never recorded.

| Recovery strategy | Service deduplicates | Service ignores keys |
| :--- | :---: | :---: |
| Read the checkpoint | 4 / 8 | 4 / 8 |
| Generate a new key | 4 / 8 | 4 / 8 |
| Reuse the original key | **8 / 8** | 4 / 8 |
| Query the operation status | **8 / 8** | **8 / 8** |

Each cell counts correct ledgers across two operations and four interruption points. In this baseline the service keeps keys for the entire run. The lookup strategy depends on a reliable status endpoint. If the result is unknown, the worker pauses. These are deterministic scenarios, not production success rates.

[See the verified run](https://github.com/bibada/resumeprobe/actions/runs/52924837113) · [Reproduce 64 native LangGraph cases and their scripted controls](docs/GUIDE.md#does-a-native-checkpoint-prevent-duplicate-writes)

## Try the Python SDK

```python
from resumeprobe import run_case

for policy in ("stable_key", "adaptive"):
    result = run_case(policy=policy, contract="ignore", cut="ticket.lost_ack")
    print(policy, result["ok"], result["effects"])
```

The first run commits two tickets. The second recovers the original ticket ID and sends one notification. Both use a fresh SQLite ledger.

## Explore the repository

| Directory | Start here |
| --- | --- |
| [resumeprobe](resumeprobe/) | [Worker and fault injection](resumeprobe/probe.py) · [Native graph recovery](resumeprobe/graph.py) · [SDK](resumeprobe/sdk.py) |
| [experiments](experiments/) | [Policy selection](experiments/policy_lab.py) · [Stale reads](experiments/uncertainty.py) · [Drift monitoring](experiments/risk_lab.py) |
| [examples](examples/) | [Custom decision function](examples/adapter.py) · [Model configuration](examples/models.json) |
| [tests](tests/) | [Native checkpoint tests](tests/test_native.py) · [Batch budgets and resume](tests/test_batch.py) |
| [scripts](scripts/) | [Windows launchers](scripts/windows/) · [Ledger verification](scripts/verify.py) · [Demo build](scripts/make_site.py) |
| [docs](docs/) | [User guide](docs/GUIDE.md) · [Study design](docs/EXPERIMENTS.md) · [Release checks](docs/RELEASE.md) |

Run `python -m unittest -v` for the test suite. Install `python -m pip install ".[langgraph]"` for optional graph tests. Live model calls are opt-in and may incur charges. [Preview a batch before spending](docs/GUIDE.md#repeat-a-model-comparison-with-a-request-limit).
