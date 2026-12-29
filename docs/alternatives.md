# Choosing a model or agent evaluation tool

[中文选型](#中文选型) · [Measured results](#measured-results) · [Try your own trace](#try-your-own-trace)

## Where to start

**What changed when you switched models or added another agent?** Agent Eval Studio
lets you replay two kinds of evidence in one local workbench. Both examples
run offline from this source tree with Python 3.10+ and the standard library.

- **Model answers.** Give Studio the same questions, answer key and saved replies.
  In [question m12](model-evaluation.md), one model answered `B` and another
  added a sentence after `B`. Only the first met the single-letter requirement.
  The report separates invalid formats, wrong answers and capture errors.
- **Agent actions.** Give Studio ordered events and [task rules](format.en.md#write-checks).
  In [three pickup cases](review.md), both receipts say `ok`. The [`chain` rule](../agent_eval/handoff.py)
  pairs each request with its receipt by call ID and compares return IDs.
  In HO-01 the IDs conflict at events #2 and #4. HO-02 passes despite out-of-order
  receipts. In HO-03 a missing call ID at #5 leaves the verdict `unknown`
  and blocks the gate.

Keep your existing checks if they already answer the question. To verify a write,
record the final state independently. A tool request alone cannot prove the write
succeeded. [Compare recorded runs](format.en.md#compare-and-analyze-runs)
to find fixes and regressions, then open the [paired traces](assets/traces.jpg).

### How the tools fit together

Tool names link to **official sources**. The last column assumes you have mapped
the relevant fields to Studio's format. The [ticket experiment](#measured-results)
covers two external packages, AgentEvals and DeepEval.

| Tool | When to use it | What to check in Studio |
| --- | --- | --- |
| [Langfuse](https://langfuse.com/docs/observability/features/observation-types) | Trace agent and tool calls, [compare experiments and assign reviews](https://langfuse.com/docs/evaluation/experiments/compare-experiments) | Replay a redacted failure locally and [follow the numbered events](lineage.md) behind a failed check |
| [Arize Phoenix](https://arize.com/docs/phoenix/learn/build-test-cases) | Turn reviewed traces into test cases and [compare answers and agent steps](https://arize.com/docs/phoenix/learn/compare-experiments) | Check whether each parallel result reached the [right recipient](../integrations/opentelemetry/README.md) |
| [Inspect AI](https://inspect.aisi.org.uk/multi-agent.html) | Run multi-agent tasks with optional [sandboxes](https://inspect.aisi.org.uk/sandboxing.html) and [custom scorers](https://inspect.aisi.org.uk/custom-scorers.html) | Compare [a single agent and a team](value.md) on matched tasks, including reported usage |
| [DeepEval](https://deepeval.com/docs/metrics-tool-correctness) | Match tool names, arguments, outputs or order and [score an entire trajectory](https://deepeval.com/docs/evaluation-trajectory-based-llm-evals) | Check who accepted each ticket and whether permission was checked first, allowing independent lookups in either order |
| [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) | Assert tool sequences, span counts, errors and duration in CI | Check a [separate ledger](lineage.md#separate-a-recorded-error-from-its-effects) for duplicate writes after a timeout |
| [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | Measure context recall, faithfulness and [tool call accuracy or F1](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/agents/) | Use recorded [parent links](lineage.md#read-the-links) to see which retrieval results fed the final step |
| [OpenCompass](https://opencompass.readthedocs.io/en/latest/user_guides/framework_overview.html) | Partition model × dataset runs and [save configurations and predictions](https://opencompass.readthedocs.io/en/latest/get_started/quick_start.html) | Rescore saved replies by question ID on a [fixed sample](model-benchmarks.md) with the same answer key |
| [EvalScope](https://evalscope.readthedocs.io/en/latest/get_started/basic_usage.html) | Run benchmarks and [test latency and throughput at different concurrency levels](https://evalscope.readthedocs.io/en/latest/user_guides/stress_test/quick_start.html) | Compare [answer quality and capture errors](model-evaluation.md#generated-answers) on the same questions for each setting |
| [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) | Match tool calls to a reference trajectory or apply a judge | Specify just the [required order](../benchmarks/tool_handoff/studio_checks.json) between lookups and handoff |
| [OpenAI Evals](https://github.com/openai/evals) | Reuse a benchmark from the open-source registry or define a custom evaluation | Inspect the raw replies behind a change in score on your own tasks |
| [AgentBench](https://github.com/THUDM/AgentBench) | Run interactive benchmark tasks such as DBBench | Check task-specific outcomes in your own environment with a [local Python judge](format.en.md#score-with-a-local-python-function) |

## Measured results

### Can a correct answer hide a bad handoff?

In [120 tasks with LangGraph and CrewAI](../benchmarks/field/README.md), an analyst
passed a draft to a reviewer. We used each task twice per model, once per SDK.
With Qwen3-4B, the analyst gave a wrong answer but the reviewer fixed it and
both strict tool checks passed in **9/120 LangGraph runs and 1/120 CrewAI runs**.
One question appears in both counts. With Qwen3-0.6B the counts were zero.
That model never corrected a readable wrong draft.

AgentEvals checked tool calls. DeepEval also checked the final answer.
Those checks all passed in the ten runs. Studio's optional draft check
points to event 4 while keeping the final pass. When DeepEval and OpenEvals
explicitly checked the draft, all three agreed on all 480 runs.
The benefit here is seeing the mistake next to its correction. For a task
where only the outcome matters, keep the final-answer check.

### Can independent steps run in either order?

**Who accepted ticket T17, and was permission checked first?** A dispatcher can
request Logistics and tell the customer that Logistics took the ticket,
even when the receipt names Refunds.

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
| C05 · Permission checked after transfer | Miss | Match | 1 | 0 | Fail, transfer #4 before permission result #7 |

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

**换模型或增加一个智能体，哪些任务表现变了？** Agent Eval Studio 在同一个本地工作台里分别评测模型回答和智能体行为。用 Python 3.10+ 和标准库就能在源码目录离线复现下面两个例子。

- **看模型答题。** 提供同一份题目、参考答案和各组原始回答。[示例 m12](model-evaluation.md) 要求只答一个字母。两组都选了 `B`，一组多写了一句解释，被判为格式无效。报告把格式无效、答错和采集错误分开统计。
- **看智能体协作。** 提供按序记录的事件和[任务规则](format.md#检查规则)。[三条取件用例](review.md)里，两张回执都写着 `ok`。[`chain` 规则](../agent_eval/handoff.py)按调用编号配对请求与回执，再核对退货单号。HO-01 的第 2、4 个事件单号冲突。HO-02 乱序返回但配对正确，通过。HO-03 的第 5 个事件漏了调用编号，结果为 `unknown`，门禁拦截。

已有测试能回答这些问题时，可以直接沿用。核实写操作时，要独立读取最终状态，仅凭工具请求无法证明数据已写入。用相同输入和规则[比较两次运行](format.md#比较版本)，再从修复、退化的用例打开[对比步骤](assets/traces.jpg)。

### 如何与现有工具配合

表内工具名链接到官方资料。[英文表](#how-the-tools-fit-together)补充了各项功能的出处。最后一列是将数据转为 Studio 格式后可以做的检查。下方[工单实测](#实测范围)涉及的外部工具只有 AgentEvals 和 DeepEval。

| 工具 | 适合用它做什么 | 可在 Studio 中继续核对什么 |
| --- | --- | --- |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments) | 采集智能体和工具调用，比较实验，分派复核任务 | 在本地回放脱敏样本，沿[事件编号](lineage.md#中文指南)查找失败证据 |
| [Arize Phoenix](https://arize.com/docs/phoenix/learn/compare-experiments) | 将复核过的轨迹转成测试用例，对照回答与执行步骤 | [并行返回的结果](../integrations/opentelemetry/README.md#中文指南)是否交给了正确的接收方 |
| [Inspect AI](https://inspect.aisi.org.uk/multi-agent.html) | 运行多智能体任务，可配沙箱和自定义评分函数 | [单体与团队](value.md#中文指南)在相同任务上各修复和退化了哪些用例，用量相差多少 |
| [DeepEval](https://deepeval.com/docs/metrics-tool-correctness) | 核对工具名、参数、输出或顺序，也能评测整条轨迹 | 允许独立查询换序，同时要求先获批再交接，逐笔核实接手方 |
| [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) | 在 CI 中检查工具调用顺序、Span 数量、错误和耗时 | 超时重试后，[独立台账](../examples/retry.md)里有没有重复写入 |
| [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | 评估检索召回、回答忠实度、工具调用准确率或 F1 | 根据[显式关联](lineage.md#中文指南)查看最终步骤接收了哪些检索结果 |
| [OpenCompass](https://opencompass.readthedocs.io/en/latest/user_guides/framework_overview.html) | 按模型与数据集拆分评测任务，保存配置和预测 | 在[固定样本](model-benchmarks.md)上按题号对齐回答，用同一份参考答案重评 |
| [EvalScope](https://evalscope.readthedocs.io/en/latest/user_guides/stress_test/quick_start.html) | 跑基准，测试不同并发下的服务延迟和吞吐量 | 对齐各组题目，比较[答题质量与采集错误](model-evaluation.md#generated-answers) |
| [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) | 按参考轨迹匹配工具调用，或交给模型裁判 | 用[规则](../benchmarks/tool_handoff/studio_checks.json)要求在交接前查完工单和权限 |
| [OpenAI Evals](https://github.com/openai/evals) | 复用开源评测任务或自定义评测 | 在自己的任务上复查哪些原始回答造成分数变化 |
| [AgentBench](https://github.com/THUDM/AgentBench) | 在 DBBench 等交互环境中运行基准任务 | 用[本地 Python 裁判](format.md#扩展评分方法)检查自己的业务环境里任务是否完成 |

### 实测范围

**最后答对了，前面有人传错过答案吗？** [两套框架各跑同样的 120 题](../benchmarks/field/README.md#中文)。用 Qwen3-4B 时，LangGraph 有 9 次、CrewAI 有 1 次，第一位答错，第二位改对，检查工具调用和最终答案都能通过。其中有 1 道题两边都出现过。换成 Qwen3-0.6B 后，两组都是 0 次，因为它一次也没把格式正确的错误答案改对。

Studio 可以保留最终的「通过」，同时标出第 4 步交给复核者的错误答案。让 DeepEval 和 OpenEvals 也去检查这一步，三套工具在全部 480 次运行中的判断都一致。只关心最后答得对不对时，查最终答案就够了。

**工单 T17 最后由谁接手，交接前是否已经获批？** 调度员可能向物流组发起交接，也告诉用户物流组已经接手，回执里写的却是退款组。

- [12 条合成工单](../benchmarks/tool_handoff/README.md)实际运行了 AgentEvals 0.0.9 和 DeepEval 4.3.7 的七种配置。Studio 另有 [12 条手写规则](../benchmarks/tool_handoff/studio_checks.json)。C02 的第 7 条消息显示退款组接手。DeepEval 默认得 1，核对输入输出后得 2/3，低于设定的阈值 1。
- C04 交换两次独立查询，C05 交接后才查权限。使用一条参考轨迹时，AgentEvals 严格模式都不匹配，无序模式都匹配。DeepEval 核对输入输出时两条都得 1，再要求调用序列完全一致时两条都得 0。Studio 要求两项查询均在交接前成功，因而仅通过 C04。C11 只有 Studio 收到采集不完整的标记。
- 另一次复跑把参考轨迹的第 2–3 条和第 4–5 条消息整对换序。两轮按用例 ID 对齐，任一参考匹配就接受。AgentEvals 严格模式和 DeepEval 精确输入输出模式都只改变了 C04 的结论，均通过 C04、拒绝 C05。这是额外组合的判法，未计入原表。
- [648 条合成轨迹](../benchmarks/interleaving/README.md)另测四种本地检查方法。首对匹配加次数检查误放 12/216、误拦 72/216。手写检查和 `chain` 都判对了 432 条可判定轨迹，另有 216 条证据不足。两组样本均无法推算线上错误率或框架排名。
- [Swarm 采集记录](../integrations/swarm/README.md)中，`SWARM-08` 的 `SW-08` 问物流，Qwen3 分给了退款组。交接成功，任务失败。模型负责分流，专员按脚本答复。回放不会重新调用模型。

[上方命令块](#measured-results)依次重算 Studio 并核对已存外部分数、运行四种本地检查。[重跑外部评分包](../benchmarks/tool_handoff/README.md#从源码根目录复验)需要对应环境。

接入时，先去掉敏感信息，再[导入测试记录](format.md#最小输入)。逐笔核对工具返回的结果和请求。涉及写入时，还要看业务系统实际保存了什么。改完 Agent，用相同的输入和规则再跑一次，再[比较两个版本](format.md#比较版本)。例如，`HO-03` 的回执缺少调用编号，系统无法判断它对应哪次请求，结果为 `unknown`，也不会通过发布检查。
