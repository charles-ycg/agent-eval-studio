# Choosing an agent evaluation tool

**Did the receiving team accept the right ticket after permission was granted?**
Use Agent Eval Studio when this question decides whether to ship. Supply the
requests, receipts and your workflow rules. The Python SDK and CLI score each
case. The local workbench shows which events explain a change between versions.

If an existing test already checks this reliably, keep it. Studio is useful
when you want to share the same rules across runs, inspect failures by event
or distinguish a broken handoff from a gap in the recording.

## Where to start

These are workflow suggestions based on each project's documentation.
The last column describes separate checks you can run alongside your current
tools. It assumes you can provide [Studio inputs](format.en.md#import-an-existing-trace).

| Your main question | Start with | When to add Studio |
| --- | --- | --- |
| Did the agent choose the expected tools and arguments? | [DeepEval Tool Correctness](https://deepeval.com/docs/metrics-tool-correctness) compares observed and expected calls, with configurable input, output and order checks. | Two lookups can swap places, but both must succeed before a handoff. |
| Which prompt or provider passes our test cases? | [Promptfoo](https://www.promptfoo.dev/docs/intro/) compares outputs across prompts and providers using declarative tests. | A winning prompt gives the right answer while sending work to the wrong team. |
| Did retrieval find the right evidence and did the answer use it faithfully? | [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) offers context precision, recall, faithfulness and agent metrics. | Check that the next agent received the document ID the retriever returned. |
| How do we run custom tasks with tools in an isolated environment? | [Inspect AI](https://inspect.aisi.org.uk/) combines datasets, agents and scorers with optional [sandboxes](https://inspect.aisi.org.uk/sandboxing.html). | Review recorded calls against the same handoff rules across environments. |
| How does a model handle established interactive tasks? | [AgentBench](https://github.com/THUDM/AgentBench) provides benchmark environments including databases and operating systems. | Test the shortlisted model separately on your application's approval rules. |
| Can we reuse an existing evaluation from a registry? | [OpenAI Evals](https://github.com/openai/evals) provides an open-source registry and templates. The hosted service has a separate [migration guide](https://developers.openai.com/api/docs/guides/evals). | Keep the benchmark score and check your own recorded workflow before release. |
| Which production incidents belong in our regression set? | [Langfuse](https://langfuse.com/docs/observability/overview) captures traces and supports shared [experiment datasets](https://langfuse.com/docs/evaluation/experiments/datasets). | Turn a redacted incident into a local test with explicit receipt checks. |
| Where did a run go wrong across model and tool spans? | [Arize Phoenix](https://arize.com/docs/phoenix) supports OpenInference tracing, human annotations and experiments. | Check whether parallel calls kept their own ticket IDs when receipts arrived out of order. |

## What the experiments show

**[12 synthetic tickets](../benchmarks/tool_handoff/README.en.md).** In C04,
two independent lookups swapped order. In C05, the agent checked permission
after transferring the ticket. [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals)
0.0.9 strict matching rejected both and unordered matching accepted both.
DeepEval 4.3.7 scored both 1.0 with input and output checks, and both 0.0
with exact sequence matching. Studio passed C04 and failed C05 because
[the written rules](../benchmarks/tool_handoff/studio_checks.json) specify
which order matters. Different references or custom checks can change these
results. [See all seven external configurations](../benchmarks/tool_handoff/table.md).

**[648 synthetic traces](../benchmarks/interleaving/README.md).** This separate
experiment compares four local checkers. Checking the first pair and counting
calls accepted 12 of 216 broken traces and rejected 72 of 216 valid ones.
Both a handwritten checker and Studio's `chain` rule matched all 432 known
labels and returned `unknown` for the other 216. These fixtures measure
specific checker behaviors. They cannot predict production error rates.

Replay from the source root with Python 3.10 or later. The first command
rescores Studio and validates [saved external scores](../benchmarks/tool_handoff/external.json).
The second runs all four local checkers.

```sh
python3 -B -m benchmarks.tool_handoff.run
python3 -B -m benchmarks.interleaving.run
```

## Try one case from your stack

1. Map a redacted trace to [native events](format.en.md#import-an-existing-trace). Preserve event order, roles, call IDs and ticket IDs. Mark partial capture with `"complete": false`. For writes, record an independent state observation.
2. Check each request against its receipt. Count the expected targets too. A missing request and its missing receipt can disappear together. See [parallel pickups](../integrations/langgraph/parallel/README.md).
3. Record a fresh run after the change. Keep inputs, case IDs and checks fixed. [Compare the runs](format.en.md#compare-and-analyze-runs) and inspect any `unknown` before release. Rescoring old events only tests the checks.

## 中文要点

选模型、调提示词、分析检索质量或排查线上调用时，可以继续用现有工具。若上线前要确认“审批是否早于交接、回执是否对应原工单”，把脱敏记录转为 [Studio 输入](format.md)，保留调用 ID、工单号和事件顺序。写操作另采集业务终态。

12 条合成工单说明哪些步骤允许换序。648 条合成轨迹说明为什么要逐笔匹配回执，手写检查器和 `chain` 在这批样本上结果一致。修改 Agent 后要重新采集轨迹，证据不足的 `unknown` 也会阻止门禁通过。
