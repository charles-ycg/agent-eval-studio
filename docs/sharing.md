# 只分享汇总数字

[首页](../README_CN.md) · [报告格式](format.md#读取报告) · [English](#share-counts-only)

在工作台选择 **导出 JSON → 仅汇总数字**，下载 `aggregate.json`。文件按原始配置顺序排列。切换对照组或筛选用例不会改变导出内容。

| 文件 | 包含什么 | 用途 |
| --- | --- | --- |
| 仅汇总数字 | 每组的用例数、状态计数、修复和退化数、基线通过数、门禁结论 | 分享整体结果 |
| 原报告（含完整轨迹） | 配置名、提示词、输入、答复、事件、规则、判定理由和证据 | 本地排查和复核 |
| 输入 JSON | 用例、轨迹和规则 | 编辑与重评 |

汇总文件省略配置名、用例编号、标签、角色、路径、用量和全部原文。样本量、通过数和组数仍然可见。只有一条用例时，通过数会直接透露它的结果。公开前请确认这些数字也可披露。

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

Keep the full report and replay input local. Both can contain sensitive text. The aggregate preserves the original run order and counts, which can reveal individual outcomes in small datasets. Check that these totals are suitable for publication. The aggregate cannot be replayed.
