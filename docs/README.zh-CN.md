![ResumeProbe · 响应丢失后，直接重试会重复建单，查询状态可以找回原工单](assets/recovery.svg)

**[下载离线演示](https://github.com/bibada/resumeprobe/releases/download/v1.2.0/resumeprobe-1.2.0-demo.zip)**　·　[English](../README.md)　·　[SDK 与命令行](GUIDE.md)　·　[实验设计](EXPERIMENTS.md)　·　[版本发布](RELEASE.md)

[![Recovery checks](https://github.com/bibada/resumeprobe/actions/workflows/test.yml/badge.svg)](https://github.com/bibada/resumeprobe/actions/workflows/test.yml)

**ResumeProbe 用来测试 Agent 崩溃恢复后会不会重复写入。** 工单已创建，响应却在途中丢失。工作进程以退出码 73 结束。新进程恢复任务后，程序会核对 SQLite 里的每条写入，连通知究竟指向哪张工单也一起检查。

## 三分钟体验

[下载离线演示包](https://github.com/bibada/resumeprobe/releases/download/v1.2.0/resumeprobe-1.2.0-demo.zip) · [安装包与校验值](https://github.com/bibada/resumeprobe/releases/tag/v1.2.0)

解压整个 ZIP，打开 **index.html**，切换到中文。选择「服务端忽略去重键」，依次点击「复用稳定键」和「先查状态」，
查看工单数量如何变化。页面下方还可以打开 LangGraph 的 64 组对照和 9 组本地模拟评测。回放无需安装 Python。

从源码运行需要 Python 3.10 或更高版本。Windows 用户可双击 [Quickstart.cmd](../scripts/windows/Quickstart.cmd)，也可以在仓库根目录执行以下命令。两种方式都不需要模型密钥。

```console
python -m resumeprobe --compare --adaptive
```

打开 `report/compare/index.html`，比较仅保存检查点和复用稳定键两列的工单数。

## 如果建单和通知的响应都丢了呢？

在最新源码目录中执行以下命令，无需模型或密钥。

```console
python -m resumeprobe --sequence ticket.lost_ack notify.lost_ack --out report/twice
```

打开 `report/twice/index.html`，选「仅检查点」，依次点击「初次执行」「重启 1」「重启 2」。
第一次退出时已有工单 #1。第一次重启又创建了工单 #2，并发送一条指向 #2 的通知。第二次重启重复发送了通知。
切换到「先查询」，检查同一任务的最终记录如何变化。若状态无法确认，工作进程会暂停，后续故障不会继续注入。

运行 `python -m experiments.sequence` 验证 16 种中断组合、4 种策略和 2 种服务端行为，共 128 组。
安装 LangGraph 扩展后追加 `--native` 可再验证 8 组原生检查点实验。完整报告位于 `report/sequence/matrix/index.html`。

## 去重键过期后，重试还安全吗？

在最新源码目录运行下面的命令，模拟工单和通知都已写入、两次响应都丢失的情况。服务端保留业务记录，去重键从各自写入时刻起生效，满 1,000 毫秒失效。使用虚拟时钟，不需要等待实际过期。

```console
python -m resumeprobe retention --ttl-ms 1000
```

打开 `report/retention/index.html`。行对应第一次重启前等待的时间，列对应第二次。每格显示「工单数 / 通知数」。点击「稳定键」热力图中的任意格子，查看三次进程退出时的记录。

| 第一次等待 | 第二次等待 | 稳定键策略的结果 |
|---:|---:|---|
| 999 ms | 999 ms | 1 张工单，1 条通知 |
| 999 ms | 1,000 ms | 1 张工单，2 条通知 |
| 1,000 ms | 999 ms | 2 张工单，1 条通知指向第二张工单 |
| 1,000 ms | 1,000 ms | 2 张工单，2 条通知都指向第二张工单 |

默认验证 36 组实验。安装 LangGraph 扩展后追加 `--native`，可以再跑 36 组原生恢复实验。在报告右上角切换数据来源，核对同一等待时间组合下的两份结果。这里假设操作状态仍可准确查询，实验数据不能用来推断真实服务的过期时间。

## 原生检查点能防止重复写入吗？

服务端已经写入、客户端还没保存进度时，检查点里看不到这次写入。下面是[已验证的实验结果](https://github.com/bibada/resumeprobe/actions/runs/52924837113)。每格包含两种工具操作和四个中断位置，数字表示最终业务记录正确的用例数。

| 恢复策略 | 服务端去重 | 服务端忽略去重键 |
| :--- | :---: | :---: |
| 仅检查点 | 4 / 8 | 4 / 8 |
| 重启换键 | 4 / 8 | 4 / 8 |
| 复用稳定键 | **8 / 8** | 4 / 8 |
| 先查询写入状态 | **8 / 8** | **8 / 8** |

先查询策略依赖可靠的状态接口。若无法确认写入结果，程序会暂停。表中数字只能描述这些固定场景，不能推算生产环境的成功率。

以下命令运行 64 组配对实验，覆盖 report 和 report/native 下的默认报告。

```console
python -m pip install ".[langgraph]"
python -m resumeprobe
python -m resumeprobe --native
python -m scripts.verify_native
```

打开 `report/native/paired.html`，或从上方 CI 徽章进入最新成功的运行记录，下载 **native-checkpoints**。
点击任意结果，比较原生恢复和脚本基线在相同条件下的首次操作、工单数与通知数。两组结果相同也可能意味着都重复写入了。
校验脚本独立核对每条记录及通知指向的工单。

原生模式使用 LangGraph 的 SqliteSaver 同步保存图状态。新进程沿用线程 ID，读取待执行节点，以空输入继续执行。
「先查询」额外保存写入意图并查询服务端。「进度保存后」通过暂停节点后续执行、核实持久化结果再退出实现，未模拟主机断电。

## 在 LangGraph 节点中复现重复写入

在当前源码目录运行以下命令，无需模型密钥。

```console
python -m pip install ".[langgraph]"
python -m resumeprobe --langgraph --compare --adaptive
python -m unittest -v tests.test_langgraph
```

打开 `report/langgraph/compare/index.html`。在同目录的 `runs.json` 中找到
`EXIT 73 / restart`，检查重启前后两次图启动记录，再看 `effects` 中创建了几张工单、通知指向哪一张。
当服务端支持去重时，仅保存检查点和重启换键预计各产生两张工单，复用稳定键和先查询状态预计各产生一张。

工作进程在 StateGraph 的工具节点内退出。新进程按策略处理未确认的写入，再根据 ResumeProbe 的 SQLite 进度选择入口。
这里检验的是外部工具写入结果，未使用 LangGraph 原生检查点。运行 `python -m resumeprobe --langgraph`
可覆盖两种服务端行为和八个中断点。[查看 CI 和对照报告](https://github.com/bibada/resumeprobe/actions/workflows/test.yml)

## 有请求上限的模型批量评测

先预览计划。下面的命令不访问模型接口，也不需要密钥。它会安排三种策略各运行三次，模拟工单写入后响应丢失，服务端支持去重。

```console
python -m resumeprobe batch examples/deepseek.json --policies checkpoint stable_key adaptive --repeats 3
```

真实调用可能付费。核对配置中的模型名和地址，在本机设置 `DEEPSEEK_API_KEY` 后，给上面的命令追加 `--max-calls 9` 可先跑三组。
续跑时将该参数替换成 `--resume --max-calls 27`，保持模型、策略顺序和重复次数不变。
上限按整批累计请求数计算，不限制金额或 Token。每组开始前预留 3 次，实际调用较少时也不退回。

在 `report-model/batch/index.html` 查看每组轨迹与汇总。`summary.json` 记录重复写入、响应数、响应时间 P95 和用量。
接口出错时保留已有业务记录并暂停；模型选错工具时记录为决策被拒。保留 `batch.sqlite` 才能续跑。
已预留的组不会自动重跑，包括中断后结果未知的组。整批存在执行错误或未知结果时，命令返回非零退出码。

## 实验入口

所有启动器都在 [scripts/windows](../scripts/windows/) 下。原来的 `python probe.py` 命令改为 `python -m resumeprobe`，合并报告使用 `python -m resumeprobe report`。

| Windows 入口 | 用途 |
|---|---|
| [Quickstart.cmd](../scripts/windows/Quickstart.cmd) | 比较四种恢复策略，不调用模型 |
| [PolicyLab.cmd](../scripts/windows/PolicyLab.cmd) | 建单训练、通知测试，比较手写规则 |
| [DelayLab.cmd](../scripts/windows/DelayLab.cmd) | 观察数据过期如何影响重试 |
| [RiskLab.cmd](../scripts/windows/RiskLab.cmd) | 比较固定阈值、审计、告警和组合策略 |
| [DeepSeek.cmd](../scripts/windows/DeepSeek.cmd) | 单次真实模型实验，最多 3 次付费调用 |
| [DeepSeek-Compare.cmd](../scripts/windows/DeepSeek-Compare.cmd) | 三种策略对照，最多 9 次付费调用 |

模型启动器隐藏输入 API Key，凭据仅供进程使用。默认实验、SDK 示例与公开演示均不需要密钥。若接入自己的决策函数，调用方自行控制外部服务费用。

## 如何阅读结果

完成要求只有一张工单和一条指向该工单的通知。暂停表示系统无法确认执行结果，即使服务端恰好已提交也不计为完成。实验中的精确查询假设没有并发在途写入。时间阈值是模拟研究选项，默认恢复路径要求明确确认。

[SDK 与命令行](GUIDE.md) · [技术报告](EXPERIMENTS.md) · [发布与复现](RELEASE.md)
