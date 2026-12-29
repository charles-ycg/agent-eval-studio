# Evaluation architecture · 四层评测架构

[中文导读](#中文导读) · [SDK and HTTP](reference.md) · [Trace format](format.en.md) · [Metrics](metrics.en.md) · [Contributing](../CONTRIBUTING.md)

Choose the smallest experiment that answers your question. Each layer works on its own. For example, a team can route a correct model answer to the wrong recipient. A successful tool receipt can also hide a duplicate write. A model answer, a team message and an independent state snapshot answer three different questions.

![Four evaluation layers and shared Python components](assets/architecture-en.svg)

## Try each layer

Run these commands from the source root with Python 3.10+. The examples use saved replies or synthetic events and make no network calls. You can also [open Evaluations](http://127.0.0.1:8765/?view=evaluations&lang=en) after [starting the workbench](workbench.md).

| Layer | Input and checks | What to look for |
| --- | --- | --- |
| **Model** | [Fixed questions](model-benchmarks.md), reference answers and predictions. Check knowledge, reasoning and [code comprehension](../examples/datasets/README.md) with explicit answer rules. Repeated trials show how often an answer stays correct. | On `m12`, a reply starting with the right letter fails the format rule. Inspect the raw reply before inferring a knowledge gap. Code questions here don't execute generated programs. |
| **Agent** | [One conversation](../examples/messages.json), tool arguments and results. Check required step dependencies, allowed actions and the final outcome against recorded evidence. | `CHAT-01` passes because the agent looked up the requested version, waited for the result and reported a failed build without starting another one. [D02](../benchmarks/dimensions/README.md) tests whether packaging waited for tests. |
| **Multi-agent** | [Single, serial and parallel runs](../benchmarks/team_model/README.md). Match senders to receivers, check handoffs and follow explicitly annotated errors and recoveries. | Compare `single` with `parallel`. The team gains `CODE-2`, loses `NOTE-1` and uses 1,938 more input tokens. Equal totals hide the trade. |
| **Production** | [Redacted task traces](format.en.md#import-an-existing-trace), a reference version, a candidate and independently observed final state. Replay checks offline. | In the simulated `HO-04`, both receipts show success. The ledger at event #7 records a duplicate booking. The gate blocks the release. |

```sh
python3 -m agent_eval model score --summary
python3 -m agent_eval score examples/messages.json --summary
python3 -m agent_eval analyze --example team --baseline single --candidate parallel
# The simulated candidate fails its gate. The last command exits with code 1.
python3 -m agent_eval score --example handoff --summary --gate
```

The summaries show totals. To inspect individual records, open [model answers](http://127.0.0.1:8765/models?lang=en), [five single-agent tool tasks](http://127.0.0.1:8765/?example=tools&lang=en) or the [team matrix](http://127.0.0.1:8765/?example=team&lang=en). The tool traces come from `score --example demo`. The CLI sample `CHAT-01` illustrates the separate messages format.

## Production evaluation

1. **Prepare the record.** Select authorized tasks, remove secrets and identifying content before import, and [preserve relationships with consistent aliases](../examples/safe-trace.md). Keep a representative sample separate from incidents selected for regression. Track which population each rate describes.
2. **Define success.** Include user intent, calls, receipts and a trusted observation of the outcome. For a booking, check that the ledger contains exactly one write per requested item. Require the state check even if the answer says “done”. Mark interrupted captures `complete=false`. A missing outcome cannot establish success.
3. **Compare versions.** Capture the same tasks from the same starting state on each version in a controlled environment. In Evaluations, import [Studio JSON](format.en.md), inspect regressions and save selected failures across variants. Replaying the record rechecks the evidence without sending traffic or executing the tools. A fix in the agent requires fresh captures.
4. **Decide.** Run `python3 -m agent_eval compare FILE --gate` on the raw trace input. For multiple versions the first is the reference. Every remaining version must pass every case. A single version is its own candidate. Exit `0` means pass, `1` means blocked (including `unknown`), and `2` signals an input or command error. A completed job can have a blocked gate.
5. **Measure business outcomes.** [Cost per success](value.md) divides total recorded spend including failures by passes, with complete costs and at least one pass. Link external business outcomes separately to assess revenue or avoided losses.

## Shared Python engine

The [SDK and CLI](reference.md) and [local HTTP server](../agent_eval/web.py) use the same Python scoring functions. The browser displays results and requests comparisons. The four layers share the following path for task verdicts.

![Raw inputs enter the scorer. Full trace reports can reuse recorded verdicts.](assets/runtime-en.svg)

| Stage | Component | Contract |
| --- | --- | --- |
| Capture or import | [Runner](../agent_eval/runner.py), [models](../agent_eval/model_capture.py), [adapters](../agent_eval/adapters/__init__.py) | Keep observed actions and results separate from expectations. Record missing observations explicitly. |
| Normalize and align | [`prepare`](../agent_eval/reporting.py), [`align`](../agent_eval/alignment.py) | Match case, scenario, trial, group, user turns and effective checks. Reject incompatible comparisons before judging. |
| Score and explain | [Rules](../agent_eval/rules.py), [handoffs](../agent_eval/chain.py), [event links](../agent_eval/lineage.py) | Return check-level verdicts and event numbers. A graph edge alone cannot prove an error propagated. |
| Compare and review | [`experiment`](../agent_eval/reporting.py), [statistics](../agent_eval/analysis.py), [team value](../agent_eval/value.py) | Keep fixes, regressions and inconclusive pairs separate. Compare each usage field on tasks measured on both sides. |
| Keep or export | [SQLite](../agent_eval/store.py), [raw inputs and reports](sharing.md) | Recompute from input. Reopen a report to inspect its original verdicts. Only saved datasets and tasks enter the workbench database. |

For [model evaluation](model-evaluation.md), each case pairs a question with the model’s answer or option scores. The [compiler](../agent_eval/model_eval.py) aligns question IDs and trials before scoring. The model view reads raw inputs in memory. [Next-token prediction](../agent_eval/likelihood.py) is scored separately on the original text and does not affect the task pass rate.

## What runs again

| Change | Input to keep | Entry point |
| --- | --- | --- |
| Agent, model, prompt or tool | Scenarios and controlled initial state | Capture new events with [a runner](../agent_eval/runner.py), [a model endpoint](../agent_eval/record.py) or [a framework exporter](../integrations) |
| Checks or judge | Original evaluation input with traces | Update the checks across all variants and call [`report` or `experiment`](../agent_eval/reporting.py) |
| Reference, breakdown or evidence to inspect | Full scored reports | [`compare_reports`](../agent_eval/reporting.py), [`analyze`](../agent_eval/analysis.py), [`team_value`](../agent_eval/value.py) or [`lineage`](../agent_eval/lineage.py) reuse verdicts |

**Comparing reports.** [Run history → Compare runs](reference.md#compare-saved-runs) reads two completed reports and aligns the selected variants without making new model calls. The SDK’s `compare_reports` checks the selected verdicts, scores, evidence references and event links. Use `review_report` on a full file to also check its existing summaries and embedded reference. These checks establish internal consistency. Verify the producer and the rules separately.

跨任务对比读取已完成任务的判定，检查用例是否可以配对。`compare_reports` 核对选中结果的判定、分数、证据编号和事件关联。复核整份文件时使用 `review_report`，同时检查原汇总与内嵌对照组。仍需单独核实数据来源和原评分规则。

A dataset keeps the inputs needed for rescoring. A report preserves the decisions already made. This separation also appears in [Inspect’s scoring workflow](https://inspect.aisi.org.uk/scoring-workflow.html). Editing a recorded answer can test a new rule. Verifying an agent fix requires a new capture.

## Capture and network boundaries

- **Python agents.** [`run_matrix`](../agent_eval/experiments.py) enumerates model, prompt and version labels. Your factory selects the actual implementation. `run_cases` creates one session per case and trial and passes user turns to the adapter. `session.emit` records observations. `session.call` consumes scripted fixtures. An exception preserves earlier events, records its type and sets `complete=false`. The caller isolates external state and side effects.
- **Text models.** [`chat`](../agent_eval/models.py) makes one non-streaming POST. [`record`](../agent_eval/record.py) validates text scenarios before sending turns, includes prior conversation within that trial and keeps checks local. Protocols are `openai`, `responses`, `anthropic` and `gemini`. HTTP is limited to loopback. Other destinations require HTTPS. The client neither retries nor follows redirects. A local server can still forward data. Review the [endpoint and data policy](providers.md) before opting in.
- **Question sets.** [`model run`](model-evaluation.md#one-request) selects questions before checking the request budget, including repeats and optional retries. The [CLI comparison](cli-compare.md) previews a plan locally. With `--execute` it runs an external CLI and saves the answers in the same replay format.
- **Playground.** [`serve --playground`](playground.md) fixes the endpoint, protocol, model and optional key at startup. A confirmed request uses the shared text client. Playground sends one turn at a time, with no automatic retries or history writes. Replaying reports and comparing saved runs remain offline.
- **Frameworks.** Export native `events` for explicit roles, receipts and state snapshots. [Decoders](../agent_eval/adapters/__init__.py) also accept one of `messages`, `langgraph`, `agentscope` or `spring_ai` per case. [OpenAI Agents SDK](../integrations/openai_agents/README.md), [AutoGen](../integrations/autogen/README.md) and [CrewAI](../integrations/crewai/README.md) run specific workflows with scripted or replay clients and export `events`. Only regeneration needs their SDKs. [Swarm](../integrations/swarm/README.md) uses local inference for routing and scripted specialists.
- **Semantic checks.** The optional [HTTPS judge](../agent_eval/judge.py) is separate from model capture. CLI `score` and `compare` require explicit `--judge` to send the title, rubric and all normalized events for each `judge` check on a complete, nonempty trace, including the baseline. A disabled judge or an invalid verdict yields `unknown` for that check. Invalid `--judge` settings stop the CLI before scoring. Custom Python callbacks control their own I/O. Neither the workbench nor CLI `analyze` contacts a judge. [Data handling](../SECURITY.md)

**Two ways to run a team.** The [bundled recording](../benchmarks/team_model/README.md) selects labels from local model scores and batches two readers in one MLX forward pass. The [HTTP example](team-api.md) generates text with a separate `chat` call per role, using two client threads for the readers. It stores suggestions in statement order. Request overlap alone cannot establish server-side concurrency. The model experiments used local inference. Hosted endpoints remain unverified.

## From checks to evidence

[`prepare`](../agent_eval/reporting.py) validates every configuration before any judge call. [Alignment](../agent_eval/alignment.py) matches case IDs, groups, scenario IDs, trials and effective checks. Complete runs must agree on the ordered user events’ `turn` and `data`. Judge checks also require the same title. An interrupted trace may omit inputs, though conflicting observations can still block alignment. Compare the planned task list separately to catch shared omissions.

[`evaluate`](../agent_eval/rules.py) returns the status, diagnostic score and individual checks for one case. Reports additionally attach normalized events, completeness, available usage and a [link graph](lineage.md) on each side. References start at 1 per side.

```python
from agent_eval import load_example, report

rows = report(load_example("handoff", lang="en"), lang="en")["rows"]
run = next(row["candidate"] for row in rows if row["id"] == "HO-01")
assert run["status"] == "fail" and run["score"] == 90.91
assert run["lineage"]["failure_evidence"] == [2, 4]
assert [run["events"][n - 1]["data"]["order_id"] for n in (2, 4)] == ["R-17", "R-42"]
```

The [pickup example](../agent_eval/handoff.py) separates three questions.

| Question | Evidence | Counterexample |
| --- | --- | --- |
| Which events are linked? | `lineage` links compatible same-turn requests and receipts by unique `data.call_id` and name. | HO-02 allows #3 → #4 before #2 → #5. HO-03 lacks the ID at #5. The graph records a gap and the binding check is `unknown`. |
| Was the handoff correct? | [`chain`](../agent_eval/chain.py) checks order per key, roles, status and shared business fields. Separate counts protect against an entire missing pair. | HO-01 links #2 → #4 by `p1`, yet the order IDs disagree. Ten of eleven checks pass. The required binding check blocks release. |
| Did the operation succeed? | Check an independent receipt or final state after the operation. | HO-04 has successful receipts. The simulated ledger at #7 shows a duplicate booking and triggers `critical`. |

For a fork and join, record top-level `parents` pointing to earlier events in the same turn. In [NOTE-1](../benchmarks/team_model/README.md), readers #2 and #3 each depend on #1. Editor #4 receives both correct suggestions but answers incorrectly. Its failed check cites #4. No edge connects the readers.

**Reading the graph.** `first_failure` is the earliest event cited by a failed check. `downstream` identifies other reachable events, excluding recovery edges. Only explicit, valid `propagated_from` and `recovered_from` annotations record propagation and recovery. Graph issues leave verdicts unchanged. Testing [whether a step caused the failure](https://arxiv.org/html/2505.00212v3#S2) requires an intervention and a new outcome check.

## Compare the same tasks

`experiment` scores each configuration once. The original gate requires all cases to pass in the sole run or in every run after the first. A critical violation overrides incomplete evidence. An incomplete run otherwise remains `unknown` and blocks its gate. Switching references changes the view. `compare_reports` rechecks alignment of the two reports’ candidate sides. After loading an aligned experiment, the browser can switch references using just `id`, `status` and `complete` at `/api/compare`. This endpoint cannot verify original turns or rules.

```sh
python3 -B -m agent_eval analyze --example team --baseline single --candidate parallel
```

CLI `analyze FILE` scores inputs offline. `analyze --report FILE` and the [read-only workbench](sharing.md#review-saved-judgments) validate full reports with `review_report`. Both use recorded verdicts, as does SDK `analyze(report)`. The CLI adds [`team_value`](value.md) for a pair. Each usage field compares only rows measured on both sides, including failures. Overall pass rates count all executions. Paired changes exclude incomplete or unknown cases.

In this [local Qwen3 study](../benchmarks/team_model/README.md), both groups passed 2/12. The team gained CODE-2, lost NOTE-1 and used 1,938 more input tokens. The study recorded neither elapsed time nor cost. To evaluate [quality alongside cost](https://arxiv.org/html/2407.01502v1#S2), control the model, tools, retries, budget and initial state. These 12 synthetic tasks cannot establish a general ranking.

## Storage and extension points

The [workbench](../agent_eval/web.py) serves plain JavaScript on `127.0.0.1` by default. Model calls are disabled unless explicitly enabled on the host. Keep host publishing on loopback in [containers](container.md). A preview runs synchronously without persistence. Saving creates a [SQLite revision](../agent_eval/store.py) in plaintext. One process owns the database and one worker handles queued tasks. Cancellation discards late results. Opening a completed task retrieves the stored report. Rerunning uses the same revision with the current scorer.

[Prompt versions](prompt-library.md) live in this browser’s local storage for the workbench origin. [Review drafts](annotation.md) stay in page memory until exported. Neither uses the history database.

Startup files, ordinary POST bodies and compact saved inputs each have a 2 MiB limit. Playground requests have a 96 KiB limit. Use the CLI for larger datasets that fit in memory. Full exports repeat baseline evidence. Review [aggregate exports](sharing.md) before sharing.

| Contribution | Start here | Regression checks |
| --- | --- | --- |
| Add a framework | Export observed events in [integrations](../integrations). Add a [decoder](../agent_eval/adapters/__init__.py) only for a distinct input format. | [Parallel calls](../tests/test_parallel.py) · [Receiver input](../tests/test_autogen.py) |
| Add a public benchmark | Pin the upstream size, revision and digest in [the catalog](../agent_eval/public_benchmarks.py). Verify the complete file, convert the documented split to [question records](../agent_eval/model_data.py) and keep licensing details with the sample. | [Source import](../tests/test_public_benchmarks.py) · [Scoring](../tests/test_model_eval.py) |
| Add a transport | Keep model requests in [models](../agent_eval/models.py) separate from [capture](../agent_eval/record.py) and [judging](../agent_eval/judge.py). | [Protocols](../tests/test_models.py) · [Partial trials](../tests/test_record.py) |
| Add a check | Compose [existing checks](format.en.md) first. Change validation and scoring together in [rules](../agent_eval/rules.py). Preserve missing fields in [selectors](../agent_eval/selectors.py). | [Rules](../tests/test_rules.py) · [Handoffs](../tests/test_chain.py) |
| Extend review or statistics | Keep [links](../agent_eval/lineage.py), [outcomes](../agent_eval/analysis.py) and [paired usage](../agent_eval/value.py) separate. | [Replay](../tests/replay.test.cjs) · [Alignment](../tests/test_compare_reports.py) · [Costs](../tests/test_value.py) |

## 中文导读

四层分别回答四个问题。模型可以答对，Agent 却调用了错误的工具。每个角色都可能完成自己的步骤，团队却把结果交错了人。即使工具回执都成功，真实业务也可能发生重复写入。选定要验证的结果，就能直接从这一层开始。

![四层评测能力与共享评分引擎](assets/architecture-zh.svg)

| 评测层 | 需要什么证据 | 如何验证 |
| --- | --- | --- |
| **基模评测** | [固定题集](model-benchmarks.md)、参考答案、原始作答。覆盖知识、推理和[代码阅读](../examples/datasets/README.md)等任务。重复试验可看至少答对一次和每次都答对的题数。 | `m12` 只允许回答一个字母。答对字母又加解释会判为格式无效。开发题核对答案，不执行生成的代码。 |
| **单智能体评测** | [对话与工具记录](../examples/messages.json)、步骤依赖、权限约束、环境终态。 | `CHAT-01` 查对了版本，收到回执后如实报告构建失败，且没有擅自重跑，因此任务通过。另见[先测试再打包的 D02 反例](../benchmarks/dimensions/README.md#中文指南)。 |
| **多智能体评测** | [单体、串行和并行轨迹](../benchmarks/team_model/README.md)。核对分工、消息内容和接收人，按显式标注追踪错误传播与恢复。 | 并行组修复 `CODE-2`，却在 `NOTE-1` 退化，多用 1,938 个输入词元。两个版本的通过总数相同。 |
| **生产评测** | 脱敏的真实任务、两个版本的执行记录、独立业务终态。 | 模拟样例 `HO-04` 的两笔请求都收到成功回执，但第 7 步的台账出现重复预约。严重违规会拦截发布。 |

用 Python 3.10+ 在源码根目录依次运行，或[启动工作台](workbench.md)后打开[评测中心](http://127.0.0.1:8765/?view=evaluations)。四条命令都离线运行，使用已保存的回答或模拟事件。

```sh
python3 -m agent_eval model score --summary
python3 -m agent_eval score examples/messages.json --summary
python3 -m agent_eval analyze --example team --baseline single --candidate parallel
# 模拟候选版本未通过门禁，最后一条命令预期返回 1
python3 -m agent_eval score --example handoff --summary --gate
```

汇总适合核对数字。要看题号和原始证据，打开[基模答卷](http://127.0.0.1:8765/models)、[五个单智能体工具任务](http://127.0.0.1:8765/?example=tools)或[团队矩阵](http://127.0.0.1:8765/?example=team)。五个工具任务来自 `score --example demo`，上面的 `CHAT-01` 另演示如何导入消息格式。

## 生产评测

1. **准备样本。** 只使用有权处理的记录。导入前移除密钥和身份信息，用[一致的别名](../examples/safe-trace.md)保留调用与业务对象的对应关系。线上随机抽样与专门收集的失败案例分开统计，后者只能说明已知问题是否复发。
2. **定义业务结果。** 同时保留用户目标、调用、回执与独立终态。预约场景要从台账确认每个指定对象只写入一次。将终态设为必检项，采集中断时标记 `complete=false`。只有成功文案无法证明履约。
3. **离线对比。** 在受控环境从相同初态采集两版轨迹，按[输入格式](format.md)整理后，在「评测中心 → 生产评测」导入。筛选退化并跨版本保存失败用例。回放只复核已有证据，不会接管线上流量或再次执行工具。验证程序修复时要重新采集。
4. **决定是否放行。** 对原始轨迹文件执行 `python3 -m agent_eval compare FILE --gate`。多版本以首组为对照，其余组都要逐条通过。单组时检查自身。通过返回 `0`，有阻断项（含 `unknown`）返回 `1`，输入或命令无效返回 `2`。任务执行完成仍可能未通过门禁。
5. **核算业务结果。** [每次成功成本](value.md#中文指南)按全部费用（含失败开销）除以通过数计算，需要费用完整且至少成功一次。判断营收或降损还要关联外部业务数据。

## 共享评分引擎

[Python SDK 与 CLI](reference.md) 和[本地 HTTP 服务](../agent_eval/web.py)复用同一套判分函数。原生 JavaScript 工作台负责选择实验、对照结果和追踪证据。

![原始输入走评分路径，完整轨迹报告可沿用已有判定进行复核和对比](assets/runtime-zh.svg)

| 环节 | 代码入口 | 数据如何流转 |
| --- | --- | --- |
| 采集与导入 | [执行器](../agent_eval/runner.py) · [模型采集](../agent_eval/model_capture.py) · [轨迹适配器](../agent_eval/adapters/__init__.py) | 将观测到的动作和结果与预期规则分开保存，标记不完整的记录。 |
| 规范与对齐 | [`prepare`](../agent_eval/reporting.py) · [`align`](../agent_eval/alignment.py) | 核对用例、原场景、试次、分组、用户输入和检查规则。条件不匹配时在判分前停止比较。 |
| 判分与解释 | [规则](../agent_eval/rules.py) · [交接约束](../agent_eval/chain.py) · [事件关联](../agent_eval/lineage.py) | 保留每个检查项的判定和证据编号。仅凭有连线不能推断错误传播。 |
| 对比与分析 | [实验](../agent_eval/reporting.py) · [统计](../agent_eval/analysis.py) · [团队收益](../agent_eval/value.py) | 分列修复、退化与无法比较的用例。每项用量只比较两边都有记录的样本。 |
| 保存与导出 | [SQLite](../agent_eval/store.py) · [输入与报告](sharing.md) | 已保存的轨迹数据集版本与任务进入数据库。用原始输入重评，用报告复核当时的判定。 |

直接测模型时，先[准备固定题集](model-benchmarks.md)。可以用接口采集回答，也可以导入已有的回答或选项得分。工作台按题号和作答轮次对齐每道题的记录，在内存中重新评分。[预测下文](model-evaluation.md#perplexity)单独统计模型给原文中各片段（token）的分数，不计入任务通过率。

默认工作台不会请求模型。仅在可信宿主机用 [`serve --playground`](playground.md) 开启单轮调试，模型与地址由服务启动配置决定，每次发送需确认，正文上限 96 KiB。调试不写历史。提示词版本保存在浏览器中，人工标注草稿保留在当前页面内存，二者都独立于任务数据库。

1. **采集**　[接入已有框架](../项目总览.md#轨迹接入)时保留调用编号、实际接收方和业务对象。要获取新答复，用[文本模型录制](../项目总览.md#录制模型答复)或[团队 API 示例](team-api.md)。内置远程裁判需单独启用，会发送标题、评判标准和整条轨迹。
2. **重评**　[保存数据集版本](../项目总览.md#数据集和任务)后可离线复算。改规则时统一各组检查项，改程序时重新采集。查看历史报告会保留当时的判定。
3. **定位**　从 [HO-01](../项目总览.md#先看回执串单) 的 #2 与 #4 核对订单号。再看 [NOTE-1](../项目总览.md#单体与团队) 两条分支怎样汇合。图中连线只表示有记录可查，因果归因还需控制变量重跑并核验终态。
4. **验收**　[按同题切换对照](../项目总览.md#对照已评分的两组结果)时检查修复和退化，再看[双方都有记录的用量](value.md#中文指南)。切换对照不改原始门禁。上表按扩展目标列出对应实现与回归测试。
