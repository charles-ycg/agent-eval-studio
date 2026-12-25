# Is the team worth the extra cost?

[中文指南](#中文指南) · [Metrics](metrics.en.md) · [SDK](format.en.md)

Put the single agent in `baseline` and the team in `candidate`. [`team_value`](../agent_eval/value.py) shows how many more tasks passed, what regressed and how much each side spent on the same tasks. It accepts an existing paired `report(...)` or `compare_reports(...)` result. It never calls a model, runs a judge or changes the release gate.

## Replay a single agent and a team

**The parallel team spent 1,938 more input tokens for the same 2/12 passes.** Replay the [local Qwen3 experiment](../benchmarks/team_model/README.md) offline with Python 3.10+ from source or an installed copy. Select `parallel` explicitly. The last configuration uses reversed answer options.

```sh
python3 -B -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
```

Read `team_value` in the JSON output or use the SDK. The first three configurations share the original answer order.

```python
from agent_eval import compare_reports, experiment, load_example, team_value

single, serial, parallel = experiment(load_example("team"))["reports"][:3]
value = team_value(compare_reports(single, parallel))
print(value["paired"]["gained"], value["paired"]["lost"])  # 1 1
print(value["usage"]["input_tokens"]["delta"], value["usage"]["model_calls"]["delta"])  # 1938 24
```

| Across the same 12 tasks | Single | Parallel | Change |
| --- | ---: | ---: | ---: |
| Passed | 2 | 2 | 0 |
| Input tokens | 1,199 | 3,137 | +1,938 |
| Output tokens | 12 | 36 | +24 |
| Model requests | 12 | 36 | +24 |

The team fixed `CODE-2` and lost `NOTE-1`. In `NOTE-1`, both readers correctly chose N. The editor received both suggestions and selected A, meaning both statements were true. The single agent selected the correct D. Parallel readers shared a batch, so 36 requests took 24 forward passes. Neither elapsed time nor cost was recorded.

The serial team passed 3/12 by always answering D. The six configurations reuse the same 12 synthetic tasks. Delegation, context and compute change together. The SDK cannot infer the architecture or isolate a cause. For a controlled comparison, match the model, tools, total budget, retries and initial state. [Kim et al.](https://arxiv.org/html/2512.08296v1#S4.SS4) describe matching token budgets and tool access.

For a tool example, the [parallel planner](../benchmarks/coordination/README.md) makes 14 extra catalog reads while matching the single planner's 8/8 passes. [A counterexample](../tests/test_value.py) changes only the final stock observation on `KIT-3A`. The team loses one pass despite a successful reply.

## Read the comparison

All differences use **candidate minus baseline**. The following definitions are specific to Studio. Keeping cost and success side by side follows [AI Agents That Matter](https://arxiv.org/html/2407.01502v1#S2.SS2).

| Result | Interpretation |
| --- | --- |
| `total`, `delta`, `delta_pp` | Each received execution pair counts once. Subtract the two `passed` counts, then multiply by 100 and divide by `total` for percentage points. Unknowns stay in the denominator. |
| `baseline`, `candidate` | Each counts `passed`, `critical`, `unknown`, `incomplete` and `covered`. An incomplete trace can be unknown or already show a critical failure. Coverage requires a complete trace and a verdict on every check, even optional ones. A known failure can still have unresolved checks. |
| `paired` | Exclude a pair once as `inconclusive` if either trace is incomplete or either case is unknown. Among `comparable` pairs, `delta = gained − lost` counts passes gained minus passes lost. `delta_pp = 100 × delta / comparable`, or `null` with no comparable pairs. `regressed` also includes failure escalating to critical. |
| `usage.<field>` | For each field, `n` counts pairs with both measurements, regardless of verdict. `baseline` and `candidate` sum that intersection. `delta` subtracts the sums. All three are `null` when `n = 0`. Different fields can cover different cases. |
| `usage.cost_usd.per_success` | When both sides report costs on every row, divide each side's total cost, including failed attempts, by its own confirmed passes. Zero passes leave that side undefined. The difference needs both ratios. |

Record `input_tokens`, `output_tokens`, `model_calls`, `duration_ms` and `cost_usd` in each case's optional [`usage`](format.en.md). Measure the entire task across workers and retries. `model_calls` counts requests, even to the same model. Summed task milliseconds can exceed elapsed batch time when tasks overlap. Omit missing fields and reserve zero for observed zeros. If coverage is partial, inspect which cases are missing before comparing full-run budgets.

## Recompute a bill

These are **illustrative prices** on two versions of the same handoff workflow. The example also runs with the installed SDK.

```python
from agent_eval import load_example, report, team_value

data = load_example("handoff")
for side, price in (("baseline", 0.25), ("candidate", 0.50)):
    for case in data[side]:
        case["usage"] = {"cost_usd": price}
value = team_value(report(data))
print(value["delta_pp"], value["paired"]["delta_pp"])  # -40.0 -25.0
print(value["usage"]["cost_usd"]["per_success"]["delta"])  # 0.9375
```

The baseline passes 4/5, the candidate 2/5. One missing call ID on `HO-03` leaves four comparable pairs, one gain and two losses. Resolving that one unknown as a pass would narrow the overall gap to 20 points. A failure would leave it at 40 points.

Using the **recorded** passes, cost per pass moves from USD 1.25 ÷ 4 to USD 2.50 ÷ 2. Remove one price and only four pairs contribute cost totals. Both ratios become `null`.

## Limits

- Use original, untrimmed scored reports. Single-sided, empty or misaligned reports raise `ValueError`. The function [checks alignment](../agent_eval/alignment.py) and rejects inconsistencies between each side’s status, score, evidence links and recorded checks. This cannot establish the authenticity of a trace or the accuracy of its judge. Check the planned task list separately for runs missing from both sides.
- `scenarios` counts distinct `scenario_id` values, falling back to the row ID. A repeated ID at scenario level or a trial above one sets `repeated_trials`. More trials give that scenario more weight. Even distinct IDs can share a template. Follow [Miller's paired and clustered analysis](https://arxiv.org/html/2411.00640v1#S4.SS2) when estimating uncertainty. This summary is descriptive.
- Validation reads both traces and rule definitions. After validation, aggregating N pairs and C check verdicts costs O(N + C) time and O(N) extra space for five fixed usage fields. No agent or check is rerun.

## 中文指南

把单智能体设为 `baseline`，多智能体设为 `candidate`，差值均为候选减基线。上方 `--example team` 命令可离线复核 [Qwen3 对照](../benchmarks/team_model/README.md)。显式选择 `--candidate parallel`，否则默认比较选项倒序的最后一组。

单体和并行组都答对 2/12 题。并行组修复了 `CODE-2`，却在 `NOTE-1` 把两位读者正确的 N、N 建议改成了 A。并行组多用 1,938 个输入 token、24 个输出 token 和 24 次模型请求。两名读者共用一个批次，因此并行组 36 次请求共执行 24 次前向计算。串行组始终选 D，答对 3 题。6 个配置共用 12 道自建题，未测耗时或费用，不能据此推断通用架构优劣。

已有两份报告时直接用 `team_value(compare_reports(单体报告, 团队报告))`。比较时会核对两侧的状态、分数、证据关联和检查项是否一致。通过校验仍需自行确认轨迹来源及裁判准确性。下面用内置工单复核两个分母，无需模型或密钥。

```python
from agent_eval import load_example, report, team_value

result = team_value(report(load_example("handoff")))
print(result["delta"], result["delta_pp"])  # -2 -40.0
print(result["paired"]["delta"], result["paired"]["delta_pp"])  # -1 -25.0
```

1. **先看全部执行。** 通过数从 4/5 降到 2/5，减少 40 个百分点。`HO-03` 漏采调用编号，若补证后确认通过，差距会缩小至 20 个百分点。只看当前可比的 4 对，新增通过 1 对、丢失通过 2 对，净减 25 个百分点。普通失败升级为严重违规也计入 `regressed`，不会增加 `lost`。
2. **核对缺证和重复。** `incomplete` 与 `unknown` 可能重叠，任一侧命中就排除该对。采集不完整仍可能确认严重违规。所有检查项都有结论且采集完整才计入 `covered`。重复试次按执行计数，`scenarios` 是去重场景数，不能据此认定样本独立。
3. **逐项看用量。** 每项只合计双侧都有数据的 `n` 对，含失败和缺证。无共同记录时留空。调用次数按请求计，多个任务并行时，累计任务耗时可能超过整批实际用时。上方费用演算假定每次分别花 0.25 和 0.50 美元，每次通过的费用增加 2.50 ÷ 2 − 1.25 ÷ 4 = 0.9375 美元。任一侧缺一笔费用，两侧每次通过的费用都留空。某侧零通过，该侧比值和差值留空。

做架构对照前，先固定任务、模型、工具、总预算、重试和初始状态。[套件预订示例](../benchmarks/coordination/README.md)中，两组都通过 8/8，并行组多查 14 次目录。缓存策略也变了，不能把差异单独归因于协作。
