# ![Agent Eval Studio](docs/assets/banner.svg)

[快速开始](#第一次评测) · [看真实实验](benchmarks/field/README.md#中文) · [在线演示](https://agent-eval-studio-demo.tut65069.chatgpt.site) · [使用手册](项目总览.md) · [参与贡献](CONTRIBUTING.md#first-contribution) · [English](README.md)

**Agent Eval Studio 是一款开源的 AI 评测工具。** 你可以用同一批题，测试单个模型、一个智能体（Agent），也可以测试多个智能体一起做事的效果。换了模型、改了提示词、加了帮手，哪些题做对了，哪些反而做错了？点开一道题，就能看到每一步发生了什么。

## 为什么用 Agent Eval Studio？

两个智能体一起审查代码。第一个数文件，第二个核对。最后报告写着「有 2 个测试文件改过」。第一个也数出了 2 个，还是它只数到 1 个，靠第二个纠正了？

Studio 把**工具返回的记录、第一个智能体交给下一个的答案、最终报告**放在一起。你可以单独检查每一步。即使最后答对了，也能点开中间出错的那一步，看到当时传了什么。改完再跑一次，就知道问题还在不在。

[![在工作台里对比两次运行，点开出错的步骤](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

## 能做什么？

| 你想知道 | 在哪里看 |
| --- | --- |
| 新版本修好了哪些题，又弄错了哪些？ | 在「对比实验」[逐题看新旧结果](docs/assets/matrix-zh.jpg)。 |
| 两个智能体从哪一步开始理解得不一样？ | 在「链路追踪」[看双方发了什么、调用了什么工具](docs/lineage.md)。 |
| 加一个智能体值得吗？ | [比较单独做、接力做和分头做的效果](docs/value.md#中文指南)。「总览看板」会列出通过数。提供了耗时、用量和费用，也能一起看。 |
| 怎么重测上次做错的题？ | 在「总览看板」点「查看未通过的用例」，[把选好的题存成数据集](docs/workbench.md)。让新版智能体再做一遍，导入新结果。 |
| 怎么试一句新提示词？ | 打开「更多工具」，在「提示词管理」里[保存不同写法](docs/prompt-library.md)，到「在线调试」里[发给模型试一次](docs/playground.md)。 |
| 怎么复核自动评分？ | 在「对比实验」选好要看的那组结果。打开「更多工具 → 人工标注」，[先自己打分，再对照系统评分](docs/annotation.md)。 |

## 和其他开源工具怎么选？

| 工具 | 适合做什么 | Studio 方便你多看哪一步 |
| --- | --- | --- |
| [DeepEval](https://deepeval.com/docs/metrics-tool-correctness) · [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) | 检查调用了哪些工具，传了什么参数 | 工具找对了资料，第一个智能体有没有把关键信息说错？ |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments) · [Phoenix](https://arize.com/docs/phoenix/learn/compare-experiments) | 记录执行过程，对比多次实验 | 把一次出错的记录存成测试，以后在本机检查同样的问题。 |
| [Inspect AI](https://inspect.aisi.org.uk/multi-agent.html) · [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) · [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | 组织评测任务，检查回答、检索结果或工具调用 | 两个任务可以换顺序做，但交接前必须先查权限。可以[只检查有先后要求的步骤](benchmarks/tool_handoff/README.md)。 |

**最后答对了，前面也都对吗？** 我们用本机的 Qwen3-4B 跑了 60 道阅读题和 60 道统计代码改动的题。在 LangGraph 的 120 次任务中，有 9 次工具调用和最终答案都通过了检查，第一个智能体却传错了答案。CrewAI 跑同一批题，有 1 次出现这种情况。

Studio 能直接指出传错答案的那一步。让 DeepEval 和 OpenEvals 也检查第一份答案，三者的判断完全一致。[看逐题记录和复现方法](benchmarks/field/README.md#中文) · [对比 11 个项目](docs/alternatives.md#中文选型)

## 第一次评测

### 先在本机试一次

准备 Python 3.10 或更新版本。按下面的命令下载源码，也可以从 [v0.6.0 下载页](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) 取源码 ZIP，解压后在项目目录里只运行最后两行。这个示例不用装其他包，也不用 API 密钥。

```sh
git clone https://github.com/charles-ycg/agent-eval-studio.git
cd agent-eval-studio
python3 -m agent_eval score --example handoff --summary
python3 -m agent_eval serve --db :memory:
```

打开[取件示例](http://127.0.0.1:8765/?example=handoff)，选 `HO-01`，点「对比步骤」。看新版的第 2 步和第 4 步，申请取件的单号是 `R-17`，收到的回执却写着 `R-42`。这就是命令行里 `binding (fail) #2 #4` 的意思。再看 `HO-02`，两张回执到达的顺序变了，单号都能对上，所以通过。

上面的命令会在退出时清空本次记录。想保留记录，删掉 `--db :memory:` 再启动。[安装与排错](docs/start.md) · [用 Docker 启动](docs/container.md) · [跟着示例排查](docs/review.md)

### 用自己的 API 密钥试一题

另开终端，进入同一目录。先核对[模型和服务地址](docs/providers.md)。等终端提示后再粘贴密钥，屏幕上不会显示。下面的命令最多向 OpenAI 发一次请求，可能收费。

```sh
mkdir -p runs
EVAL_MODEL_URL=https://api.openai.com/v1/chat/completions \
EVAL_MODEL_NAME=gpt-5.4-mini EVAL_MODEL_PROTOCOL=openai \
python3 -m agent_eval model run studio-mini --ask-key --limit 1 --max-requests 1 --output runs/first.json &&
python3 -m agent_eval model score runs/first.json --summary --lang zh
```

打开「更多工具 → [基模评测](http://127.0.0.1:8765/models)」，导入 `runs/first.json`，就能看模型的原话和评分理由。给已保存的回答重新打分，不会再次请求模型。[换服务商或使用本机模型](docs/model-evaluation.md#one-request)

## 基模评测

想单独测模型，可以从[两组已保存的 Qwen 回答](docs/assets/models-zh.jpg)开始。也可以导入自己的题目和回答，或从 [GSM8K、MMLU、CMMLU、C-Eval 等公开题库](docs/model-benchmarks.md)选题。

- **答对了吗？** 把模型的回答和标准答案逐题对照。答错了、没按要求写、请求失败，会分开列出。
- **选择题更偏向哪一项？** 看模型给 A、B、C、D 各打了多少分。即使它没直接回答一个字母，也能看出它更倾向于选哪一项。
- **读到半句，能猜到下文吗？** 比如读到「太阳从东方」，模型觉得后面接「升起」的可能性有多大？用同一段原文、同一种分词方式逐步比较，就能看出哪个模型更擅长预测下文。

后两项需要[每个选项或字词的得分](docs/model-evaluation.md)。如果只有聊天记录和参考答案，可以先做第一项。

## 还可以这样试

- [让鹈鹕骑自行车送信](examples/datasets/README.md)。把题目交给不同模型，遮住名字再看作品。鹈鹕的脚真的踩到了踏板吗？
- [让两个智能体先读，再请第三个汇总](benchmarks/team_model/README.md)。打开[团队示例](http://127.0.0.1:8765/?example=team)里的 `parallel → NOTE-1`，看看前两位都答对了，第三位为什么选错。
- [用 Codex CLI 比较新旧模型](docs/cli-compare.md)。用同一组 12 道中英文开发题测试两个版本。默认只列出要做的题，实际运行可能消耗额度。

## 接入自己的智能体

下面的例子可以直接用 Python 运行。第一个智能体指定要查的构建编号，第二个负责查结果。把查询部分换成自己的程序，就能沿用这两条检查。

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

第一次运行，两项都通过。把 `target = build` 改成 `target = "latest"` 再试。两次构建都失败了，所以最后的回答一样。第一条检查却能发现，第二个智能体查的是最新一次构建，漏掉了指定的 `B-42`。[用 Python 比较两个版本](项目总览.md#比较两个实现)

## 能接哪些模型和框架？

| 已有的工具 | 怎么接入 |
| --- | --- |
| 本机模型 | 用 [MLX LM](docs/models.md) 跑过 Qwen。也用 [SmolLM2](docs/model-evaluation.md#perplexity) 比较过各选项的得分，测过模型预测下文的能力。 |
| 模型 API | 可用 OpenAI Chat Completions、Responses、Anthropic Messages 和 Gemini。另有 [DeepSeek、Kimi、Qwen、GLM、MiniMax 配置示例](docs/providers.md)。接口测试使用模拟回复，各家线上服务需要自行验证。 |
| LangGraph、CrewAI | [两套框架都实际调用了本机模型](benchmarks/field/README.md#中文)。也可以[导入自己的执行记录](docs/format.md#轨迹转换)。 |
| 其他框架 | 有 [AgentScope](integrations/agentscope/README.md)、[AutoGen](integrations/autogen/README.md)、[OpenAI Agents SDK](integrations/openai_agents/README.md)、[Spring AI](integrations/spring-ai/README.md) 和 [OpenTelemetry](integrations/opentelemetry/README.md) 的转换示例，演示如何把记录交给 Studio。 |

## 技术架构

[![看模型答得对不对、操作做得对不对、团队配合得好不好、实际任务有没有完成](docs/assets/architecture-zh.svg)](docs/architecture.md#中文导读)

[评测中心](http://127.0.0.1:8765/?view=evaluations)有四个入口，分别测模型、单个智能体、多个智能体和已经发生的线上任务。网页、命令行和 Python 程序用同一套规则打分。

检查线上任务时，先去掉敏感信息，再导入操作记录和系统里保存的结果。比如智能体说「下单成功」，你可以核对订单系统里究竟有几笔订单。Studio 在本地读取这些记录，不会替你访问线上系统。

[看看每一步怎么打分](docs/metrics.md) · [自己写检查规则](docs/format.md) · [把实验交给别人复查](docs/sharing.md)

[引擎架构与扩展](docs/architecture.md#共享评分引擎) · [接口速查](docs/reference.md) · [报告分享](docs/sharing.md) · [安全](SECURITY.md) · [路线图](ROADMAP.md) · [更新记录](CHANGELOG.md) · [数据与授权](docs/provenance.md) · [MIT](LICENSE)

[![0.6.0 · Python 3.10+ · MIT · CI 工作流](docs/assets/status.svg)](.github/workflows/test.yml)
