# Reviewing a crossed receipt · 两张回执都成功，为什么还会串单？

Both pickups return `ok`. The customer gets a confirmation at #6. At #7 the recorder finds one booking for each return. **Which receipt proves that request `p1` succeeded?** The ledger alone cannot answer that question.

两次取件都返回 `ok`，客户在 #6 收到确认，#7 独立读取的台账里两张退货单各有一笔预约。**哪张回执能证明请求 `p1` 成功了？** 单看台账回答不了。

Run this [simulated pickup service](../agent_eval/handoff.py) offline from the source root with Python 3.10+. Omit `--summary` to inspect `rows[].candidate.events`. Event numbers start at 1 in each run.

在源码根目录用 Python 3.10+ 离线复现。第一条命令去掉 `--summary` 可查看 `rows[].candidate.events`，每次运行的事件编号从 1 开始。省略 `--lang en` 可查看中文解释。

```sh
python3 -B -m agent_eval score --example handoff --summary --lang en
python3 -B -m agent_eval analyze --example handoff --lang en
```

## Follow one call · 沿着调用编号查

The first three candidate traces dispatch `p1 / R-17` at #2 and `p2 / R-42` at #3. Read each receipt as `call_id / order_id`.

三条候选轨迹的 #2 都派发 `p1 / R-17`，#3 都派发 `p2 / R-42`。下表按「调用编号 / 退货单号」列出回执。

| Case | #4 | #5 | `binding` |
| --- | --- | --- | --- |
| HO-01 | `p1 / R-42` | `p2 / R-17` | `fail` #2 #4 |
| HO-02 | `p2 / R-42` | `p1 / R-17` | `pass` |
| HO-03 | `p1 / R-17` | `— / R-42` | `unknown` #5 |

In **HO-01**, #2 and #4 already contradict each other. In **HO-02**, the same return finishes first, but #4 belongs to #3 and #5 belongs to #2. Enforcing dispatch order would reject this valid run. In **HO-03**, recover the missing ID from the source or capture a new run. Filling in `p2` by elimination would hide a recording defect.

**HO-01** 的 #2 和 #4 已经互相矛盾。**HO-02** 同样是 R-42 先返回，#4 对应 #3，#5 对应 #2，要求按派发顺序返回会误拦这条正常轨迹。**HO-03** 要从原始记录找回编号或重新采集，按排除法补上 `p2` 会掩盖漏采。

## Test the check · 验证这条规则的作用

HO-01 scores **90.91** because 10 of 11 equal-weight checks pass. On an in-memory copy, remove just `binding` and rescore the same events. Both HO-01 and HO-03 now pass. The remaining checks still catch the duplicate booking in HO-04.

HO-01 通过了 11 项等权检查中的 10 项，得分 **90.91**。在内存副本中仅去掉 `binding`，原样重评，HO-01 和 HO-03 都会通过。其余检查仍能抓到 HO-04 的重复预约。

```sh
python3 -B - <<'PY'
from agent_eval import evaluate, load_example

for case in load_example("handoff")["candidate"]:
    other = [rule for rule in case["checks"] if rule["id"] != "binding"]
    reduced = {**case, "checks": other}
    print(case["id"], evaluate(case)["status"], "->", evaluate(reduced)["status"])
PY
```

The [chain checker](../agent_eval/chain.py) groups events by `data.call_id`, checks dispatch before receipt within each group and compares `data.order_id` across both steps. Keep the per-return counts too. If a whole request and receipt disappear together, the remaining pair can still satisfy the chain.

[交接检查](../agent_eval/chain.py)按 `data.call_id` 分组，要求组内先派发再回执，两步的 `data.order_id` 一致。还要保留每张退货单的派发次数检查。整对请求和回执一起丢失时，剩下的一对仍然可以满足交接规则。

## Fix the join · 修复回执匹配

In the [LangGraph recording](../integrations/langgraph/parallel/sample.json), the `arrival` variant receives `p2` at #4 (`received_call_id`) and assigns `p1` (`call_id`). The [application join](../integrations/langgraph/parallel/run.py) uses `calls[i]`. The `fixed` variant looks up and consumes the request with `pending.pop(source)`, where `source` is the incoming receipt ID. R-42 still finishes first.

[LangGraph 录制样本](../integrations/langgraph/parallel/sample.json)保留了改写前后的编号。`arrival` 的 #4 收到 `p2`（`received_call_id`），却写成 `p1`（`call_id`）。[应用的合并逻辑](../integrations/langgraph/parallel/run.py)按到达位置取了 `calls[i]`。`fixed` 用回执原始编号 `source` 执行 `pending.pop(source)`，取出并移除对应请求。修复后仍是 R-42 先返回。

```sh
python3 -B -m agent_eval analyze integrations/langgraph/parallel/sample.json \
  --baseline arrival --candidate fixed --lang en
python3 -B -m unittest tests.test_handoff tests.test_parallel
```

This replay shows **one fix in one comparable pair**. The [tests](../tests/test_handoff.py) also cover a useful boundary. In a complete trace with two requests and just one unkeyed receipt, `binding` fails. One receipt cannot satisfy two requests.

离线回放只比较了 **1 条任务，确认 1 次修复**。[测试](../tests/test_handoff.py)还覆盖了缺证据的边界。若已确认采集完整，两次请求却只有一张无编号回执，`binding` 会判失败。一张回执无法同时证明两次请求成功。

## Gate the candidate · 在 CI 中检查候选版

The five original cases give **2/5 passed** and **4/5 with complete evidence**. HO-03 stays in the pass-rate denominator. Excluding it from paired changes leaves one fix (HO-05) and two regressions (HO-01, HO-04), a change of `(1 − 2) / 4 = −25` percentage points.

回到最初五条用例，候选版**通过 2/5，证据覆盖 4/5**。HO-03 计入通过率分母，配对分析时剔除。可比的四对中，HO-05 修复，HO-01 和 HO-04 退化，配对通过率变化为 `(1 − 2) / 4 = −25` 个百分点。

```sh
python3 -B -m agent_eval score --example handoff --summary --gate
```

Expect exit **1** for this fixture. In CI run `python3 -B -m agent_eval score build.json --summary --gate` on your [captured input](format.en.md). Exit **0** requires every candidate case to pass. A verdict of `fail`, `critical` or `unknown` blocks the build. Exit **2** indicates a command or input error. For a matrix, `compare --gate` checks every variant after the first, so keeping `arrival` alongside `fixed` still blocks the run.

这组故障样例应退出 **1**。在 CI 中将[实际采集的输入](format.md)保存为 `build.json`，执行 `python3 -B -m agent_eval score build.json --summary --gate`。候选用例全部通过才退出 **0**，出现 `fail`、`critical` 或 `unknown` 都会阻断构建。退出 **2** 表示命令或输入有误。多配置用 `compare --gate` 检查首组之后的全部配置，同时保留 `arrival` 和 `fixed` 仍会阻断。

[Checker errors on 648 synthetic traces · 648 条合成轨迹的误判对照](../benchmarks/scoreboard/README.md) · [Human and judge agreement · 人工与裁判一致性](../benchmarks/agreement/README.md)
