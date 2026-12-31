# ResumeProbe user guide

[Project home](../README.md) · [Offline demo](https://github.com/bibada/resumeprobe/releases/download/v1.2.0/resumeprobe-1.2.0-demo.zip) · [Experiment design](EXPERIMENTS.md)

Run commands from the repository root. Older checkouts used root-level launchers.
Use `python -m resumeprobe` for the runner and `python -m resumeprobe report` for saved runs.
The experiment and verification modules now live under `experiments` and `scripts`.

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

## Two crashes in one task

Use the current source checkout for this feature. Select one boundary per operation, in order.
Available boundaries are `before_commit`, `lost_ack`, `before_checkpoint` and `after_checkpoint`.
The CLI runs all four recovery policies under both service contracts. It rejects `--model` for sequences.

```console
python -m resumeprobe --sequence ticket.lost_ack notify.lost_ack --out report/twice
python -m experiments.sequence
```

The first command writes eight cases to `report/twice`. The second checks 128 cases
(16 boundary pairs × 4 policies × 2 contracts) in `report/sequence/matrix`.
Add `--native` to the second command to include eight LangGraph cases with both responses lost.
The [CI workflow](https://github.com/bibada/resumeprobe/actions/workflows/test.yml) publishes
the combined HTML and JSON as **double-crash-matrix**.

```python
from resumeprobe import run_case

row = run_case(policy="checkpoint", cut=("ticket.lost_ack", "notify.lost_ack"))
assert [a["exit_code"] for a in row["attempts"]] == [73, 73, 0]
assert [len(a["effects"]) for a in row["attempts"]] == [1, 3, 4]
```

Each snapshot contains all committed effects at process exit. The timeline buttons change
the selected snapshot while the verdict always refers to the final ledger.
A held or rejected decision stops execution early. Inspect `exit_code` before interpreting
`planned_cut` as an injected failure. Reports saved before this feature remain readable.

## Deduplication key lifetime

The current checkout can expire a service's idempotency key while retaining the underlying business record. Both writes commit and lose their responses. The supervisor advances a virtual clock between worker processes, so the chosen interval adds no wall-clock sleep.

```console
python -m resumeprobe retention --ttl-ms 1000
```

Open `report/retention/index.html`. Rows are the delay before the first restart. Columns are the delay before the second restart. Cells show ticket and notification counts. Select one to inspect the ledger snapshots and trace. The first grid compares the same stable key before, at and after expiry. Use `--out` to keep separate experiments.

The default command runs 36 cases. Add `--native` with the LangGraph extra installed to repeat all 36 with SQLite checkpoints. The CI artifact **retention-boundaries** contains the paired reports. Select either engine in the report to compare equivalent runs.

```python
from resumeprobe import run_case

row = run_case(policy="stable_key", cut=("ticket.lost_ack", "notify.lost_ack"),
               ttl_ms=1000, restart_ms=(999, 1000))
assert row["effects"] == [(1, "ticket", None), (2, "notify", 1), (3, "notify", 1)]
```

For a single interruption use an integer delay. For two interruptions supply two delays or one integer to repeat it. Both timing arguments are required and apply only to a deduplicating service. A hit never refreshes the lifetime. The key expires when its age reaches the TTL. The operation index remains queryable. The experiment makes no assumptions about any live provider's retention period.

## Does a native checkpoint prevent duplicate writes?

The following commands run 64 paired cases and replace the default reports under report and report/native.

```console
python -m pip install ".[langgraph]"
python -m resumeprobe
python -m resumeprobe --native
python -m scripts.verify_native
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
python -m unittest -v tests.test_langgraph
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

Pass a synchronous callable or an object with `invoke(state)` to `run_case(decider=...)`. It receives `{"completed": {}}` or a checkpoint such as `{"completed": {"ticket": 2}}`. Return a dict with `name` and `arguments`. See [the runnable example](../examples/adapter.py).

The decision provider stays in the supervisor behind a temporary loopback bridge. Only the worker is restarted. Use a stateless provider to avoid retaining knowledge between attempts. Let the harness own all writes. A workflow must return the declared ticket/notify schema. The bridge is a local test fixture, not a public service.

## Compare chat endpoints

Copy [models.json](../examples/models.json), edit the URLs and model names and set the named environment variables. Use only trusted configurations. Each entry selects its own credential by environment variable name. Do not embed credentials in endpoint URLs. The command below performs up to nine model calls per endpoint and may incur charges.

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
| Do the final rows match the expected effects? | `python -m resumeprobe` then `python -m scripts.verify` |
| Can actions selected on tickets transfer to notifications? | `python -m experiments.policy_lab` |
| What if a missing record is stale? | `python -m experiments.uncertainty` then `python -m scripts.verify_delay` |
| Can delayed audits detect drift? | `python -m experiments.risk_lab` then `python -m scripts.verify_risk` |

Run `python -m unittest -v` for tests. See [release instructions](RELEASE.md) for rebuilding the demo. [Experiment notes](EXPERIMENTS.md) describe assumptions, seeds, scoring and limitations.

## Scope

This lab runs one worker at a time, with one or two restarts and two simulated business operations. It does not guarantee exactly-once delivery. The drift study uses virtual time and delayed shadow audits that may not be available in a deployed system. No private model logs are needed for the public demo.
