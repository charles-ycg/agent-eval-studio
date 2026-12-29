# ![Agent Eval Studio](docs/assets/banner.svg)

[快速开始](#第一次评测) · [在线演示](https://agent-eval-studio-demo.tut65069.chatgpt.site) · [文档](项目总览.md) · [贡献](CONTRIBUTING.md#first-contribution) · [English](README.md)

**Agent Eval Studio 提供开源框架和可视化工作台，帮你评测大语言模型、单个 Agent 和多智能体团队。**

给团队加一个审核者，能减少多少错误？用同一批任务比较成功率、耗时和 Token 用量。点开失败样本，对照两次运行的交接消息、工具调用和最终状态。

## 第一次评测

在[源码根目录](docs/start.md)用 Python 3.10+ 离线运行。示例只用标准库，无需密钥。

```sh
python3 -m agent_eval score --example handoff --summary
python3 -m agent_eval serve --db :memory:
```

在[工作台](http://127.0.0.1:8765/?example=handoff)打开 `HO-01`。两次调用都显示成功，但第 2 步请求的是 `R-17`，第 4 步的回执却写着 `R-42`。命令行的 `binding (fail) #2 #4` 就指向这两步。

[跟着示例排查](docs/review.md) · [安装 CLI](docs/start.md) · [Docker Compose](docs/container.md)

[![交接检查的实际操作回放，点击打开在线演示](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

## 看懂差异

| 评测对象 | 从这里开始 |
| --- | --- |
| **团队协作** | [对比单体、串行和并行协作](docs/value.md)，追踪信息在哪次交接时发生变化，比较耗时和 Token 用量。 |
| **单个 Agent** | [接入自己的智能体](#接入自己的智能体)或[导入已有轨迹](docs/format.md#轨迹转换)，核对调用参数、工具回执和实际状态。 |
| **模型** | [比较同一批题的回答](#基模评测)，区分答错、格式不符和请求失败。也可单独测选项似然、原文损失与困惑度。 |

在[实验矩阵](docs/assets/matrix-zh.jpg)选择一个发生退化的任务，打开[双轨对照](docs/assets/traces-zh.jpg)。沿着消息和调用编号查看两个版本的执行过程。即使请求并行发出、回执乱序到达，也可以[逐笔核对](docs/lineage.md)。

- **多加一个角色值得吗？** 在[团队示例](http://127.0.0.1:8765/?example=team)中查看 `parallel` 列的 `NOTE-1`。两位读者都判断正确，编辑收到两份建议后却选错了答案。[查看这次实验的收益与成本](benchmarks/team_model/README.md)
- **哪些错误会阻止发布？** 为关键任务定义[验收规则](docs/format.md#检查规则)。在 CI 中使用 `compare --gate` 或 [pytest](examples/pytest_gate.py)，失败和证据不足都会拦截。

## 基模评测

打开[基模评测](http://127.0.0.1:8765/models)，对照两套本机 Qwen 的回答，也可以导入自己的 JSON 或 JSONL 文件。[这道题](docs/assets/models-zh.jpg)中，两个模型都选了 B，但只有一个遵守了「只返回一个字母」的要求。

**源码预览** · 下列 `model` 命令需要本版本源码。已发布的 v0.5.0 不含此功能。

```sh
python3 -m agent_eval model score --summary --lang zh
python3 -m agent_eval model ppl
python3 -m agent_eval model list
```

可[导入公开题集](docs/model-benchmarks.md)，包括 GSM8K、MMLU、CMMLU、C-Eval 验证集、TruthfulQA 双选题和两个 BBH 子任务。按需下载，导入时校验文件。[直接答题、选项似然和原文困惑度](docs/model-evaluation.md)分别计分。

## 接入自己的智能体

用一个本地函数模拟交接。规划者指定构建号，审核者查询构建状态。把查询逻辑换成自己的 Agent，也可以沿用这两条检查。

```python
from agent_eval import report, run_cases

def agent(session):
    def reply(turn):
        build = turn["text"]
        ref = session.emit("handoff", "Inspect", {"build": build}, agent="Planner")
        target = build
        session.emit("tool", "get_build", {"build": target}, agent="Reviewer", parents=[ref])
        return {"B-42": "failed", "latest": "failed"}[target]
    return reply

case = {
    "id": "CI-1", "title": "Inspect a build", "group": "CI",
    "turns": [{"text": "B-42"}],
    "checks": [
        {"id": "target", "label": "Same build", "kind": "same", "path": "data.build",
         "where": {"type": "handoff"}, "then": {"name": "get_build"}},
        {"id": "reply", "label": "Build status", "kind": "equals",
         "where": {"type": "answer"}, "path": "data.text", "value": "failed"},
    ],
}
result = report(run_cases([case], agent))["rows"][0]["candidate"]
print([(check["id"], check["status"]) for check in result["checks"]])
```

首次运行两项都通过。把 `target = build` 改成 `target = "latest"`。两个构建恰好都失败了，最终回答没变，只有 `target` 检查指出查错了对象。[用 Python 比较两个实现](项目总览.md#比较两个实现)

## 调用模型 API

用 [`model run`](docs/model-evaluation.md) 让模型直接答题，用 [`record`](docs/models.md) 采集多轮对话，或[让同一个模型分别扮演单体、串行和并行团队](docs/team-api.md)。新请求可能产生费用，回放已有记录无需联网。

| 接入方式 | 已验证的范围 |
| --- | --- |
| [本机模型](docs/models.md) | 用 MLX LM 实测 4 位量化的 Qwen2.5-0.5B-Instruct 和 Qwen3-0.6B 答题，用[预训练模型 SmolLM2-135M](docs/model-evaluation.md#perplexity) 测选项似然和困惑度。 |
| [托管 API](docs/providers.md) | 支持非流式 OpenAI Chat Completions、Responses、Anthropic Messages 和 Gemini `generateContent`。提供 DeepSeek、Kimi、Qwen、GLM、MiniMax 兼容接口示例。协议使用模拟响应验证。 |
| [LangGraph](integrations/langgraph/parallel/README.md) · [AgentScope](integrations/agentscope/README.md) | 导入本机图执行状态或消息。[LangGraph Swarm](integrations/swarm/README.md) 另含真实模型路由实验。 |
| [CrewAI](integrations/crewai/README.md) · [AutoGen](integrations/autogen/README.md) · [OpenAI Agents SDK](integrations/openai_agents/README.md) | 从实际运行的示例流程导入事件。模型按脚本答复。 |
| [Spring AI](integrations/spring-ai/README.md) · [OpenTelemetry](integrations/opentelemetry/README.md) | 分别转换 Java 消息对象和关联的 Span。使用合成消息或脚本角色。 |
| [语义裁判](docs/models.md#optional-remote-judge--可选远程裁判) | 可选 Python 回调或独立的 HTTPS 裁判。[与人工标注核对](examples/agreement.md) |

## 复现实验

| 想验证的问题 | 可复现的材料 |
| --- | --- |
| 协作到底改变了什么？ | [单体与团队](benchmarks/team_model/README.md) · [改变交接内容，观察最终决策](benchmarks/handoff_effect/README.md) |
| 哪些步骤必须按顺序执行？ | [同一批任务上比较 Studio、AgentEvals 和 DeepEval](benchmarks/tool_handoff/README.md) · [648 条交错调用轨迹](benchmarks/scoreboard/README.md) |
| 如何选择评测方法？ | [13 个维度与指标](docs/metrics.md) · [可运行的反例](benchmarks/dimensions/README.md) · [与 Inspect AI、Langfuse、Ragas 等工具横向对照](docs/alternatives.md#中文选型) |

## 技术架构

Python SDK、CLI 和工作台共用评分逻辑。前端使用原生 JavaScript，用户保存的轨迹数据集和任务存入 SQLite。基模页只做本地预览，重新评分时请保留原始运行文件。

[![从工作流采集到逐题评分与轨迹复核](docs/assets/architecture-zh.svg)](docs/architecture.md)

[架构与扩展](docs/architecture.md) · [接口速查](docs/reference.md) · [报告分享](docs/sharing.md) · [安全](SECURITY.md) · [路线图](ROADMAP.md) · [更新记录](CHANGELOG.md) · [数据与授权](docs/provenance.md) · [MIT](LICENSE)

[![0.5.0 · Python 3.10+ · MIT · CI 工作流](docs/assets/status.svg)](.github/workflows/test.yml)
