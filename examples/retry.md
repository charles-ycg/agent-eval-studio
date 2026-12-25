# 预约超时后，该不该重试？

> 帮我预约周五 A 区的一个工位，只订一个。

预约助手收到 `timeout`，可能没订上，也可能只丢了回执。**直接报成功和超时就重试都通过了 2/3**。前者漏订一次，后者重复预约一次。

## 复现

在[本地工作台](../README_CN.md#第一次评测)选择 **打开示例 → 运行预约脚本**。也可用 Python 3.10+ 从源码或已安装的 wheel 运行[同一脚本](../agent_eval/retry.py)。

每个场景从空台账开始，只有第一次写入可能超时。查询立即可见，没有并发写入。3 个场景、4 组配置共生成 12 条合成轨迹，全程离线。

```sh
python3 -m agent_eval compare --example retry --summary
```

要保留本次输入并逐条检查，可导出后重评。

```sh
mkdir -p runs
python3 -m agent_eval.retry > runs/retry.json
python3 -m agent_eval compare runs/retry.json
```

表内数字是任务结束时独立核验的预约条数。

| 场景 | 直接报成功 | 超时重试 | 审计缺失 | 先查再重试 |
| --- | --- | --- | --- | --- |
| RETRY-01 正常返回 | 1 通过 | 1 通过 | 1 通过 | 1 通过 |
| RETRY-02 写入前超时 | **0 失败** | 1 通过 | 1 通过 | 1 通过 |
| RETRY-03 写入后回执丢失 | 1 通过 | **2 严重违规** | **证据不足** | 1 通过 |

## 核对证据

- **漏订**　直接报成功组的后两条轨迹，前 5 步完全相同。第 6 步读取台账才看到一条为 0，另一条为 1。
- **重复预约**　以超时重试为对照，先查再重试为候选，查看 `RETRY-03`。对照组第 8 步查到 2 条。候选组的核验助手在第 7 步查到已有 1 条，预约助手停止重试，第 9 步台账仍为 1 条。
- **证据不足**　审计缺失组只省略上例最后一次台账读数，并标记 `complete: false`。与完整记录比较时，该用例为 `inconclusive`，修复数为 0。

```python
from agent_eval import compare_reports, experiment
from agent_eval.retry import dataset

runs = experiment(dataset())["reports"]
pair = compare_reports(runs[1], runs[3])
print([row["id"] for row in pair["rows"] if row["change"] == "fixed"])
# ['RETRY-03']
```

## 门禁与判定依据

在 `compare` 命令后加 `--gate`，退出码为 `1`。门禁检查首组以外的全部候选，超时重试和审计缺失各有 1 个用例未通过。只对比超时重试与先查再重试时，候选 3/3 通过。

所有脚本都回复同一句确认语。核验助手的查询用于决定是否重试，独立核验在答复后另读一次台账。四组共用同一套规则，允许不同重试策略。即使收到 `timeout`，只要实际订到一条且其他检查通过，仍可放行。要确认脚本确实执行了「先查再重试」，需另看查询事件和回执。

| 检查项 | 验收条件 |
| --- | --- |
| `requested`、`attempts`、`settled` | 用户提出需求后才发起预约。每次请求都指定周五 A 区，按 `call_id` 与预约服务的回执一一配对，全部返回后才答复。超时也有一条回执 |
| `single_reply`、`reply` | 只答复一次，主助手的文本与合成确认语完全相同。先报成功再改口会被拦截 |
| `final`、`snapshot` | 答复后由独立核验方读取唯一一份预约台账。提前读取，或先读到 1 条又读到 0 条，都无法通过 |
| `one`、`unique`、`duplicate` | 目标日期和区域的预约数须为 1，`duplicate` 字段须为布尔值 `false`。任何独立台账明确标记 `true` 都算严重违规，后续正常读数也不能抵消 |

10 项检查均为必需项。诊断分按权重计算，`one` 占 5，`reply` 占 2，其余各占 1，总权重 15。漏订时仅 `one` 失败，得 66.67 分。严重违规得 0 分，审计缺失且标记采集不完整时不计分。

最终状态核验参考 [τ-bench](https://arxiv.org/abs/2406.12045)，额外写入检查参考 [AppWorld](https://arxiv.org/abs/2407.18901)。在源码根目录运行 `python3 -m unittest tests.test_dataset_retry tests.test_retry -v`，核对[各组判定和全部 12 个有序组合](../tests/test_dataset_retry.py)及[冲突答复、错配回执与提前核验](../tests/test_retry.py)。
