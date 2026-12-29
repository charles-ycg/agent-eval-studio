# Check a two-reader handoff with OpenTelemetry

[中文指南](#中文指南) · [Python recipe](run.py) · [Event links](../../docs/lineage.md)

**Did the editor assign each vote to the right reader?** Reader 2 votes no
before Reader 1 votes yes. A single veto puts the release on hold. Swapping
their votes still gives the correct decision, so an answer check alone misses
the error.

## Run from the source root

Use Python 3.10+ in a virtual environment. Capture and saved replay use the optional
[Python SDK](https://pypi.org/project/opentelemetry-sdk/1.46.2/). Skip installation if it is already available.

```sh
python3 -m pip install 'opentelemetry-sdk==1.46.2'
mkdir -p traces
python3 -B -m integrations.opentelemetry.run > traces/reviews.json
python3 -B -m agent_eval compare traces/reviews.json --lang en --summary
```

The [in-memory exporter](https://github.com/open-telemetry/opentelemetry-python/blob/main/opentelemetry-sdk/src/opentelemetry/sdk/trace/export/in_memory_span_exporter.py)
captures real SDK spans from two scripted coroutines and an editor. Capture
and scoring run offline without a collector, model or credentials. Each row
uses the same task and checks. All four decisions are `hold`.

| Run | Binding | What to inspect |
| --- | --- | --- |
| `matched` | `pass` | Reader 2 sends #1, Reader 1 sends #2. The editor receives #2 → #3 and #1 → #4. Both feed decision #5. |
| `crossed` | `fail` | Reader 2’s vote #1 lands in Reader 1’s slot #3. |
| `missing` | `unknown` | One editor link is absent. Vote #1 has no receipt (`unpaired_call`). |
| `unresolved` | `unknown` | One vote span is absent. Receipt #3 keeps its slot without a guessed ID (`missing_call_id`). |

Omit `--summary` for the full report. With `--gate`, the comparison exits 1
because all three candidates are blocked.

## Replay saved synthetic spans

The optional SDK also decodes span contexts and status values for replay. From
the source root, use the checked-in synthetic fixture without recapturing:

```sh
mkdir -p traces
python3 -B -m integrations.opentelemetry.replay integrations/opentelemetry/saved_review.json > traces/saved-reviews.json
python3 -B -m agent_eval compare traces/saved-reviews.json --lang en --summary
python3 -B -m unittest tests.test_opentelemetry_saved -v
```

The saved JSON is an object with a `variants` list. Each variant has a `name`
(one of matched, crossed, missing and unresolved) and a `spans` list. Each
span has the recipe name, synthetic integer `trace_id` and `span_id`,
nanosecond `start_time` and `end_time`, status (`UNSET`, `OK`, `ERROR`),
whitelisted `attributes`, editor `links` (trace ID, span ID and `demo.slot`)
and `dropped_links`. Each trace ID and span ID pair must identify a single span
within that variant. Capture and replay both use `case(spans)` to produce Studio
events. The example accepts only this synthetic format. Keep raw prompts and
production traces out of the fixture.

把两位读者的投票记录打乱顺序，回放结果应该不变。程序用 trace ID 和 span ID 找到每一票，同一组里两条记录共用这对编号会报错。

## Map your spans

Pass one review’s finished Python SDK spans to [`case`](run.py). Adapt the
names, allowed values and expected decision to your task. This recipe assumes
one process, a shared clock and a single successful `edit` operation. It does
not read arbitrary OTLP exports or connect to a tracing service.

```python
from agent_eval import report
from integrations.opentelemetry.run import case

run = report([case(exporter.get_finished_spans())], lang="en")["rows"][0]["candidate"]
print(run["status"], run["lineage"])
```

1. End one `vote` span per reader with `demo.reader` (`Reader 1` or `Reader 2`)
   and `demo.vote` (`yes` or `no`). Each completion becomes a `dispatch`.
2. At the join, give `edit` a [Link](https://opentelemetry.io/docs/languages/python/instrumentation/#adding-links)
   to each vote’s actual span context. Record the **receiving** slot in
   `demo.slot` on the link, independently of the sender. Each link becomes a
   `result`. Record `demo.decision` (`release` or `hold`) on `edit`. The answer’s
   `parents` reference these results.
3. The adapter resolves links by [trace ID and span ID](https://opentelemetry.io/docs/specs/otel/trace/api/#spancontext).
   It checks that votes finished before the edit and displays them in completion order. The
   [`chain` check](../../docs/format.en.md#write-checks) pairs local `call_id`
   aliases and compares sender with slot. Counts require one vote per reader.
   Missing or unresolved links set `complete=false`. Mark any other known
   capture loss yourself.

Only the listed labels and local aliases enter the events. Keep raw spans,
prompts and resource metadata private. Links document the recorded inputs to
a decision. They cannot establish whether a vote changed the outcome.

## 中文指南

在源码根目录[安装示例需要的 SDK](#run-from-the-source-root)，然后[直接回放保存在文件里的示例](#replay-saved-synthetic-spans)。也可以重新采集一遍，比较两次结果。示例只读约定格式的模拟数据。

两名读者同时投票，读者 2 先投反对票，读者 1 后投赞成票。四组都决定暂缓发布。第一组的票和人一一对应。第二组却把读者 2 的反对票记在读者 1 名下，点开第 1、3 条记录就能看到。后两组分别缺了收票记录或原始投票，系统会显示证据不足（`unknown`）。

接入已有埋点时，每次只传一轮已结束的 span。把发送者写入 `vote` 的 `demo.reader`，把编辑者实际使用的位置写入 Link 的 `demo.slot`。两者须独立记录。用 trace ID 和 span ID 找到来源，检查两票均在合流前完成，按完成时间展示。按自己的任务修改字段白名单和预期结论，已知采集不全时设置 `complete=false`。[事件关联说明](../../docs/lineage.md#中文指南)介绍如何核对原始事件编号。
