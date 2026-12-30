# Replay an example · 回放内置示例

Pick one of seven examples. The evaluator works offline with no model or API key. The demo accepts only example names. Keep custom code and private traces on your own machine.

演示只接受下列七个示例名。评测过程离线运行，无需模型或密钥。自定义代码和私有轨迹请留在本机。

| `example` | What to inspect | 观察重点 |
| --- | --- | --- |
| `team` | Single, serial and parallel Qwen3 decisions | Qwen3 单体、串行、并行协作对照 |
| `handoff` | A receipt for the wrong return | 取件回执与退货单错配 |
| `order` | Routing across four configurations | 四组配置的路由变化 |
| `retry` | Duplicate bookings after a timeout | 超时重试导致重复预约 |
| `swarm` | Eight recorded Swarm configurations | 八组 Swarm 轨迹的对照 |
| `support` | A ticket lost across turns | 跨轮续办丢失原工单号 |
| `demo` | Mixed collaboration tasks | 多场景协作任务 |

## Follow a regression · 排查一次退化

[Watch the demo](assets/walkthrough.gif) · [中文演示](assets/walkthrough-zh.gif)

Open the `team` example. Both sides pass two tasks. In **Matrix**, select the red `NOTE-1` cell in `parallel`. Follow the two reader links to event #4, then open **Compare traces**. The editor selected A with both answers in its input. The [controlled replay](../benchmarks/handoff_effect/README.md) tests whether changing those answers changes the selection.

打开 `team`。单体和并行组都通过了两题。在**实验矩阵**点开 `parallel` 列中失败的 `NOTE-1`，沿两个读者的连线找到事件 #4，进入**对比步骤**。编辑收到了两条回答，却选了 A。[对照实验](../benchmarks/handoff_effect/README.md)进一步检验改写读者的回答能否改变编辑的选择。

## GitHub Actions

Open **Actions → tests → Run workflow**, select `example`, then start the run. Manual selection becomes available once this workflow version is on the default branch. Before merge, pull requests run `handoff` automatically. Open **Summary** for the table and download **Artifacts → example-report** for `summary.md` and `report.json`.

默认分支包含此版本的工作流后，进入 **Actions → tests → Run workflow**，选择 `example` 并运行。合并前，拉取请求自动运行 `handoff`。在运行页 **Summary** 查看表格，从 **Artifacts → example-report** 下载摘要和完整报告。

## Local replay · 本地回放

Use Python 3.10+ at the source root for the same commit. Choose a new output directory on each run. To inspect events in the local workbench, run the last command and open the printed address.

在同一提交的源码根目录使用 Python 3.10+，每次指定新输出目录。最后一条命令启动临时工作台，打开终端打印的本机地址即可查看轨迹。

```sh
python scripts/demo.py handoff --output reports/demo
cat reports/demo/summary.md
python -m agent_eval serve --lang en --db :memory:
```

Select **Parallel pickups** and open `HO-01`. Event #2 requests `R-17`, but receipt #4 returns `R-42` under the same call ID `p1`. The candidate passes 2/5 cases. A successful demo run can show regressions or a blocked gate. For matrices, each candidate is compared with the first row. Use **Import JSON** to inspect this version’s `report.json` with its original verdicts. To score again, load the built-in example by name.

选择 **Parallel pickups** 并打开 `HO-01`。第 2 个事件请求为 `R-17` 取件，第 4 个事件在同一调用编号 `p1` 下返回了 `R-42`。候选版通过 2/5 个用例。演示运行成功时，评测仍可显示回归或门禁拦截。多配置表以首行为基线。用工作台的 **导入 JSON** 只读复核本版本导出的 `report.json`。要重新评分，打开同名示例。

### Additional local recipe: a retry is not a verified recovery · 重试不等于恢复成功

A single GUI agent tries to add draft A once. A stale-frame guard rejects its first click. A new click of the same type can change the wrong widget. The guard's acceptance, action acknowledgement and changing UI state do not prove the task succeeded.

This **synthetic** toy app starts empty. Each accepted action writes one object to its own ledger. An independent verifier records the write with its attempt ID and reads the target count after the agent's identical "Done." reply. In production this evidence must come from the application or a trusted audit, not the agent's claim or screenshot. The included script uses no model, browser, GUI, real account, or SkyDuplex adapter.

Inspired by the distinction between post-rejection action progress and task success in [SkyDuplex's evaluator](https://github.com/lose4578/skyduplex/blob/9299ce449500d60b37a4f06068fcf54f530d5109/src/skydive/eval/batch0_eval.py#L1065-L1131), this example does not alter or measure that project's evaluator or imply a defect.

#### Replay

From the source root with Python 3.10+ and the standard library:

```sh
python3 -B -m examples.gui_guard > /tmp/gui-guard.json
python3 -B -m agent_eval score /tmp/gui-guard.json --lang en --summary --gate
python3 -B -m unittest tests.test_gui_guard -v
```

The intentionally mixed dataset blocks the gate with exit code **1**. For the full evidence and trace, omit `--summary`. Import the input JSON in the local workbench to inspect the evidence.

| Case | Accepted click after rejection? | Independent app evidence | Task |
| --- | --- | --- | --- |
| GUI-01 | Yes | Draft A written once (#6); count 1 (#8) | pass |
| GUI-02 | Yes | Toggle B changed (#6); draft count 0 (#8) | fail |
| GUI-03 | No | No write; draft count 0 (#5) | fail |
| GUI-04 | Yes | Write ledger and final state not captured | unknown |
| GUI-05 | Not exercised (no rejection) | Draft A written once (#4); count 1 (#6) | pass |

The middle column is a description of guard progress, **not** an outcome score or a reproduction of SkyDuplex's metric. In GUI-02 a same-type accepted click has the wrong business effect. `target` cites the actual write (#6), and `count` cites the final independent snapshot (#8). GUI-03 fails the required checks for the missing write and final count, although the absent write's target value remains unresolved. GUI-04 is explicitly marked incomplete; do not convert absent evidence into either a verified success or a known failure. GUI-05 is a first-pass control, not a successful recovery.

Each attempt has a distinct `data.call_id`; the task's stable `data.intent_id` is shared. The `attempts` chain binds each click to its guard receipt. The `binding` chain binds an accepted attempt to exactly one observed write using the same IDs; the order, write count, write target and final independent state are checked separately. The test also changes a write's attempt ID to the rejected one, duplicates a write, and moves the confirmation before the write. All block the gate.

#### 中文说明

以上是独立合成台账，不是实际 GUI 录制，也不是 SkyDuplex 的模型或指标实测。五条记录中，正确重试和无拒绝的首轮对照通过，改错对象与未恢复失败，缺少独立证据的情况判为 unknown。无拒绝不计入恢复分母。各尝试有独立调用编号，并保留同一任务意图编号；由应用侧独立记录写入对象和最终数量，不能将界面改变、动作已接收或 Agent 自述成功当作业务验收。
