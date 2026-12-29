# 只分享汇总数字

[首页](../README_CN.md) · [报告格式](format.md#读取报告) · [English](#share-counts-only)

在工作台选择 **导出 JSON → 仅汇总数字**，下载 `aggregate.json`。文件按原始配置顺序排列。切换对照组或筛选用例不会改变导出内容。

| 文件 | 包含什么 | 用途 |
| --- | --- | --- |
| 仅汇总数字 | 每组的用例数、状态计数、修复和退化数、基线通过数、门禁结论 | 分享整体结果 |
| 原报告（含完整轨迹） | 配置名、提示词、输入、答复、事件、规则、判定理由和证据 | 本地排查和复核 |
| 可重评的输入 | `traces.json`，保留原始用例、轨迹和规则 | 通过「导入 JSON」重新评分 |

汇总文件省略配置名、用例编号、标签、角色、路径、用量和全部原文。样本量、通过数和组数仍然可见。只有一条用例时，通过数会直接透露它的结果。公开前请确认这些数字也可披露。

分享可复现的失败案例时，先通过[合成样例](../examples/safe-trace.md)检查如何保留回执关联、去掉无关内容。

## 复核已有判定

同一台机器上已有两次评测，直接打开 [任务历史 → 任务对比](start.md#compare-two-saved-runs--跨任务对比)，无需导出。

选择 **导入 JSON**，打开本版本的完整报告（最多 2 MiB）。只读视图保留原判词和证据，不请求模型、不写任务历史。切换对照组只影响当前视图。汇总数字、Markdown 表格和缺少事件关联的旧报告无法还原逐例记录。校验覆盖结构、证据编号、门禁和汇总的一致性，文件来源及判词是否可信仍须另行核实。

`score` 的配对报告把基线放在每条候选记录内。工作台按候选顺序还原成两组，导出的汇总也有两组。下方命令行工具直接精简 `score` 时保留单组和基线通过数。若需保留各配置名称和原始顺序，优先使用 `compare`。

## 命令行

已有完整报告时，直接读取本地文件。输入和输出应使用不同的文件名。

```sh
python3 -m agent_eval.sharing experiment.json > aggregate.json
```

也可通过管道试用内置示例，无需保存完整报告。

```sh
python3 -m agent_eval compare --example support | python3 -m agent_eval.sharing
```

```json
{
  "schema": "agent-eval.aggregate.v1",
  "runs": [
    {"total":1,"pass":1,"fail":0,"critical":0,"unknown":0,"regressed":0,"fixed":0,"baseline_pass":null,"gate":true},
    {"total":1,"pass":0,"fail":1,"critical":0,"unknown":0,"regressed":1,"fixed":0,"baseline_pass":1,"gate":false}
  ]
}
```

`compare` 的第一组为基线，其余各组与第一组比较。`score` 的报告只导出一组，配对时保留 `baseline_pass`，无对照时该值为 `null`。`gate` 表示该组是否全部通过。导出成功返回 0，即便某组未通过。

导出器根据已有判定核对各组计数和对照变化，不调用模型或裁判。使用 `score` 或 `compare` 的完整 JSON 输出。缺少逐例判定、统计矛盾、文件不可读或输入格式错误时，命令返回 2，标准输出为空。`--summary` 表格和 `analyze` 的结果不能作为输入。

## Share counts only

Use **Export JSON → Counts only** in the workbench, or run `python3 -m agent_eval.sharing experiment.json`. Omit the path to read a full `score` or `compare` JSON report from standard input. The [example above](#命令行) shows every output field. The CLI checks recorded outcomes against the reported counts without scoring again.

```python
from agent_eval import experiment, load_example
from agent_eval.sharing import aggregate

result = experiment(load_example("support"))
counts = aggregate(result)
assert counts["runs"][1]["regressed"] == 1
```

Use **Replay input** (`traces.json`) to rescore all variants with **Import JSON**. **Full report with traces** includes the original verdicts. Keep both files local. Both can contain sensitive text. The aggregate preserves the original run order and counts, which can reveal individual outcomes in small datasets. Check that these totals are suitable for publication. The aggregate cannot be replayed.

[Build a synthetic reproducer](../examples/safe-trace.md) to preserve receipt mismatches without including the original payloads.

## Review saved judgments

For two runs in the same database, choose [Run history → Compare runs](start.md#compare-two-saved-runs--跨任务对比) to compare saved verdicts in place.

From the source root, save a complete report to a new file. The second command reads the original decisions, even for judge checks. It works for reports larger than the workbench limit, provided they fit in memory.

```sh
python3 -m agent_eval compare --example team --lang en > experiment.json
python3 -m agent_eval analyze --report experiment.json --candidate parallel --lang en
python3 -m agent_eval serve experiment.json --lang en --db :memory:
```

**Import JSON** opens full current-version `score` and `compare` reports up to 2 MiB in a read-only view. No judge, rescoring or history writes. Switch references and inspect evidence without changing the full export. Consistency checks cover event references, decisions and totals. Verify the source and the judge’s reasoning separately. Older reports without event links, Markdown summaries and counts alone cannot be opened.

A paired `score` stores each baseline inside the candidate row. The workbench shows two groups in candidate order and exports counts for both. The counts CLI reads the original `score` as one group with a baseline pass count. Use `compare` to retain configuration names and group order.
