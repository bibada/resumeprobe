# ResumeProbe 1.0

## 在 LangGraph 节点中复现重复写入

在当前源码目录运行以下命令，无需模型密钥。

```console
python -m pip install ".[langgraph]"
python -m resumeprobe --langgraph --compare --adaptive
python -m unittest -v test_langgraph
```

打开 `report/langgraph/compare/index.html`。在同目录的 `runs.json` 中找到
`EXIT 73 / restart`，检查重启前后两次图启动记录，再看 `effects` 中创建了几张工单、通知指向哪一张。
当服务端支持去重时，仅保存检查点和重启换键预计各产生两张工单，复用稳定键和先查询状态预计各产生一张。

工作进程在 StateGraph 的工具节点内退出。新进程按策略处理未确认的写入，再根据 ResumeProbe 的 SQLite 进度选择入口。
这里检验的是外部工具写入结果，未使用 LangGraph 原生检查点。运行 `python -m resumeprobe --langgraph`
可覆盖两种服务端行为和八个中断点。[查看 CI 和对照报告](https://github.com/bibada/resumeprobe/actions/workflows/test.yml)

测试 Agent 进程崩溃重启后是否重复写入。实验使用本地 HTTP 服务、独立的 SQLite 业务记录和可中断的 Python 工作进程。

## 三分钟体验

解压演示站压缩包，打开 index.html，切换到中文。选择「复用稳定键」，再把服务端切到「忽略去重键」。查看右侧的两张工单，最后选择「先查状态」比较结果。

在源码目录运行以下命令，无需密钥。

```console
python probe.py --compare --adaptive
```

打开 report/compare/index.html。前两组出现重复记录是预期结果。完整 64 组实验使用 python probe.py。

## 实验入口

| Windows 入口 | 用途 |
|---|---|
| PolicyLab.cmd | 建单训练、通知测试，比较手写规则 |
| DelayLab.cmd | 观察数据过期如何影响重试 |
| RiskLab.cmd | 比较固定阈值、审计、告警和组合策略 |
| DeepSeek.cmd | 单次真实模型实验，最多 3 次付费调用 |
| DeepSeek-Compare.cmd | 三种策略对照，最多 9 次付费调用 |

模型启动器隐藏输入 API Key，凭据仅供进程使用。默认实验、SDK 示例与公开演示均不需要密钥。若接入自己的决策函数，调用方自行控制外部服务费用。

## 如何阅读结果

完成要求只有一张工单和一条指向该工单的通知。暂停表示系统无法确认执行结果，即使服务端恰好已提交也不计为完成。实验中的精确查询假设没有并发在途写入。时间阈值是模拟研究选项，默认恢复路径要求明确确认。

[SDK 与命令行](README.md) · [技术报告](EXPERIMENTS.md) · [发布与复现](RELEASE.md)
