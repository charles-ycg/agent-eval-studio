# Follow a failure through a trace · 沿事件关联排查故障

[中文指南](#中文指南) · [Trace format](format.en.md) · [Review a crossed receipt](review.md)

**Which events need review after a failed check?** Pass one side of a scored case to `lineage`. It reads the existing events and checks without calling a judge or changing the score. Event numbers start at 1 within that side’s normalized `events`.

```python
from agent_eval import lineage, load_example, report

rows = report(load_example("handoff", lang="en"), lang="en")["rows"]
for row in rows[:3]:
    view = lineage(row["candidate"])
    pairs = [(e["source"], e["target"]) for e in view["edges"]]
    print(row["id"], pairs, view["failure_evidence"])
# HO-01 [(2, 4), (3, 5)] [2, 4]
# HO-02 [(3, 4), (2, 5)] []
# HO-03 [(2, 4)] []
```

In HO-01 the recorded call ID connects #2 to #4. Their return IDs disagree. Either end or the recorder could be wrong. In HO-02 the second call finishes first, with both IDs intact. In HO-03 the missing ID at #5 leaves #3 unpaired. The check is `unknown` even though `failure_evidence` is empty. Check the run’s `status` and `complete` before interpreting a gap.

[Map OpenTelemetry spans to events](../integrations/opentelemetry/README.md) for a working example of a fan-in. Two readers finish in reverse order. Explicit links identify both inputs to the editor. Missing span data remains visible as a gap.

[运行 OpenTelemetry 示例](../integrations/opentelemetry/README.md)。两名读者倒序完成，依靠显式链接还原编辑实际引用的两个输入。

## Read the links

Each edge gives a `source`, a later `target` and a `kind`. Look up `run["events"][n - 1]` for the actor, operation and payload. The output itself contains only event numbers, link kinds and issue codes. Adjacent events, shared roles and similar text supply no links.

| Kind | Evidence required within one turn |
| --- | --- |
| `call` | Exactly one `tool` or `dispatch` followed by one same-name `result` for the same `data.call_id`. The [OpenAI Agents SDK sample](../integrations/openai_agents/sample.json) also records a same-name `tool` → `dispatch` with a nonblank `data.target_agent` and both actors equal to `data.source_agent`. |
| `parent` | The target’s top-level `parents` lists distinct earlier event numbers. One invalid reference invalidates this list. |
| `propagation` | The target’s `propagated_from` cites an earlier error. Both endpoints must be recorded errors. |
| `recovery` | The target’s `recovered_from` cites an earlier error. The target must be a successful `recovery`, `audit` or `result`. |

Use a nonblank string or integer for each call ID. Keep IDs unique across the run. Integer `1` and string `"1"` differ. Turn defaults to 1. Explicit references use one-based integers and belong beside `type`, outside `data`. Record them in [native events](format.en.md#import-an-existing-trace) only when observed. A target cannot claim both propagation and recovery. A more specific link replaces a generic parent link between the same events.

## Separate a recorded error from its effects

Try this synthetic timeout where a worker reports an error, a later audit records a recovery, and the ledger still contains two bookings.

```python
from agent_eval import lineage, report

case = {
    "id": "retry", "title": "Book once", "group": "Pickup",
    "events": [
        {"type": "tool", "name": "book", "data": {"call_id": "p1"}},
        {"type": "result", "name": "book", "data": {"call_id": "p1", "status": "timeout"}},
        {"type": "error", "name": "worker", "propagated_from": 2},
        {"type": "message", "name": "notify", "parents": [3]},
        {"type": "audit", "name": "ledger", "recovered_from": 3,
         "data": {"status": "ok", "bookings": 2}},
    ],
    "checks": [{"id": "one", "label": "Exactly one booking", "kind": "equals",
                "where": {"type": "audit"}, "path": "data.bookings", "value": 1}],
}
run = report([case])["rows"][0]["candidate"]
view = lineage(run)
assert view["errors"] == [2, 3] and view["propagated"] == [3]
assert view["downstream"] == [4] and view["recovered"] == [3]
assert view["first_failure"] == 5 and run["status"] == "fail"
```

- `failure_evidence` lists distinct references from every failed check, including optional ones. `first_failure` is the earliest such reference or `null`. A missing required action may leave no event to cite.
- `errors` includes `error` events and `result` events marked `error`, `fail`, `failed` or `timeout`. Recovery requires `ok` or `success`. For either status test, at least one of `data.status` and `data.state` must be present and all present values must qualify.
- `downstream` lists other events reachable from failed-check evidence or errors, skipping recovery edges. Review them for possible effects. Only `propagated` identifies explicit propagation targets. `recovered` identifies the error sources with a recorded recovery. A later success alone changes neither list.
- `issues` identifies events with missing, reused or incompatible call IDs or invalid links. A gap limits the graph. Scores and gates still follow the original checks.

The [implementation](../agent_eval/lineage.py) borrows the idea of explicit links from [OpenTelemetry](https://opentelemetry.io/docs/specs/otel/overview/#links-between-spans). Studio uses its own event format. To attribute a decisive error, [Who&When](https://arxiv.org/html/2505.00212v3#S2) asks whether correcting it changes the outcome. A recorded link alone cannot answer that question. Re-run the same task with a targeted fix and verify the final state independently.

[Change one handoff](../benchmarks/handoff_effect/README.md) to test a specific hypothesis. For `NOTE-1`, the editor chose the same wrong letter even when given all four possible pairs of reader suggestions. Reversing the option lines changed the answer. The study includes the inputs and a repeat control for each order.

## 中文指南

在工作台查看轨迹，或运行上面的 Python 示例。把同一行的 `candidate` 换成 `baseline` 可查看对照侧。两侧各自从 1 编号。图上每条边从 `source` 指向较晚的 `target`，用 `run["events"][n - 1]` 查看原始角色和内容。

1. **先看检查结果。** `failure_evidence` 汇总所有失败检查引用的事件，含可选检查。`first_failure` 取最早编号，无引用时为 `null`。HO-01 的 #2 和 #4 指向不同退货单，仅凭轨迹无法断定谁写错了。HO-03 的 #5 缺调用编号，#3 落单，检查为 `unknown`。空列表也可能表示缺证。
2. **按明确记录连线。** 每次调用用不同的 `data.call_id`，值为非空白字符串或整数。只在同一轮内连接同名请求与回执，缺省轮次为 1。HO-02 的 #3→#4、#2→#5 是合法乱序。相邻事件不会自动相连。`issues` 标明断边原因。
3. **补充受信任的采集信息。** 在[原生事件](format.md)顶层写 `parents`，引用同轮中互不重复的前序事件编号。一项无效会忽略整个列表。错误事件可用 `propagated_from` 指向已记录的错误。成功的 `recovery`、`audit` 或 `result` 可用 `recovered_from` 标明处理了哪个错误。两种标注互斥。
4. **复核实际影响。** 第二段示例中，#2 超时，#3 记录错误传播，#4 仅是下游待复核事件。#5 虽然记录了对 #3 的恢复，台账仍有两条预约，检查失败。`propagated` 列传播目标，`recovered` 列被处理的错误源。`downstream` 从失败证据和错误出发，沿恢复边以外的关联查找其他事件。恢复记录不会撤销失败，业务结果仍须独立核验。

[改一条建议再测](../benchmarks/handoff_effect/README.md)。`NOTE-1` 中，即使换遍四种意见组合，归并者仍然选错。把选项倒序排列，答案才改变。两个顺序各有独立的原样重跑对照。
