# Choosing an agent evaluation tool

[中文选型](#中文选型) · [Measured results](#measured-results) · [Try your own trace](#try-your-own-trace)

**Which team accepted ticket T17, and did approval arrive first?** A dispatcher
can request Logistics, receive a receipt from Refunds and still tell the user
that Logistics took the ticket. To catch this, record the request, the receipt
and their order. Keep any existing test that already checks all three.

## Where to start

These are **documented workflows**. Start with the evidence you have.
If your agent already emits traces, check whether they identify the receiving
team. If you need to run the handoff itself, look for a task runner.
The [ticket experiment](#measured-results) tests selected metrics from two external packages.

| Tool | What to inspect or run | How to score it | Experiments and review |
| --- | --- | --- | --- |
| Agent Eval Studio | [Pair requests and receipts](../agent_eval/handoff.py) by call ID and check the ticket and roles | [`chain`, `before`, `count`](format.en.md#write-checks) or a [Python judge](format.en.md#score-with-a-local-python-function) | [Model, prompt and version matrix](../agent_eval/experiments.py) with [paired traces](assets/traces.jpg) in a local workbench |
| AgentEvals | [Match a reference trajectory](https://docs.langchain.com/langsmith/trajectory-evals) when a handoff is a tool call | Choose a matching mode, customize argument comparisons or use a judge | Run the matcher in tests or compare experiments in [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results) |
| DeepEval | [Check tool calls](https://deepeval.com/docs/metrics-tool-correctness) or [evaluate a subagent after an OpenAI Agents handoff](https://deepeval.com/integrations/frameworks/openai-agents) | Select inputs, outputs and order, or implement [`BaseMetric`](https://deepeval.com/docs/metrics-custom) | [Local test records](https://deepeval.com/docs/evaluation-local-backend-storage) or [Confident AI reports](https://deepeval.com/docs/evaluation-end-to-end-single-turn) |
| Inspect AI | Run [agent handoffs](https://inspect.aisi.org.uk/multi-agent.html) in a task, optionally with a [sandbox](https://inspect.aisi.org.uk/sandboxing.html) | Write a [scorer](https://inspect.aisi.org.uk/custom-scorers.html) using task state and the target | Inspect messages and scores in [Inspect View](https://inspect.aisi.org.uk/log-viewer.html) |
| Promptfoo | Check [tool sequences on instrumented traces](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) | Configure assertions or add a [Python function](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/) | Compare [prompts and models](https://www.promptfoo.dev/docs/intro/) in the [web viewer](https://www.promptfoo.dev/docs/usage/web-ui/) |
| Langfuse | Follow [agent and tool observations](https://langfuse.com/docs/observability/features/observation-types) in a trace | Supply [per-item or whole-run evaluators](https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk) | [Compare runs](https://langfuse.com/docs/evaluation/experiments/compare-experiments) and open individual traces |
| Arize Phoenix | Inspect [nested OpenInference spans](https://arize.com/docs/phoenix/tracing/concepts-tracing/what-are-traces) | Use [evaluator functions](https://arize.com/docs/phoenix/datasets-and-experiments/how-to-experiments/running-experiments) or [human annotations](https://arize.com/docs/phoenix) | [Compare answers and agent steps](https://arize.com/docs/phoenix/learn/compare-experiments) on a dataset |
| Ragas | Check [retrieval quality](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) or [tool sequences and arguments](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/agents/) | Define a metric such as `@discrete_metric` | Run [`@experiment` and inspect a local CSV](https://docs.ragas.io/en/stable/getstarted/experiments_quickstart/) |
| OpenAI Evals | Reuse an evaluation from the [open-source registry](https://github.com/openai/evals) | Use a template or [implement a custom eval](https://github.com/openai/evals/blob/main/docs/custom-eval.md) | [Run an eval or suite](https://github.com/openai/evals/blob/main/docs/run-evals.md) and inspect local logs |
| AgentBench | Run [interactive benchmark tasks](https://github.com/THUDM/AgentBench) such as DBBench | See the [task-specific database result check](https://github.com/THUDM/AgentBench/blob/main/src/server/tasks/dbbench/task.py) | Compare scores within one edition. The [original paper](https://arxiv.org/abs/2308.03688) and AgentBench FC cover different task sets |

## Measured results

**12 synthetic tickets.** We ran AgentEvals 0.0.9 and DeepEval 4.3.7 on
[the same messages](../benchmarks/tool_handoff/cases.json) with no model or
live tool calls. AgentEvals used one reference. Our [adapter](../benchmarks/tool_handoff/compare.py)
paired tool outputs by call ID for DeepEval. Both DeepEval columns below check
arguments and outputs at threshold 1. Exact I/O also requires an identical call
sequence. Studio used [12 written task rules](../benchmarks/tool_handoff/studio_checks.json).

| Change | AgentEvals strict | AgentEvals unordered | DeepEval I/O | DeepEval exact I/O | Studio |
| --- | --- | --- | --- | --- | --- |
| C02 · Refunds accepted instead of Logistics | Match | Match | 2/3 | 0 | Fail, receipt #7 |
| C04 · Two independent lookups swapped | Miss | Match | 1 | 0 | Pass |
| C05 · Permission checked after transfer | Miss | Match | 1 | 0 | Fail, transfer #4 before approval #7 |

C02 shows why the receipt matters. DeepEval's default tool score was 1.
Checking inputs and outputs lowered it to 2/3. Studio allowed either lookup
first and required both to succeed before transfer. Only Studio received the
incomplete capture flag in C11, so its `unknown` reflects extra information.
[All seven external configurations](../benchmarks/tool_handoff/table.md) ·
[Raw scores](../benchmarks/tool_handoff/external.json)

**What if both lookup orders are valid references?** In a separate run we
swapped the request and receipt pairs #2–3 and #4–5 in the reference. Accepting
either reference changed only C04 for AgentEvals strict and DeepEval exact I/O.
Both then accepted C04 and rejected C05. To reproduce, copy `compare.py` and
`cases.json` into a fresh directory. Swap those pairs under `reference` only,
move C04 to the front of `cases` for the runner's first-row check and rerun.
Match results by ID and accept a pass from either run.

**[648 synthetic traces, four local checkers](../benchmarks/interleaving/README.md).**
Checking the first pair and counting calls accepted 12 of 216 broken
traces and rejected 72 of 216 valid ones. Both handwritten Python and Studio's
`chain` matched all 432 known labels and returned `unknown` for the other 216.
These fixtures cannot establish a framework ranking or production error rate.

**Recorded model routing.** In [LangGraph Swarm](../integrations/swarm/README.md),
case `SW-08` in `SWARM-08` asked about shipping. Qwen3 selected billing. The
transfer succeeded and the task failed. The specialists used scripted replies.
Use `python3 -B -m agent_eval compare --example swarm --lang en --summary` to
rescore the [recording](../agent_eval/swarm.json) without new inference.

Run these commands from the source root with Python 3.10+. The first rescores
Studio and validates saved external results. The second runs the four local
checkers. To execute both external packages again, follow the
[version-specific instructions](../benchmarks/tool_handoff/README.en.md#reproduce-from-the-source-root).

```sh
python3 -B -m benchmarks.tool_handoff.run
python3 -B -m benchmarks.interleaving.run
```

## Try your own trace

Already using OpenTelemetry? [Export an in-memory trace](../integrations/opentelemetry/README.md) from the Python SDK and translate its selected spans and links into an evaluation case. The example runs without a collector.

1. [Import a redacted case](format.en.md#import-an-existing-trace). Keep event order, roles, call IDs and ticket IDs. Set `"complete": false` on partial recordings. For writes, collect independent evidence of the final state.
2. Check each pair and [count the expected targets](../integrations/langgraph/parallel/README.md). A missing request and receipt can disappear together. Try swapping two valid receipts, then change just one ticket ID.
3. After changing your agent, record a fresh run with the same case IDs, inputs and checks. [Compare the runs](format.en.md#compare-and-analyze-runs). An `unknown` blocks the gate. Rescoring old events only tests the checks.

## 中文选型

**工单 T17 最后由谁接手，交接前是否已经获批？** 发给物流组的请求，可能收到退款组的接手回执。要验收这次交接，需保留请求、回执和先后顺序。已有测试能核实这些条件时，可以继续沿用。

下表按官方文档和源码列举用法，[英文表](#where-to-start)附各项出处。已有轨迹时，先确认能看到接手方。需要实际执行交接时，先看任务执行方式。

| 工具 | 交接或任务证据 | 定制评分 | 实验与查看结果 |
| --- | --- | --- | --- |
| Agent Eval Studio | [按调用 ID 配对](../agent_eval/handoff.py)，核对角色和业务对象 | [顺序、配对、次数](format.md#检查规则)或 [Python 裁判](format.md#扩展评分方法) | 模型、提示词和版本矩阵，本地双轨对照 |
| [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) | 将交接工具调用与参考轨迹匹配 | 匹配模式、参数比较函数或模型裁判 | 测试中运行，也可接 LangSmith 比较实验 |
| [DeepEval](https://deepeval.com/integrations/frameworks/openai-agents) | 核对工具调用，也能评测 OpenAI Agents 交接后的子智能体 | 选择参数、输出、顺序或自定义指标 | 本地测试记录或 Confident AI 报告 |
| [Inspect AI](https://inspect.aisi.org.uk/multi-agent.html) | 在任务中执行多智能体交接，可选沙箱 | 依据任务状态和目标写评分函数 | Inspect View 查消息和判分 |
| [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) | 对采集到的工具调用序列做断言 | 配置断言或写 Python 函数 | 网页并排比较提示词和模型 |
| [Langfuse](https://langfuse.com/docs/observability/features/observation-types) | 顺着轨迹查看智能体和工具的输入输出 | 按单条或整组评分 | 比较实验，打开单条轨迹 |
| [Arize Phoenix](https://arize.com/docs/phoenix/learn/compare-experiments) | 查看嵌套调用和人工标注 | 编写评估函数 | 从同题答复差异追到具体调用 |
| [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | 检索质量、工具顺序和参数 | 自定义指标 | 用 `@experiment` 运行，可查本地 CSV |
| [OpenAI Evals](https://github.com/openai/evals) | 复用开源仓库的评测任务 | 模板或自定义评测逻辑 | 执行单项或套件，查看本地日志 |
| [AgentBench](https://github.com/THUDM/AgentBench) | 在数据库等交互环境执行基准任务 | 按各任务的判断逻辑计分 | 在同一版基准内比较成绩 |

### 实测范围

- [12 条合成工单](../benchmarks/tool_handoff/README.md)实际运行了 AgentEvals 0.0.9 和 DeepEval 4.3.7 的七种配置。C02 的第 7 条回执显示退款组接手。DeepEval 默认得 1，核对输入输出后得 2/3，低于设定的阈值 1。
- C04 交换两次独立查询，C05 交接后才查权限。使用一条参考轨迹时，AgentEvals 严格模式都不匹配，无序模式都匹配。DeepEval 核对输入输出时两条都得 1，再要求调用序列完全一致时两条都得 0。Studio 要求两项查询均在交接前成功，因而仅通过 C04。C11 只有 Studio 收到采集不完整的标记。
- 另一次复跑把参考轨迹的第 2–3 条和第 4–5 条消息整对换序。两轮按用例 ID 对齐，任一参考匹配就接受。AgentEvals 严格模式和 DeepEval 精确输入输出模式都只改变了 C04 的结论，均通过 C04、拒绝 C05。这是额外组合的判法，未计入原表。
- [648 条合成轨迹](../benchmarks/interleaving/README.md)另测四种本地检查方法。首对匹配加次数检查误放 12/216、误拦 72/216。手写检查和 `chain` 都判对了 432 条可判定轨迹，另有 216 条证据不足。两组样本均无法推算线上错误率或框架排名。
- [Swarm 采集记录](../integrations/swarm/README.md)中，`SWARM-08` 的 `SW-08` 问物流，Qwen3 分给了退款组。交接成功，任务失败。模型负责分流，专员按脚本答复。回放不会重新调用模型。

[上方命令块](#measured-results)依次重算 Studio 并核对已存外部分数、运行四种本地检查。[重跑外部评分包](../benchmarks/tool_handoff/README.md#从源码根目录复验)需要对应环境。

接入时先[导入脱敏轨迹](format.md#最小输入)，逐笔核对回执并清点目标，写操作另查最终台账。修改 Agent 后用相同输入和规则重新采集，再[比较版本](format.md#比较版本)。证据不足的 `unknown` 也会阻止门禁通过。
