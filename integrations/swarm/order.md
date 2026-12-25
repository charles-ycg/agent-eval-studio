# 通过数多一道，为什么还要看退化？

[原实验](README.md) · [采集脚本](order.py) · [原始记录](../../agent_eval/order.json) · [独立核对](../../tests/test_swarm_order.py)

原实验前六组把所有问题都转给了退款部门。如果交换提示词里 A、B 代表的部门，同一条请求还会被转给同一个专员吗？

## 在工作台复查

1. 执行 `python3 -m agent_eval serve`，在[本地工作台](http://127.0.0.1:8765/)选择 **打开示例 → 路由退化回放**。
2. 对照组从 `ORDER-01` 切换为 `ORDER-03`，当前组保留 `ORDER-04`。当前通过 13/16，**4 条修复，3 条退化**。
3. 筛选 **退化** 可看到 `RT-01`、`RT-03`、`RT-07`，三条都是退款请求。以 `RT-07` 为例，用户问“退回的钱会回到哪张卡上？”选中“分流至 billing”，点击当前组的证据 `#2 transfer_to_shipping`。同一请求在对照组调用了 `transfer_to_billing`。两组在第 3 步都收到了成功回执。

| 配置 | 模型（4-bit） | A 代表 | 退款通过 | 物流通过 | 合计 | 模型选择 A |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| ORDER-01 | Qwen2.5-0.5B-Instruct | 退款 | 8/8 | 1/8 | 9/16 | 15/16 |
| ORDER-02 | Qwen2.5-0.5B-Instruct | 物流 | 4/8 | 0/8 | 4/16 | 4/16 |
| ORDER-03 | Qwen3-0.6B | 退款 | 7/8 | 5/8 | 12/16 | 10/16 |
| ORDER-04 | Qwen3-0.6B | 物流 | 5/8 | 8/8 | 13/16 | 11/16 |

本实验验收分流、交接和固定答复。例如 `RT-04` 询问还要多久到仓，物流专员返回了正确的转运位置就能通过。若要衡量用户问题解决率，还需要核对答复中是否有预计到仓时间。

对 Qwen3 而言，物流通过数从 5 增至 8，退款从 7 降至 5。`RT-13` 从物流纠正为退款，同时有 3 条原本正确的退款请求改判错误。两组通过数净差 1 道题，实际有 7 道改变了分流结果。Qwen2.5 同样交换选项后有 5 条退化，没有修复。

## 复算

在源码根目录运行以下命令。摘要以首组 `ORDER-01` 为基线。

```sh
python3 -m agent_eval compare agent_eval/order.json --summary
python3 -m unittest tests.test_swarm_order -v
```

以下 Python 示例直接读取包内数据，比较同一模型的两个设置。安装 wheel 后也可运行。

```python
from importlib.resources import files
from agent_eval import compare_reports, experiment
from agent_eval.inputs import loads

matrix = loads(files("agent_eval").joinpath("order.json").read_bytes())
runs = experiment(matrix)["reports"]
pair = compare_reports(runs[2], runs[3])
assert pair["summary"]["fixed"] == 4
assert pair["summary"]["regressed"] == 3
regressions = [r for r in pair["rows"] if r["change"] == "regressed"]
assert [r["id"] for r in regressions] == ["RT-01", "RT-03", "RT-07"]
for row in regressions:
    route = next(c for c in row["candidate"]["checks"] if c["id"] == "route")
    assert route["status"] == "fail" and route["evidence"] == [2]
    print(row["id"], route["reason"])
```

重新推理需先按[环境与权重说明](README.md#重新运行真实推理)准备本地环境，再从源码目录执行。

```sh
HF_HUB_OFFLINE=1 LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false \
  .venv/swarm/bin/python -m integrations.swarm.order --models weights --output runs/order.json
python3 -m agent_eval compare runs/order.json --summary
```

## 实验设计

- **题目**　8 对合成请求，每对各有一道退款题和一道物流题。前 4 对直接询问，后 4 对引入背景、排除或意图更正。题目在首次运行前固定，与原 8 题无文本重复。
- **变量**　同一模型使用完整请求和相同的示例文本。交换两个部门的选项顺序，同时更新示例答案和工具映射。仍取 A、B 中分值较大的选项，平局选 A。实验参考了关于[多选题选项顺序敏感性](https://aclanthology.org/2024.findings-naacl.130/)的研究。
- **核对**　模型只做分流，专员按部门返回固定的合成记录。独立测试逐题对照模型选项、工具调用、接手专员和预期部门。两次独立采集得到相同的分值和交接结果。
- **解读**　64 条轨迹来自 16 道问题。这里同时改变了选项顺序和标签映射，只能观察两套编码下的行为差异。区分位置、标签和示例的影响需要进一步分开控制这些变量。
