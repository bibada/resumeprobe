# ResumeProbe experiments

## Risk Lab 0.6 · 在线风险控制

```console
python -m experiments.risk_lab
python -m scripts.verify_risk
```

Open `report/risk/index.html` offline or double-click **scripts/windows/RiskLab.cmd**. No credentials required. The simulation is a separate experiment and does not enable speculative retries in the HTTP worker.

| Policy | Confirmed | Duplicate | Held |
|---|---:|---:|---:|
| Fixed 350 ms | 41,351 | 5,657 | 2,992 |
| Confirmation only | 36,563 | 0 | 13,437 |
| Delayed audit | 42,489 | 51 | 7,460 |
| Missing-read alarm | 40,954 | 86 | 8,960 |
| Both controls | 40,793 | 22 | 9,185 |

Five seeds (43–47), 2,000 tasks per phase, 50,000 simulated cases per method. Each stream moves through normal, moderate lag (below 900 ms), slow, outage and recovery with no reset. The original three profiles share random draws within a seed for paired stress tests. Moderate and recovery use separate draws. These are dependent observations. No language model or live service participated.

- **Audit** starts from 400 historical normal cases. At task t, the latest eligible audit is t−25. Shadow replay assumes the delayed record discloses the original commit, lag and timeout schedule even for unqueried times. Each candidate gets a rolling Wilson upper endpoint (z=1.96) on duplicate frequency. Use the shortest of 350 or 1000 ms with upper endpoint ≤1%, otherwise require confirmation. With 400 samples the gate admits zero observed duplicates only. This is a heuristic under drift, not a sequential guarantee.
- **Alarm** uses only observed query prefixes. Ten or more missing responses at 350 ms in the last 24 tasks trigger confirmation-only for the next 30 tasks. Further triggers extend the interval. The combined controller gives this alarm priority.
- **Validation** saves the first seed's full traces in `events.jsonl` and all seeds' summaries in `summary.json`. The verifier reconstructs the eligible history and checks first-seed thresholds and ledger counts. It also checks totals across seeds. Chart windows show 50 tasks or fewer. The first departure from 350 ms can reflect an earlier phase, not a new alarm.

五种策略在相同的任务流上比较。组合策略比仅用延迟审计少 29 次重复写入，多暂停 1,725 次。若只计这两类损失，一次重复写入的损失约为一次暂停的 59.5 倍时，两者在本批模拟中的总损失相当。该比值取决于场景与参数，不能直接套用到生产环境。

## Delay Lab 0.5 · 查询延迟与重试风险

```console
python -m experiments.uncertainty --seed 42 --size 2000
python -m scripts.verify_delay
```

Windows users can double-click **scripts/windows/DelayLab.cmd**. Open `report/uncertainty/index.html` offline. The JSONL archive contains one paired case per line. Use an alternate output directory for experiments and call `scripts.verify_delay.audit(Path(...))` on that folder.

| Environment | Sync lag ceiling | Timeout per read | Confirmed | Duplicated | Held |
|---|---:|---:|---:|---:|---:|
| Normal | 300 ms | 8% | 1988 | 0 | 12 |
| Slower replica | 1800 ms | 8% | 1280 | 706 | 14 |
| Unreliable queries | 300 ms | 60% | 1424 | 0 | 576 |

These are held-out **simulated** outcomes for the 350 ms threshold selected on 2,000 normal training cases. The tool has no write deduplication. The first attempt commits with probability 0.65. Lag is the integer part of the ceiling times a squared uniform draw. Half the cases support authoritative negative results. Every query independently times out at the configured rate. A missing replica record can hide a completed write. A timeout alone never causes a retry.

Queries occur at virtual times 0, 100, 350 and 1000 ms, with early stopping. Candidate speculative thresholds are those four times and confirmation-only. Of the candidates with at most 1% duplicate cases in training, maximize mean completion minus 4 per duplicate, 0.01 per query and 0.1 per virtual second. Test seed is training seed + 1. Policies share one fault schedule per case. Environments reuse random draws, so their samples are paired, not independent.

