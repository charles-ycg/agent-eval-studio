# <img src="agent_eval/ui/logo.svg" width="36" height="36" alt="" align="absmiddle"> Agent Eval Studio

**多智能体回归评测框架与本地可视化工作台。** 在相同任务上比较模型、提示词或代码版本，核对工具调用、跨角色交接和最终业务状态。点开一条退化用例，就能看到两版在哪一步出现分歧。

[![v0.4.0 · Python 3.10+ · MIT · CI workflow](docs/assets/status.svg)](.github/workflows/test.yml)

[English](README.md) · [安装与排错](docs/start.md) · [使用手册](项目总览.md) · [评测方法](docs/metrics.md) · [数据格式](docs/format.md) · [技术架构](docs/architecture.md) · [参与贡献](CONTRIBUTING.md)

## 第一次评测

在源码根目录用 **Python 3.10+** 运行。核心只用标准库，示例在本地执行，无需 API 密钥。也可用 [Docker Compose](docs/container.md) 启动。

```sh
python3 -m agent_eval score --example handoff --summary
python3 -m agent_eval serve
```

打开[取件实验](http://127.0.0.1:8765/?example=handoff)，看第一条 `HO-01`。两张退货单都预约成功，两个版本的答复和台账也完全相同。**候选版仍然失败**，命令行给出 `binding (fail) #2 #4`。

![同一个调用 p1 在请求中对应 R-17，在候选版回执中却对应 R-42](docs/assets/workbench.jpg)

第 2 步派出 `p1` 取件，退货单是 `R-17`。第 4 步返回的 `p1` 回执却写着 `R-42`。点右侧 `#4` 查看[双轨对照](docs/assets/traces.jpg)。再看 `HO-02`，两次回执也以相反顺序到达，但各自关联正确，验收通过。

[交接规则](agent_eval/handoff.py)按调用编号分别检查每笔业务，允许不同任务交错。漏采编号时保留“证据不足”，重复写入则由独立台账触发严重违规。想在真实编排中复现串单，可运行 [LangGraph 双分支实验](integrations/langgraph/parallel/README.md)。

## 换了版本，哪些任务变差了？

[LangGraph Swarm 实验](integrations/swarm/README.md)用两个本地 Qwen 模型决定转给哪个专员。Swarm 执行交接，专员按固定订单记录答复。两次实验共保存 128 条轨迹，随包提供，回放无需加载模型。

```sh
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04
```

调换部门标签和示例答案后，Qwen3 的通过数从 12/16 升到 13/16。逐题比较有 **4 条修复、3 条退化**，退化的全是退款请求。在[路由实验](http://127.0.0.1:8765/?example=order)将对照组切到 `ORDER-03`，点击 **退化 → 实验矩阵** 即可复查。

| 业务 | ORDER-03 | ORDER-04 | 修复 | 退化 |
| --- | ---: | ---: | ---: | ---: |
| 退款 | 7/8 | 5/8 | 1 | 3 |
| 物流 | 5/8 | 8/8 | 3 | 0 |

这里衡量分流、交接和固定答复。16 条请求来自 8 个模板，去掉“签收通知”这一对题，净增就归零。查看[矩阵截图](docs/assets/matrix.jpg)、[十秒操作演示](docs/assets/walkthrough.gif)、[逐题记录](integrations/swarm/order.md)和[评测方法](docs/metrics.md)。

## 接入自己的 Agent

在虚拟环境中运行 `python3 -m pip install .` 即可从其他目录导入 SDK。安装后也可用 `agent-eval` 代替 `python3 -m agent_eval`。

已有日志时，为[事件或消息](docs/format.md#最小输入)添加检查项，用 `agent-eval serve draft.json` 直接打开，或在运行中的工作台导入 JSON。要验证程序修复，在适配器里调用自己的 Agent，用 `session.emit` 记录请求和回执。下面用一个本地工单助手演示跨轮检查。

```python
from agent_eval import evaluate, run_cases
from agent_eval.support import SCENARIO, support_agent

def factory(session):
    return support_agent(session, reuse_ticket=False)

case = run_cases([SCENARIO], factory)[0]
for check in evaluate(case)["checks"]:
    if check["status"] == "fail":
        print(check["id"], check["evidence"])
# ticket [3, 7]
```

第 3 步拿到工单号 `R-914`，第 7 步却用 `NEW` 续办。把 `reuse_ticket` 改成 `True` 重跑，工单号检查通过。[多轮执行与版本对照](项目总览.md#python-sdk)

| 入口 | 支持范围 |
| --- | --- |
| 自有模型或服务 | Python 适配器调用自己的客户端。已有轨迹可离线重评，支持[文本 Chat Completions 消息](examples/messages.json) |
| 框架消息 | [LangGraph](integrations/langgraph/README.md) 图状态、[AgentScope](integrations/agentscope/README.md) 消息、[Spring AI](integrations/spring-ai/README.md) Java 导出 |
| 跨角色执行 | [OpenAI Agents SDK](integrations/openai_agents/README.md) 的 Runner 执行预设交接和工具调用。[Swarm](integrations/swarm/README.md) 用 MLX LM 实际运行 4-bit Qwen2.5-0.5B-Instruct 和 Qwen3-0.6B |
| 可选语义裁判 | SDK 接受自定义裁判。CLI 显式启用 `--judge` 可把标题、标准和事件发送给配置的 HTTPS `/chat/completions` 接口。[数据范围](SECURITY.md) |

## 如何判断多智能体是否值得

同一批任务，先核对最终状态和答复，再按调用编号核对角色交接。报告把证据不足、严重违规和普通失败分开，支持按任务或角色排查。重复运行可衡量稳定性。提供实际用量后，还能比较延迟、Token 和每次成功的成本。详见[十三个评测维度](docs/metrics.md)。

[单体、串行协作和并行协作](benchmarks/coordination/README.md)三组程序都完成了 8/8 题。并行执行将各题最长工具依赖路径之和从 64 步缩短到 48 步，却多查了 14 次目录。真实耗时还取决于每次查询的延迟。

## 对照实验

同一组 [12 条合成工单](benchmarks/tool_handoff/README.md)，实际运行 AgentEvals 0.0.9 的轨迹匹配和 DeepEval 4.3.7 的工具正确性指标。下表摘取三个场景，✓ 表示满足该列的判定条件。

| 发生了什么 | AgentEvals 严格 | AgentEvals 无序 | DeepEval 核对输入输出 | Studio 任务规则 |
| --- | :---: | :---: | :---: | :---: |
| C02 请求正确，回执显示错人接手 | ✓ | ✓ | ✗ | ✗ |
| C04 两次相互独立的查询换序 | ✗ | ✓ | ✓ | ✓ |
| C05 交接之后才查权限 | ✗ | ✓ | ✓ | ✗ |

DeepEval 这一列的阈值为 1。Studio 使用 [12 条业务规则](benchmarks/tool_handoff/studio_checks.json)，分别核对查询对象、授权顺序、接手记录和最终答复。其他框架也能组合指标或扩展代码。可查[七种外部配置的逐项结果](benchmarks/tool_handoff/table.md)和[评分记录](benchmarks/tool_handoff/external.json)。

另一组[双工单实验](benchmarks/interleaving/README.md)枚举了 648 条合成轨迹。仅比较首对事件并统计次数，误放 12/216 条错例、误拦 72/216 条正确轨迹。`chain` 与逐对象手写检查结果相同，两类错误均为 0，另有 216 条证据不足。两组定向样本只检验上述行为，不能推算线上错误率。

```sh
python3 -m benchmarks.interleaving.run
python3 -m benchmarks.tool_handoff.run
```

我们还回放了 [τ²-Bench Telecom 公开记录](benchmarks/tau2/README.md#转人工与环境检查)。在要求转人工的 80 次运行中，74 次通过归档的服务状态检查，其中 25 次没有发起转人工请求。加上这项检查后，49 次通过，逐条与原始判定一致。

按需求了解 [DeepEval、Inspect AI、Langfuse 等八个项目的适用场景](docs/alternatives.md)。

## 架构与持续集成

```mermaid
flowchart LR
    A[SDK 运行或轨迹导入] --> B[对齐任务与规则]
    B --> C[检查事件和状态]
    C --> D[对照结果]
    D --> E[命令行与集成门禁]
    D --> F[本地工作台]
    F -->|保存| G[(SQLite)]
```

`运行或导入 → 对齐任务与规则 → 按事件评分 → 版本对照 → 工作台 / CI`

[Python SDK](agent_eval/__init__.py)、命令行和本地服务共用评分器。工作台用原生 JavaScript，SQLite 保存数据集版本和任务报告。切换对照组复用已有判定。分组分析可按角色或业务定位用例，有用量记录时显示 P50、P95 和每次成功成本。

```sh
python3 -m agent_eval score examples/messages.json --summary --gate
python3 -m unittest discover -s tests
```

`--gate` 通过返回 `0`，未通过返回 `1`，输入错误返回 `2`。多组实验要求首组之后的全部候选通过。工作台面向单机使用，导入上限 2 MiB。更大的记录可用 CLI 处理。

[pytest 与 JUnit](examples/pytest_gate.py) · [预约超时与重复写入](examples/retry.md) · [开发与打包](CONTRIBUTING.md) · [更新记录](CHANGELOG.md) · [MIT 许可](LICENSE)


[模型与裁判](docs/models.md) · [接口速查](docs/reference.md) · [分享汇总](docs/sharing.md) · [路线图](ROADMAP.md) · [问题反馈](.github/ISSUE_TEMPLATE/bug_report.md) · [引用](CITATION.cff)
