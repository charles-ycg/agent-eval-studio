# Multi-agent evaluation architecture · 多智能体评测架构

[中文导读](#中文导读) · [SDK and HTTP](reference.md) · [Trace format](format.en.md) · [Metrics](metrics.en.md) · [Contributing](../CONTRIBUTING.md)

The Python SDK, CLI and local workbench share one scoring engine. Supply tasks, observed events and checks. It returns verdicts with event numbers, a release gate and changes against a reference. Python 3.10+ and the standard library suffice for replay.

For [direct model evaluation](model-evaluation.md), each generated reply or label score vector becomes a two-event case. The [compiler](../agent_eval/model_eval.py) aligns question IDs and trials before scoring. The model view reads raw inputs in memory. [Reference-text loss](../agent_eval/likelihood.py) has a separate token denominator and never enters the task pass rate.

## What runs again

| Change | Input to keep | Entry point |
| --- | --- | --- |
| Agent, model, prompt or tool | Scenarios and controlled initial state | Capture new events with [a runner](../agent_eval/runner.py), [a model endpoint](../agent_eval/record.py) or [a framework exporter](../integrations) |
| Checks or judge | Original evaluation input with traces | Update the checks across all variants and call [`report` or `experiment`](../agent_eval/reporting.py) |
| Reference, breakdown or evidence to inspect | Full scored reports | [`compare_reports`](../agent_eval/reporting.py), [`analyze`](../agent_eval/analysis.py), [`team_value`](../agent_eval/value.py) or [`lineage`](../agent_eval/lineage.py) reuse verdicts |

```text
scenarios → capture ─┐
existing traces ─────┴→ dataset ─┬→ preview
                                 └→ saved revision → task

preview or task → normalize → align → score → report
report ─┬→ original gate
        ├→ compare and analyze
        └→ inspect cited events
```

**Comparing reports.** [History → Compare runs](reference.md#compare-saved-runs) reads two completed reports and aligns the selected variants without making new model calls. The SDK’s `compare_reports` checks the selected verdicts, scores, evidence references and event links. Use `review_report` on a full file to also check its existing summaries and embedded reference. These checks establish internal consistency. Verify the producer and the rules separately.

跨任务对比读取已完成任务的判定，检查用例是否可以配对。`compare_reports` 核对选中结果的判定、分数、证据编号和事件关联。复核整份文件时使用 `review_report`，同时检查原汇总与内嵌对照组。仍需单独核实数据来源和原评分规则。

A dataset keeps the inputs needed for rescoring. A report preserves the decisions already made. This separation also appears in [Inspect’s scoring workflow](https://inspect.aisi.org.uk/scoring-workflow.html). Editing a recorded answer can test a new rule. Verifying an agent fix requires a new capture.

## Capture and network boundaries

- **Python agents.** [`run_matrix`](../agent_eval/experiments.py) enumerates model, prompt and version labels. Your factory selects the actual implementation. `run_cases` creates one session per case and trial and passes user turns to the adapter. `session.emit` records observations. `session.call` consumes scripted fixtures. An exception preserves earlier events, records its type and sets `complete=false`. The caller isolates external state and side effects.
- **Text models.** [`chat`](../agent_eval/models.py) makes one non-streaming POST. [`record`](../agent_eval/record.py) validates text scenarios before sending turns, includes prior conversation within that trial and keeps checks local. Protocols are `openai`, `responses`, `anthropic` and `gemini`. HTTP is limited to loopback. Other destinations require HTTPS. The client neither retries nor follows redirects. A local server can still forward data. Review the [endpoint and data policy](providers.md) before opting in.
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

The [workbench](../agent_eval/web.py) serves plain JavaScript on `127.0.0.1` by default and exposes no model capture endpoint. Keep host publishing on loopback in [containers](container.md). A preview runs synchronously without persistence. Saving creates a [SQLite revision](../agent_eval/store.py) in plaintext. One process owns the database and one worker handles queued tasks. Cancellation discards late results. Opening a completed task retrieves the stored report. Rerunning uses the same revision with the current scorer.

Startup files, POST bodies and compact saved inputs each have a 2 MiB limit. Use the CLI for larger datasets that fit in memory. Full exports repeat baseline evidence. Review [aggregate exports](sharing.md) before sharing.

| Contribution | Start here | Regression checks |
| --- | --- | --- |
| Add a framework | Export observed events in [integrations](../integrations). Add a [decoder](../agent_eval/adapters/__init__.py) only for a distinct input format. | [Parallel calls](../tests/test_parallel.py) · [Receiver input](../tests/test_autogen.py) |
| Add a public benchmark | Pin the upstream size, revision and digest in [the catalog](../agent_eval/public_benchmarks.py). Verify the complete file, convert the documented split to [question records](../agent_eval/model_data.py) and keep licensing details with the sample. | [Source import](../tests/test_public_benchmarks.py) · [Scoring](../tests/test_model_eval.py) |
| Add a transport | Keep model requests in [models](../agent_eval/models.py) separate from [capture](../agent_eval/record.py) and [judging](../agent_eval/judge.py). | [Protocols](../tests/test_models.py) · [Partial trials](../tests/test_record.py) |
| Add a check | Compose [existing checks](format.en.md) first. Change validation and scoring together in [rules](../agent_eval/rules.py). Preserve missing fields in [selectors](../agent_eval/selectors.py). | [Rules](../tests/test_rules.py) · [Handoffs](../tests/test_chain.py) |
| Extend review or statistics | Keep [links](../agent_eval/lineage.py), [outcomes](../agent_eval/analysis.py) and [paired usage](../agent_eval/value.py) separate. | [Replay](../tests/replay.test.cjs) · [Alignment](../tests/test_compare_reports.py) · [Costs](../tests/test_value.py) |

## 中文导读

直接测模型时，先[准备固定题集](model-benchmarks.md)，再用接口采集或导入回答。每次答题转换为一条含提问和答复的轨迹，按题号、试次对齐后复用现有评分规则。工作台在内存中重评。[原文困惑度](model-evaluation.md#perplexity)单独按词元统计，不计入任务通过率。

1. **采集**　[接入已有框架](../项目总览.md#轨迹接入)时保留调用编号、实际接收方和业务对象。要获取新答复，用[文本模型录制](../项目总览.md#录制模型答复)或[团队 API 示例](team-api.md)。内置远程裁判需单独启用，会发送标题、评判标准和整条轨迹。
2. **重评**　[保存数据集版本](../项目总览.md#数据集和任务)后可离线复算。改规则时统一各组检查项，改程序时重新采集。查看历史报告会保留当时的判定。
3. **定位**　从 [HO-01](../项目总览.md#先看回执串单) 的 #2 与 #4 核对订单号。再看 [NOTE-1](../项目总览.md#单体与团队) 两条分支怎样汇合。图中连线只表示有记录可查，因果归因还需控制变量重跑并核验终态。
4. **验收**　[按同题切换对照](../项目总览.md#对照已评分的两组结果)时检查修复和退化，再看[双方都有记录的用量](value.md#中文指南)。切换对照不改原始门禁。上表按扩展目标列出对应实现与回归测试。
