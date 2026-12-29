# ![Agent Eval Studio](docs/assets/banner.svg)

[Quick start](#quick-start) · [Demo](https://agent-eval-studio-demo.tut65069.chatgpt.site) · [Docs](README.en.md) · [Contribute](CONTRIBUTING.md#first-contribution) · [中文](README_CN.md)

**Agent Eval Studio is an open-source framework and visual workbench for evaluating LLMs, agents, and multi-agent teams.**

Does adding a reviewer help? Compare success rates, latency, and token use on the same tasks. Trace failures through handoffs, tool calls, and final states.

## Quick start

Run offline from the [source root](docs/start.md) with Python 3.10+. No API key or extra packages required.

```sh
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval serve --lang en --db :memory:
```

Open `HO-01` in the [workbench](http://127.0.0.1:8765/?example=handoff&lang=en). Both calls reported success, but step 2 requested `R-17` and its receipt at step 4 says `R-42`. The CLI points to these events with `binding (fail) #2 #4`.

[Walk through the case](docs/review.md) · [Install the CLI](docs/start.md) · [Docker Compose](docs/container.md)

[![Replay a handoff check in the workbench. Open the interactive demo.](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

## See what changed

| Evaluate | Start here |
| --- | --- |
| **A team** | [Compare a single agent with sequential and parallel teams](docs/value.md). Follow information across handoffs and measure the extra time and tokens. |
| **An agent** | [Connect your agent](#connect-your-agent) or [import traces](docs/format.en.md#import-an-existing-trace). Check tool arguments, receipts, and the resulting state. |
| **A model** | [Compare answers](#evaluate-a-model) and separate wrong answers from formatting errors and failed requests. Measure label likelihood, token loss, or perplexity independently. |

Select a regression in the [matrix](docs/assets/matrix.jpg) and open [Compare traces](docs/assets/traces.jpg). Follow messages and call IDs on both sides. [Match each receipt to its request](docs/lineage.md) even when parallel calls finish out of order.

- **Did another agent help?** Open `NOTE-1` in the `parallel` column of the [team example](http://127.0.0.1:8765/?example=team&lang=en). Both readers were right. The editor received both recommendations and still chose the wrong answer. [Inspect gains and costs](benchmarks/team_model/README.md)
- **What should block a release?** Define [checks](docs/format.en.md#write-checks) for critical tasks. Run `compare --gate` or [pytest](examples/pytest_gate.py) in CI to stop on failures or insufficient evidence.

## Evaluate a model

Compare two local Qwen runs in [Models](http://127.0.0.1:8765/models?lang=en) or score your own JSON or JSONL files. In the [recorded example](docs/assets/models.jpg), both models chose B. Only one followed the instruction to return a single letter.

**Source preview** · Use this checkout for the `model` commands. The v0.5.0 release predates them.

```sh
python3 -m agent_eval model score --summary
python3 -m agent_eval model ppl
python3 -m agent_eval model list
```

[Public datasets](docs/model-benchmarks.md) include GSM8K, MMLU, CMMLU, C-Eval validation, binary-choice TruthfulQA, and two BBH tasks. Fetch them on demand and verify each file against its pinned digest. [Generated answers, label likelihood, and reference-text perplexity](docs/model-evaluation.md) use separate protocols.

## Connect your agent

This local example models a handoff. The planner specifies a build and the reviewer looks up its status. Replace the lookup with your agent and keep the two checks.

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

Both checks pass. Change `target = build` to `target = "latest"`. Both builds failed, so the reply stays the same. Only the `target` check catches the wrong lookup. [Compare two implementations in Python](docs/format.en.md#compare-two-versions)

## Call a model API

Use [`model run`](docs/model-evaluation.md) for direct answers, [`record`](docs/models.md) for multi-turn conversations, or [run one model as a single agent and two teams](docs/team-api.md). New requests may incur charges. Replay existing runs offline.

| Integration | What we verified |
| --- | --- |
| [Local models](docs/models.md) | MLX LM runs with 4-bit Qwen2.5-0.5B-Instruct and Qwen3-0.6B for generated answers and [pretrained SmolLM2-135M](docs/model-evaluation.md#perplexity) for label likelihood and perplexity. |
| [Hosted APIs](docs/providers.md) | Non-streaming OpenAI Chat Completions, Responses, Anthropic Messages, and Gemini `generateContent`. Compatible endpoint examples for DeepSeek, Kimi, Qwen, GLM, and MiniMax. Protocol tests use simulated responses. |
| [LangGraph](integrations/langgraph/parallel/README.md) · [AgentScope](integrations/agentscope/README.md) | Import local graph state or messages. [LangGraph Swarm](integrations/swarm/README.md) also includes a routing experiment with real models. |
| [CrewAI](integrations/crewai/README.md) · [AutoGen](integrations/autogen/README.md) · [OpenAI Agents SDK](integrations/openai_agents/README.md) | Import events from working examples that use scripted model replies. |
| [Spring AI](integrations/spring-ai/README.md) · [OpenTelemetry](integrations/opentelemetry/README.md) | Convert Java message objects and linked spans, respectively. The examples use synthetic messages or scripted roles. |
| [Semantic judges](docs/models.md#optional-remote-judge--可选远程裁判) | Optional Python callback or a separate HTTPS judge. [Check agreement with human labels](examples/agreement.md) |

## Reproduce the comparisons

| Question | Experiments and guides |
| --- | --- |
| What does teamwork change? | [One agent vs. a team](benchmarks/team_model/README.md) · [Change a handoff and observe the final decision](benchmarks/handoff_effect/README.md) |
| Which steps must run in order? | [Studio, AgentEvals, and DeepEval on the same tasks](benchmarks/tool_handoff/README.en.md) · [648 interleaved traces](benchmarks/scoreboard/README.md) |
| How do I choose a method? | [13 evaluation dimensions](docs/metrics.en.md) · [Runnable counterexamples](benchmarks/dimensions/README.md) · [Compare Inspect AI, Langfuse, Ragas, and other tools](docs/alternatives.md#where-to-start) |

## Architecture

The Python SDK, CLI, and workbench share a scoring engine. The browser uses plain JavaScript. SQLite stores the trace datasets and tasks you save. Model previews are temporary. Keep the raw runs for rescoring.

[![Capture, aligned scoring, and evidence review](docs/assets/architecture-en.svg)](docs/architecture.md)

[Architecture and extensions](docs/architecture.md) · [API reference](docs/reference.md) · [Share reports](docs/sharing.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Data and credits](docs/provenance.md) · [MIT](LICENSE)

[![0.5.0 · Python 3.10+ · MIT · CI workflow](docs/assets/status.svg)](.github/workflows/test.yml)
