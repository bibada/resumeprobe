# ResumeProbe

[![Recovery checks](https://github.com/bibada/resumeprobe/actions/workflows/test.yml/badge.svg)](https://github.com/bibada/resumeprobe/actions/workflows/test.yml)

[Offline demo ZIP](https://github.com/bibada/resumeprobe/releases/download/v1.1.0/resumeprobe-1.1.0-demo.zip) · [Python wheel and checksums](https://github.com/bibada/resumeprobe/releases/tag/v1.1.0)

**Find out whether a tool-using agent repeats a write after a crash.**

Python 3.10+ · Zero runtime dependencies · Offline by default · [简体中文](README.zh-CN.md) · [Experiment notes](EXPERIMENTS.md)

A ticket is saved, but its acknowledgement never reaches the agent. The process exits. A new worker sees an empty checkpoint and sends the request again. Did the service create a second ticket?

ResumeProbe runs that failure against a local HTTP service, restarts a Python worker, and checks the resulting SQLite ledger. It also includes separate simulations for delayed replicas and changing service conditions.

## Run the demo

Extract the entire demo ZIP and open **index.html**. Switch the service to
**Server ignores keys**, then compare **Stable key** with **Check status**.
Open the LangGraph report to inspect all 64 paired cases. The landing page is
bilingual and the detailed reports are in Chinese. No API key or Python installation
is needed for the replay.

From the repository root, run the four-policy comparison without an API key.

```console
python -m resumeprobe --compare --adaptive
```

Open `report/compare/index.html` and compare ticket counts for checkpoint and stable key.

## Does a native checkpoint prevent duplicate writes?

The following commands run 64 paired cases and replace the default reports under report and report/native.

```console
python -m pip install ".[langgraph]"
python -m resumeprobe
python -m resumeprobe --native
python verify_native.py
```

Open `report/native/paired.html` or download **native-checkpoints** from a successful CI run.
Select a cell to compare the first operation after restart and the final ledger with the scripted baseline.
Both runs can agree on a duplicate. The verifier independently checks every write and notification target.

The native worker uses LangGraph's SqliteSaver with synchronous persistence. A second process reads
the pending node and resumes the same thread with null input. Adaptive recovery also records write
intent and queries the service. For post-checkpoint crashes the harness pauses after the node,
verifies the persisted state and exits. This does not simulate power loss.

## Run the same crash inside LangGraph

From the current checkout, install the optional runtime and run the four-policy comparison.
No API key is needed.

```console
python -m pip install ".[langgraph]"
python -m resumeprobe --langgraph --compare --adaptive
python -m unittest -v test_langgraph
```

Open `report/langgraph/compare/index.html`. In `runs.json`, look for
`EXIT 73 / restart` between two graph starts. Count the committed tickets in
`effects` and check which ticket the notification references. With server deduplication,
the expected ticket counts are 2 for checkpoint only, 2 for a fresh key, 1 for a stable
key and 1 for reconciliation. A duplicate is an intentional negative control.

The worker runs a real two-node StateGraph and dies inside the HTTP tool node.
On restart a fresh graph routes from ResumeProbe's SQLite progress after any
pending write is reconciled. This tests external effects, not LangGraph's native
checkpointer. Run `python -m resumeprobe --langgraph` to include services that ignore
keys and all eight interruption points. [CI and downloadable comparison](https://github.com/bibada/resumeprobe/actions/workflows/test.yml)

## Repeat a model comparison with a request limit

Preview a plan without a key or network access. This example schedules nine
lost-acknowledgement trials against the local deduplicating ticket service.

```console
python -m resumeprobe batch examples/deepseek.json --policies checkpoint stable_key adaptive --repeats 3
```

For a live run, verify the model ID and endpoint, set the environment variable
named by `key_env` locally, then append `--max-calls 9` to run the first three
trials. **Live requests may incur charges.** Resume the same command with
`--resume --max-calls 27` in place of the original limit. The limit counts
requests across the batch, not dollars or tokens. Each trial reserves three
requests before starting, even if fewer are sent. Use a dedicated output
directory per plan. Keep the same model configuration and policy order.

Open `report-model/batch/index.html` for per-trial traces and aggregate results.
`summary.json` records measured responses, nearest-rank P95 in milliseconds,
token totals when complete, duplicate cases and pending trials. An endpoint
failure pauses the batch after saving the partial ledger. Invalid tool choices
count as rejected decisions. Resume skips previously reserved trials, including
unknown outcomes after interruption. Keep `batch.sqlite` to resume. A nonzero
exit flags an error or unknown reservation even on a later resume.

## Try the SDK

```python
from resumeprobe import run_case, write_report

rows = [run_case(policy=p, contract="ignore", cut="ticket.lost_ack")
        for p in ("stable_key", "adaptive")]
assert [r["ok"] for r in rows] == [False, True]
write_report(rows, "report/example")
```

The first policy retries against a service that ignores idempotency keys. The second uses a separate, authoritative status lookup. Both runs use a fresh service ledger.

| Recovery mechanism | Server deduplicates | Server ignores keys |
|---|---:|---:|
| Checkpoint alone | 4/8 | 4/8 |
| New key on restart | 4/8 | 4/8 |
| Reuse key | 8/8 | 4/8 |
| Reconcile pending write | 8/8 | 8/8 |

The eight cases combine two writes with four interruption boundaries. Each runs once. The lookup policy assumes a serialized service with a trustworthy operation index. These numbers measure scenario coverage, not production probabilities.

## Bring a decision function

Pass a synchronous callable or an object with `invoke(state)` to `run_case(decider=...)`. It receives `{"completed": {}}` or a checkpoint such as `{"completed": {"ticket": 2}}`. Return a dict with `name` and `arguments`. See [the runnable example](examples/adapter.py).

The decision provider stays in the supervisor behind a temporary loopback bridge. Only the worker is restarted. Use a stateless provider to avoid retaining knowledge between attempts. Let the harness own all writes. A workflow must return the declared ticket/notify schema. The bridge is a local test fixture, not a public service.

## Compare chat endpoints

Copy [models.json](examples/models.json), edit the URLs and model names and set the named environment variables. Use only trusted configurations. Each entry selects its own credential by environment variable name. Do not embed credentials in endpoint URLs. The command below performs up to nine model calls per endpoint and may incur charges.

```console
python -m resumeprobe benchmark models.json --out report-model/comparison
python -m resumeprobe report report-model/comparison/runs.json --out comparison.html
```

The runner expects Chat Completions tool calls. It tests three policies against one lost acknowledgement. The harness enforces tool order and IDs. Rejected decisions count as failures. Provider errors interrupt the batch. Earlier completed cases remain on disk. This is a recovery comparison, not a model leaderboard.

## Architecture

```mermaid
flowchart TD
    S[Supervisor] -->|launch and restart| W[Worker]
    W -->|read and save| C[(Checkpoint)]
    W -->|choose next step| D[Script, callable or model]
    W -->|HTTP write or lookup| T[Tool service]
    T --> L[(Business ledger)]
    S -->|verify final records| L
    S --> R[Offline report]
```

## Reproduce the research

The source checkout includes the following experiments and verification commands. Run from its root. The installed wheel contains the core SDK, CLI and crash viewer.

| Question | Commands |
|---|---|
| Do the final rows match the expected effects? | `python probe.py` then `python verify.py` |
| Can actions selected on tickets transfer to notifications? | `python policy_lab.py` |
| What if a missing record is stale? | `python uncertainty.py` then `python verify_delay.py` |
| Can delayed audits detect drift? | `python risk_lab.py` then `python verify_risk.py` |

Run `python -m unittest -v` for tests. See [release instructions](RELEASE.md) for rebuilding the demo. [Experiment notes](EXPERIMENTS.md) describe assumptions, seeds, scoring and limitations.

## Scope

This lab uses one worker, a single restart and two simulated business operations. It does not guarantee exactly-once delivery. The drift study uses virtual time and delayed shadow audits that may not be available in a deployed system. No private model logs are needed for the public demo.
