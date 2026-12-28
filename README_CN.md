# <img src="agent_eval/ui/logo.svg" width="36" height="36" alt="" align="absmiddle"> Agent Eval Studio

[![0.5.0 · Python 3.10+ · MIT · CI 工作流](docs/assets/status.svg)](.github/workflows/test.yml)　[English](README.md)

**Agent Eval Studio 是面向 Agent 工作流可靠性与回归测试的开源评测框架及可视化平台，重点关注多智能体协作。**

用 Python 接入自己的智能体，或导入已有的执行轨迹。在同一批任务上对比单个智能体、串行团队和并行团队，看协作如何影响任务质量、耗时和费用。

[快速开始](#第一次评测) · [观看演示](docs/assets/walkthrough-zh.gif) · [接入自己的智能体](#接入自己的智能体) · [模型 API](#调用模型-api) · [使用手册](项目总览.md) · [参与贡献](CONTRIBUTING.md#first-contribution) · [在线体验](https://agent-eval-studio-demo.tut65069.chatgpt.site)

[![30 秒交接评测回放（英文界面）](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

[![从智能体或已有轨迹，到用例对齐、评分取证和报告复核](docs/assets/architecture-zh.svg)](docs/architecture.md)

- **核对任务结果**　检查最终回复和实际状态，确认工具操作是否成功、是否作用于正确的对象。
- **定位交接错误**　在协作图上回放任务，沿着消息和工具调用查看每个智能体收到了什么、做了什么。
- **验证版本改动**　逐项对比修复与退化，统计多次运行的稳定性和 Token 用量，把关键检查接入 CI。

## 第一次评测

用 Python 3.10 及以上版本回放已采集的实验。只用标准库，无需下载模型或配置密钥。

```sh
git clone https://github.com/charles-ycg/agent-eval-studio.git
cd agent-eval-studio
python3 -m agent_eval compare --example team --summary
python3 -m agent_eval serve --db :memory:
```

[打开工作台](http://127.0.0.1:8765/?example=team)。示例中包含失败任务，门禁会显示拦截。按 Ctrl+C 停止服务。去掉 `--db :memory:` 可保留已保存的数据集和任务。

[安装命令行](docs/start.md) · [Docker Compose](docs/container.md) · [七个离线示例](docs/demo.md)

## 看懂差异

[![工作台展示版本对比、用例筛选、判分证据和多智能体协作回放](docs/assets/workbench.jpg)](docs/assets/walkthrough-zh.gif)

从[实验矩阵](docs/assets/matrix-zh.jpg)找到发生变化的任务。点击单元格查看相关事件，进入[双轨对照](docs/assets/traces-zh.jpg)核对两个版本在同一检查项上的表现。通过[任务历史](docs/start.md#compare-two-saved-runs--跨任务对比)复用原始判定，无需重新调用裁判。

| 评测对象 | 评测方法 |
| --- | --- |
| 团队表现 | [按任务配对](docs/value.md)，分别统计修复、退化和证据不足的用例，对照资源消耗。 |
| 协作过程 | 沿[事件关联](docs/lineage.md)查看任务分派、并行处理与重试。通过[改变交接内容](benchmarks/handoff_effect/README.md)检验它对结果的影响。 |
| 工具与状态 | [按调用编号配对请求和回执](docs/review.md)，再独立核对最终状态。 |
| 发布质量 | 指定关键检查项，在 CI 里用 `compare --gate` 或 [pytest](examples/pytest_gate.py) 拦截不合格的版本。 |

[13 个评测维度](docs/metrics.md) · [可运行的指标与反例](benchmarks/dimensions/README.md) · [导入已有轨迹](docs/format.md#轨迹转换)

## 接入自己的智能体

先用一个本地函数模拟两个角色。规划者让审查者检查构建 `B-42`。它和最新构建 `latest` 恰好都失败了，只核对最终回复就发现不了查错对象的问题。

```python
from agent_eval import report, run_cases

def agent(session):
    def run(turn):
        build = turn["text"]
        ref = session.emit("handoff", "Inspect", {"build": build}, agent="Planner")
        target = build
        session.emit("tool", "get_build", {"build": target}, agent="Reviewer", parents=[ref])
        return {"B-42": "failed", "latest": "failed"}[target]
    return run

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
print([(c["id"], c["status"]) for c in result["checks"]])
```

初次运行两项都通过。把 `target = build` 改为 `target = "latest"` 再跑，只有 `target` 失败，证据指向事件 #2 和 #3。实际接入时，把查询逻辑替换为自己的智能体，用 [`session.emit`](docs/format.md) 记录真实动作。[比较两个实现](项目总览.md#比较两个实现)

## 调用模型 API

按[供应商指南](docs/providers.md)设置 `EVAL_MODEL_URL`、`EVAL_MODEL_NAME` 和 `EVAL_MODEL_PROTOCOL`。托管服务还需注入 `EVAL_MODEL_KEY`。下面让单体、串行团队和并行团队各做同一道题。**最多请求 6 次，托管调用可能计费。**

```sh
mkdir -p runs
python3 -m examples.team_api --limit 1 > runs/team-run.json
python3 -m agent_eval compare runs/team-run.json --summary
```

只有采集命令会发出请求。也可直接[离线回放已有结果](docs/team-api.md)，或在 Python 中使用 [`chat` 与 `record`](docs/models.md)。

### 模型与框架

| 入口 | 能运行什么 | 验证范围 |
| --- | --- | --- |
| [本机模型](docs/models.md) | `chat` 单次请求，`record` 采集可重评的对话 | 本机 MLX LM 服务实跑 Qwen2.5-0.5B-Instruct 和 Qwen3-0.6B，均为 4 位量化 |
| [托管 API](docs/providers.md) | OpenAI Chat Completions 与 Responses、Anthropic Messages、Gemini `generateContent`，以及 DeepSeek、Kimi、Qwen、GLM、MiniMax 的兼容接口 | 非流式文本。模拟响应验证协议，未实测托管服务 |
| [LangGraph 1.3.6](integrations/langgraph/parallel/README.md) · [AgentScope 1.0.21](integrations/agentscope/README.md) | 导入图状态或消息 | 本机运行图和流水线，[LangGraph Swarm](integrations/swarm/README.md) 另有真实模型路由实验 |
| [CrewAI 1.15.54](integrations/crewai/README.md) · [AutoGen 0.7.5](integrations/autogen/README.md) · [OpenAI Agents SDK 0.30.0](integrations/openai_agents/README.md) | 从示例工作流导出事件 | 框架真实执行，模型按脚本答复 |
| [Spring AI 1.1.8](integrations/spring-ai/README.md) | 导出 Java 消息 | 真实消息对象，内容为合成样例 |
| [OpenTelemetry 1.46.2](integrations/opentelemetry/README.md) | 把关联的 Span 转成交接记录 | 两个读者和一个编辑按脚本运行，由 SDK 本机采集，无需部署收集器 |
| [可选裁判](docs/models.md) | Python 回调或 HTTPS Chat Completions 裁判 | 与被测模型分开配置。[核对标注一致性](examples/agreement.md) |

## 框架选型

按要回答的问题选择工具。[依据与范围](docs/alternatives.md) · [同一批 12 个任务的实测对照](docs/alternatives.md#measured-results)

| 工具 | 适合评测什么 | 如何查看结果 |
| --- | --- | --- |
| **Agent Eval Studio** | 多一个角色，哪些任务修好了，哪些退化了？ | 逐题对照、交接检查和事件回放 |
| DeepEval | 工具参数、输出与接手的智能体 | Python 指标与测试报告 |
| Inspect AI | 包含智能体、工具和沙盒的任务 | 评分器与 Inspect View |
| Langfuse | 智能体与工具的调用记录 | 轨迹视图与实验对照 |
| Ragas | 检索质量、工具顺序与参数 | 指标与数据集实验 |
| AgentBench | 智能体在交互环境中的表现 | 按任务查看基准结果 |
| Promptfoo | 提示词、模型与工具顺序变更 | 断言与配置对照 |

以 [12 条工单的对照实验](benchmarks/tool_handoff/README.md)为例，两次独立查询可以换序（`C04`），但不能先转接再授权（`C05`）。严格顺序匹配会拒绝两者，忽略顺序则都会放过。Studio 按任务依赖检查，让 `C04` 通过，并指出 `C05` 在事件 #4 提前转接。

## 复现实验

```sh
python3 -m agent_eval analyze --example team --baseline single --candidate parallel
```

**单体与并行团队对照**　在本机 Qwen3 实验中，两组各答对 12 题中的 2 题。团队修复了 `CODE-2`，却在 `NOTE-1` 上退化，多调用了 24 次模型，多用 1,938 个输入 Token。打开**实验矩阵**，选择 `parallel` 列的 `NOTE-1`，进入**双轨对照**。两位读者都判断正确，编辑收到了两条建议，最终却选了 A，正确答案是 D。该实验未记录耗时和费用。

- [单体、串行与并行团队](benchmarks/team_model/README.md)保留 **12 道自建题**的 72 条 Qwen3 轨迹，含选项顺序对照。[改编自 BIG-Bench Hard 的 64 题](benchmarks/public_tasks/study.md)按原选项顺序分别通过 17、15、16 题。两个实验都不足以推断团队普遍占优。
- [改变交接内容](benchmarks/handoff_effect/README.md)。72 次修改读者建议都改变了归并者的选项分数，最终选项却一次也没变。把选项倒序排列后，`NOTE-1` 的答案变了。
- [648 条交错调用轨迹](benchmarks/scoreboard/README.md)对比四种交接检查方法。按编号关联的规则与手写逐次检查都符合全部样例标签。[查看 AgentEvals 和 DeepEval 七种配置的结果](benchmarks/tool_handoff/table.md)。
- [τ²-Bench](benchmarks/tau2/README.md)展示只看最终状态为什么会漏掉必要转接。[一致性实验](benchmarks/agreement/README.md)用公开人工标注复核既有裁判结果。

## 技术架构

Python 负责执行与评分，原生 JavaScript 工作台读取同一份报告，SQLite 存储已保存的数据集和任务。工作台输入上限为 2 MiB，更大的文件可用命令行处理。[系统架构](docs/architecture.md) · [SDK、CLI 与 HTTP](docs/reference.md) · [扩展规则](docs/format.md#检查规则)

[首次贡献](CONTRIBUTING.md#first-contribution) · [反馈问题](.github/ISSUE_TEMPLATE/bug_report.md) · [安全](SECURITY.md) · [规划](ROADMAP.md) · [更新记录](CHANGELOG.md) · [数据来源](docs/provenance.md) · [引用](CITATION.cff) · [MIT](LICENSE)