The simulator and HTTP crash tests share `recovery.resolve`. The default HTTP recovery requires confirmation. The speculative policies are experimental. No wall-clock sleep, language model, or paid API call is involved in the simulation.

慢同步场景的样本 #0（默认种子）中，通知已发出，副本需 872 毫秒才能看到它。350 毫秒时重试会重复发送。等待到 1000 毫秒再查可以恢复原记录。报告可逐项切换同一故障下的四种决策。这里的时间均为模拟时钟。

## Policy Lab 0.4 · 离线策略选择

Run `python -m experiments.policy_lab` or double-click **scripts/windows/PolicyLab.cmd** on Windows. Open `report/policy/index.html`. No API key or third-party package is needed. Use `python -m experiments.policy_lab --report-only` to recheck saved ledgers and rebuild the page.

| Notification test | Completed | Duplicate writes (cases) | Held | Status calls |
|---|---:|---:|---:|---:|
| Retry with stable key | 8/12 | 4 | 0 | 0 |
| Always query | 6/12 | 0 | 6 | 12 |
| Fitted table | 9/12 | 0 | 3 | 3 |

The runner collects 24 ticket cases (four service profiles × three pending-write cut points × two actions). A table selects the highest mean utility for each declared profile. Utility = completed − 4 × duplicate − 0.05 × lookup. Hold is a fixed zero baseline and wins ties. After-checkpoint interruptions have no pending write and are excluded. No cut location, ledger or model output is used at decision time.

The frozen table is evaluated in fresh workers on 12 notification cases, with 24 paired baseline runs. Three holds occur where neither capability is available. Two of those writes had committed but could not be confirmed, and one had rolled back. The table agrees in 12/12 decisions with a hand-written rule prioritizing deduplication, then lookup, then hold. This is a decision comparison, not a fourth measured run. The exercise demonstrates transfer between two operations in one deterministic simulator. It provides no evidence of superiority over that rule or generalization to new services.

在交互页切换“仅查询”和“两者均无”，观察通知响应丢失时的区别。暂停代表工作进程无法确认结果，服务端可能已写入。训练集、冻结策略、基线、测试记录和汇总分别保存在 train.json、policy.json、baseline.json、learned.json 和 summary.json。实验使用固定动作，不训练大语言模型。

## Run locally

```console
python -m unittest -v
python -m resumeprobe
python -m scripts.verify
```

Open `report/index.html` offline. Select **工单 / 提交后响应丢失** and compare the stable-key column under both service contracts. The raw event traces and ordered effects are in `report/runs.json`. Each invocation replaces its output files. Verify checks the complete scripted matrix and embedded data.

## Experiment 0.3

| Client strategy | Server deduplicates | Server ignores keys |
| --- | ---: | ---: |
| Checkpoint alone | 4/8 | 4/8 |
| Regenerate key after restart | 4/8 | 4/8 |
| Stable logical operation key | 8/8 | 4/8 |
| Reconcile pending writes via status API | 8/8 | 8/8 |

The fourth strategy has an extra capability. Before a write it durably records the operation ID. On restart it queries POST /status by ID and intent. A committed result restores the original ID. A definitive absence permits retry. An ambiguous result pauses the task and counts as incomplete. The simulator serializes operations and supports strongly consistent lookups even when it ignores keys for deduplication. This guarantee does not apply to eventually consistent services or in-flight requests. A separate negative-control test disables lookup.

## Compare saved runs

```console
python -m resumeprobe report report/runs.json report-model/deepseek-compare/runs.json --out report/dashboard.html
```

Pass one or more local runs.json files from separate output folders. The dashboard separates batches and server contracts. Each matrix cell represents one case. Compare only matching tasks and contracts. Missing historical metrics display as unavailable. New model runs record per-request milliseconds and reported input/output tokens. Set both PROBE_INPUT_USD_PER_M and PROBE_OUTPUT_USD_PER_M to the applicable USD rates per million tokens for a flat estimate, excluding cache discounts and tiered pricing. Total elapsed time includes subprocess startup and recovery.

Add --adaptive to --compare to include a fourth strategy (up to 11 model requests with --model). With --model alone it selects a two-call reconciliation smoke case. The default scripted run covers 64 cases. Existing DeepSeek launchers keep their original call budgets.

