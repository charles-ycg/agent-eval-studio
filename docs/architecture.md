# 架构设计

[首页](../README_CN.md) · [使用手册](../项目总览.md) · [数据格式](format.md) · [指标](metrics.md) · [回归测试](../tests)

**改规则，重评保存的输入。换对照组，复用已评分的报告。** 只有重新采集才需要启动被测 Agent。评分引擎和工作台只依赖 Python 标准库，第三方 SDK 留在[集成示例](../integrations)中。

## 从任务到报告

```mermaid
flowchart TD
    RUN["run_cases / run_matrix"] --> DATA["用例、轨迹、检查规则"]
    LOG["已有事件或框架消息"] --> DATA
    DATA --> PREP["prepare · 归一化、校验、跨组对齐"]
    PREP --> SCORE["各组逐例评分 · 记录判定与事件编号"]
    SCORE --> REPORT["原始报告"]
    REPORT --> GATE["候选验收"]
    REPORT --> PAIR["compare_reports · 两组对照"]
    REPORT --> ANALYZE["analyze · 分组与配对统计"]
    PAIR --> ANALYZE
```

[AgentScope](https://doc.agentscope.io/zh_CN/tutorial/task_eval.html) 将任务、执行与指标分开，[Inspect](https://inspect.aisi.org.uk/scoring-workflow.html) 支持重评已有记录。这里用 JSON 连接采集和评分。`run_cases` 每次试验新建会话，评分规则留在评测端。适配器异常时保留已有事件和异常类型，标记 `complete=false`。调用者负责隔离外部工具的副作用。

`evaluate(case)` 只评一条。`report(data)` 处理单组或基线与候选，`experiment(data)` 支持多组。首次裁判调用前，`prepare` 先对齐所有配置的用例 ID、分组、场景、试次与规则。完整轨迹还要按顺序核对用户事件的 `turn` 和 `data`，含裁判规则时同题标题也须一致。

### 跟踪一次 QA-01 退化

[QA-01](../agent_eval/demo.json) 的两版答复都说通过 12 条。候选版在事件 #2 把 `data.environment` 从“预发”改成了“默认”。必需项 `environment` 返回 `fail`、`evidence=[2]`，候选得 70 分，变化为 `regressed`。这能定位错误委派。实际运行环境仍需测试系统的独立记录确认。

### 为什么按调用 ID 核对交接

```sh
python3 -m agent_eval score --example handoff --summary
```

[取件示例](../agent_eval/handoff.py)先发出两次请求，再收回执。只检查先后顺序会漏掉串单。`chain` 用 `where` 识别步骤，按 `data.call_id` 分组，要求组内每步按序出现一次。`expect` 核对角色与状态，`same_fields` 核对同一请求的订单号。

| 用例 | 观察 | 判定 |
| --- | --- | --- |
| HO-01 | #2 的 `p1` 请求取件 R-17，#4 的 `p1` 回执却写 R-42 | 两张回执都报成功，关联检查仍失败 |
| HO-02 | 后发请求先返回，各自的订单号都正确 | 允许不同调用交错，通过 |
| HO-03 | #5 漏采调用 ID | 无法可靠配对，判为 `unknown` |
| HO-04 | 回执正常，#7 的独立模拟台账显示重复预约 | 触发 `critical` |

## 原始门禁与两组对照

**验收范围固定。** `score --gate` 和 `compare --gate` 要求单组自身或首组之后的全部候选逐例通过。切换对照组只改变查看结果。[部门标签实验](../integrations/swarm/order.md)中，ORDER-04 相对首组修复 7 题，相对 ORDER-03 修复 4 题、退化 3 题。两个视角下都通过 13/16 题。

**对照只读已有结论。** SDK 的 `compare_reports` 用两份完整报告重新核对可比性。工作台已有同次实验的明细，只向 `/api/compare` 发送 `id`、`status`、`complete`。摘要接口无法校验任意来源的输入和规则。任一侧不完整或状态未知时，变化为 `inconclusive`。

**分析入口决定是否重评。** SDK 的 `analyze(report)` 直接读报告。CLI 的 `analyze` 先离线评分，多组默认比较首尾两组，禁用远程裁判。同一用例多条规则声明相同 `owner` 时只计一次。仅显式声明样本独立且无重复试验时，才对可比样本做 McNemar 检验。`usage` 按字段统计样本量，费用缺失或零成功时不计算每次成功成本。见[统计测试](../tests/test_analysis.py)。

## 代码地图

| 修改目标 | 改动入口与边界 | 验证 |
| --- | --- | --- |
| 执行或内置示例 | [runner](../agent_eval/runner.py) 管理会话，[experiments](../agent_eval/experiments.py) 组合配置，[examples](../agent_eval/examples.py) 按固定名称加载录制数据或本地脚本 | [多轮](../tests/test_runner.py) · [实验](../tests/test_experiments.py) |
| 新框架 | 优先在集成脚本中导出原生 `events`。需要直接导入消息时，在 [adapters](../agent_eval/adapters/__init__.py) 注册标准库解码器，复用 [inputs](../agent_eval/inputs.py) 的严格 JSON 校验 | [消息配对](../tests/test_messages.py) · [SDK 回放](../tests/test_openai_agents.py) |
| 新规则 | 优先组合[检查规则](format.md#检查规则)。新增判定时同步更新 [rules](../agent_eval/rules.py) 的校验与评分，复用 [selectors](../agent_eval/selectors.py) 区分匹配、不匹配和缺字段。按键关联见 [chain](../agent_eval/chain.py) | [规则](../tests/test_rules.py) · [交错与缺证](../tests/test_chain.py) |
| 对照与指标 | [alignment](../agent_eval/alignment.py) 对齐任务、试次和评分标准，[reporting](../agent_eval/reporting.py) 组装报告，[analysis](../agent_eval/analysis.py) 统计已有判定。[CLI](../agent_eval/__main__.py) 和[工作台](../agent_eval/web.py) 共用判定逻辑 | [对照](../tests/test_compare_reports.py) · [界面](../tests/workbench.test.cjs) |

## 运行与存储

- [工作台](../agent_eval/web.py) 默认仅监听 `127.0.0.1`。[容器](container.md)内部监听容器网卡，宿主只映射到回环地址，导入的 JSON 只作数据。预览不落库。显式保存生成数据集版本，后台任务绑定版本。[SQLite 存储](../agent_eval/store.py) 由单进程独占，单线程串行处理后台任务。取消可以阻止迟到结果写入，正在执行的评分仍可能跑完。
- POST 请求体与保存时的紧凑 JSON 各限 2 MiB。大文件可走 CLI，输入和报告仍需装入内存。数据库为明文。SDK 可传入自定义裁判，CLI 的 `score` 和 `compare` 可显式启用 [`--judge`](format.md#接入语义裁判)。启用前核对[外发数据](../SECURITY.md)。

## 设计参考

- **消息和交接**　[AgentScope 的工具回执](https://docs.agentscope.io/en/versions/2.0.13/building-blocks/message-and-event)沿用请求 ID。[OpenAI Agents SDK 示例](../integrations/openai_agents/README.md)读取 [`RunResult.new_items`](https://openai.github.io/openai-agents-python/results/)，只把 `HandoffOutputItem` 记作已交接。脚本模型预设动作，SDK 实际执行交接和本地查单。保存的事件可独立回放。
- **证据边界**　[OpenTelemetry 交接约定](https://github.com/open-telemetry/semantic-conventions-genai/blob/56cac97c800e7b669d0328098cf036583083690d/docs/gen-ai/registry/spans/refinement.gen_ai.execute_tool.transfer.md#L116-L123)允许失败尝试保留目标名称。仅凭名称无法证明交接成功。当前没有通用 OTLP 导入。
- **并行交接**　[LangGraph 双分支实验](../integrations/langgraph/parallel/README.md)在应用汇合两条回执时注入错配。回执顺序由服务记录，核对时用请求编号关联。同一组合法乱序可验证错误与修复，框架无需改动。
- **报告定位**　参考 [EvalScope 的轨迹回放](https://evalscope.readthedocs.io/en/v1.15.1/user_guides/agent/index.html#trace-visualization)和 [Langfuse 的逐例对照](https://langfuse.com/docs/evaluation/experiments/compare-experiments)，工作台可从配置汇总打开用例，再按证据编号跳转到归一化后的事件。
