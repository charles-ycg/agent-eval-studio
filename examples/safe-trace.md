# Keep crossed receipts visible · 替换编号后仍能查出串单

The second render request gets its receipt first. Can you remove the text and original IDs while keeping a mix-up visible? Run this [synthetic example](safe_trace.py) offline from the source root with Python 3.10+. It accepts no arguments and reads no logs.

两笔渲染任务按相反顺序返回。去掉原文和原始编号后，还能查出回执串单吗？在源码根目录用 Python 3.10+ 离线运行。脚本只生成合成样例，不接收参数，也不读取日志。

```sh
mkdir -p traces
python3 -B -m examples.safe_trace > traces/safe-trace.json
python3 -B -m agent_eval score traces/safe-trace.json --lang en --summary
python3 -B -m unittest tests.test_safe_trace
```

| Case · 用例 | Receipt #3 · 回执 | Receipt #4 · 回执 | Verdict · 判定 | Call links · 调用关联 |
| --- | --- | --- | --- | --- |
| matched | call-2 / job-2 | call-1 / job-1 | `pass` | #2→#3, #1→#4 |
| crossed | call-2 / job-1 | call-1 / job-2 | `fail` #2 #3 | #2→#3, #1→#4 |
| missing | — / job-2 | call-1 / job-1 | `unknown` #3 | #1→#4 |

The script keeps only allowed event kinds, roles and aliased IDs. Within each case it numbers calls and jobs separately in order of first use. The checks reuse the job aliases to verify that each expected job was dispatched once. One placeholder for both jobs would hide the swap.

In `crossed`, request #2 asks for `job-2` but receipt #3 names `job-1`. The check stops at the first mismatch. The [test](../tests/test_safe_trace.py) fixes only #3 and exposes #1/#4. In `missing`, a nested debug ID cannot fill the gap. Omit `--summary` to see [event links](../docs/lineage.md) in `rows[].candidate.lineage`.

**Share synthetic cases only.** Aliases preserve relationships and event order. A distinctive sequence can still identify a real run. Review the [disclosure risk](https://csrc.nist.gov/pubs/sp/800/188/final) before sharing any [trace or report](../SECURITY.md). This example cannot anonymize arbitrary logs or verify the rendered files.

## 中文指南

脚本只保留白名单内的事件类型、角色和编号别名。每条轨迹内，调用编号和任务编号分别按首次出现顺序取别名。检查项复用任务别名，核对每个指定任务恰好派发一次。若把两个任务都替换成同一个占位符，就看不出串单了。

`crossed` 的 #2 请求 `job-2`，#3 却回了 `job-1`。检查遇到第一处冲突就停止。[测试](../tests/test_safe_trace.py)只修正 #3，随后能查出 #1 和 #4 仍不一致。`missing` 的 #3 缺调用编号，不能拿调试字段里的编号补齐。去掉 `--summary` 可查看 `rows[].candidate.lineage` 中的[事件关联](../docs/lineage.md)。

**公开示例只用合成记录。** 替换编号仍会保留关联和事件顺序，特殊轨迹可能让人认出原始任务。分享前请复核[轨迹和报告](../SECURITY.md)。示例无法自动匿名化任意日志，也未检查渲染文件。