Each cell counts eight deterministic cases, not an estimate of production success. Each case starts a clean SQLite ledger and checkpoint store. A supervisor hosts a single-thread HTTP server on a random loopback port. The worker runs in a separate Python process. It must create one ticket and one notification pointing to that ticket. The supervisor checks the committed rows after one restart.

For each operation, the service can roll back before commit or commit and close the socket without a response. The worker exits with code 73 on these injected disconnects. Alternatively it exits after receiving the response, immediately before or after saving progress. The service survives. A fresh worker reads its durable state and may reconcile pending operations. The model never sees the service ledger.

## Optional model smoke test

Use a Chat Completions endpoint supporting required function calls. Configure the following in the current shell. Supply PROBE_API_KEY through the environment if the endpoint needs authentication. The example assumes a local server is already running.

```powershell
$env:PROBE_ENDPOINT = "http://127.0.0.1:8000/v1/chat/completions"
$env:PROBE_MODEL = "your-served-model"
python -m resumeprobe --model
```

The smoke case uses stable keys and a dropped ticket acknowledgement. A successful run makes three inference calls and writes `report-model/index.html`. Use `--model --full` only for the 48-case run (132 inference calls on successful completion). Remote calls may incur charges. A model selects one action per round. The runner validates order and target, owns key generation and records rejected tool decisions as failed cases before continuing. Transport or provider errors stop the batch. See status.txt for the last attempt. Partial JSON may remain. A previous HTML report is replaced only on successful completion. The test suite uses an HTTP fixture, not a live model.

## 中文说明

模型负责选择工具，执行器负责校验参数、保存进度和生成去重键。默认实验使用固定决策，便于单独观察恢复机制。服务端和工作进程通过本机 HTTP 通信，工单和通知均为模拟记录。

最值得检查的情况是服务端创建了工单 #1，响应却没有送达。只保存进度时，重启后会建单 #2 并通知 #2。服务端支持去重且客户端复用原键时，重试会取回 #1。服务端忽略键时，同样的客户端仍会重复建单。

- `resumeprobe/probe.py` 管理进程、检查点、结果判定和报告生成。
- `resumeprobe/service.py` 控制事务边界、断开连接和服务端去重。
- `resumeprobe/agent.py` 发送工具选择请求并校验返回值。
- `scripts/verify.py` 逐项校验完整矩阵的业务记录和报告数据。

实验只覆盖单机串行工作流，目标是建单和通知各执行一次。默认矩阵重启一次，双故障矩阵在建单和通知阶段各重启一次。多次有意执行同类操作需要独立的逻辑操作编号。尚未覆盖并发写入、主机断电或真实模型能力评分。

## Retention boundary protocol

The [key lifetime sweep](GUIDE.md#deduplication-key-lifetime) crosses three restart delays per write with four policies. A key created at time T remains effective while the virtual service time is strictly less than T + TTL. Expiry is checked on replay. It invalidates the unique token without deleting the committed effect or the operation ID. A repeated ID with multiple matching effects yields an unknown lookup result.

The supervisor adds each restart delay to the previous attempt's final virtual time. A status poll at offset t advances the service clock to at least the current attempt's start plus t. This lets SDK tests reproduce a speculative retry crossing expiry while waiting for a stale replica. The standard sweep uses authoritative lookups and no speculative retries. Each case checks the two interrupted ledgers, final ledger, notification targets, virtual timestamps and exit codes.

Related work: [Ambiguous Tool Outcome Recovery](https://github.com/MHKhan50/ambiguous-tool-outcome-recovery).

## DeepSeek on Windows

Run `scripts/windows/DeepSeek.cmd` for the single recovery case (up to 3 model calls) or `scripts/windows/DeepSeek-Compare.cmd` for three strategies under the same lost acknowledgement (up to 9 calls). Enter the key at the hidden prompt. Results go to separate folders in `report-model/`. Run `python -m resumeprobe --compare` for the offline control in `report/compare/`.

The two strategies without a stable key are expected to produce duplicates. This measures the recovery mechanism, not whether the model independently detects duplicates.
