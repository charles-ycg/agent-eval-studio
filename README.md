# ![Agent Eval Studio](docs/assets/banner.svg)

[Quick start](#quick-start) · [Real runs](benchmarks/field/README.md) · [Demo](https://agent-eval-studio-demo.tut65069.chatgpt.site) · [Docs](README.en.md) · [Contribute](CONTRIBUTING.md#first-contribution) · [中文](README_CN.md)

**Agent Eval Studio is an open-source tool for testing models, agents and teams of agents.** Run the same tasks before and after a change. See which tasks improved, which broke and what happened at each step.

## Why Agent Eval Studio?

Two agents review a code change. One counts the files, the other checks the count. Their report says two test files changed. Did both agents count two, or did the first agent miss a file and the reviewer catch it?

Studio puts **the recorded tool results, the messages between agents and the final answer** side by side. Set a check for each step. Even when the task passes, you can open the step where an agent gave the wrong information and see what it said. Rerun the task after a fix to see if the error returns.

[![Compare two runs and open the steps behind a failed check](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

## What can you do?

| Question | Where to look |
| --- | --- |
| What did a new version fix or break? | [Compare the same cases side by side](docs/assets/matrix.jpg) in Experiments. |
| Where did the agents disagree? | Open Traces to [inspect messages and tool calls](docs/lineage.md). |
| Was another agent worth it? | [Compare one agent, a relay and a parallel team](docs/value.md). Overview shows pass counts, plus time, tokens and costs when recorded. |
| How do I retest last week's failures? | In Overview, click **View cases that didn’t pass**. [Save selected cases as a dataset](docs/workbench.md). Run the updated agent on them and import the new records. |
| Can I try a different prompt? | Under More tools, [save versions in Prompts](docs/prompt-library.md) and [try a request in Playground](docs/playground.md). |
| How do I check automatic scores? | Select the current run in Experiments. Open More tools → Annotation to [rate the answers before you see the scores](docs/annotation.md). |

## How does it compare?

| Tool | Common use | What to look for in Studio |
| --- | --- | --- |
| [DeepEval](https://deepeval.com/docs/metrics-tool-correctness) · [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) | Check calls and arguments against a reference | Even if the lookup was right, did the first agent pass along the right fact? |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments) · [Phoenix](https://arize.com/docs/phoenix/learn/compare-experiments) | Record traces and compare experiments | Turn a failed run into a test you can repeat locally. |
| [Inspect AI](https://inspect.aisi.org.uk/multi-agent.html) · [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) · [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) | Run evaluations, check responses, retrieval or tool use | [Require a permission check before a handoff](benchmarks/tool_handoff/README.en.md) while allowing independent lookups in either order. |

**When a correct answer hides a mistake.** We ran the same 60 reading questions and 60 change reviews in LangGraph and CrewAI with a local Qwen3-4B model. In 9 LangGraph runs and 1 CrewAI run, the tool and final-answer checks passed even though the first agent gave its teammate the wrong answer.

Studio points to the message where that happened. When we asked DeepEval and OpenEvals to check that message too, all three agreed. [Reproduce the results](benchmarks/field/README.md) · [Compare 11 tools](docs/alternatives.md#where-to-start)

## Quick start

### Run offline without a key

Use Python 3.10 or later. Clone the repository below, or download the [v0.6.0 source ZIP](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) and run the two Python commands in the extracted folder. This example needs no extra packages or API key.

```sh
git clone https://github.com/charles-ycg/agent-eval-studio.git
cd agent-eval-studio
python3 -m agent_eval score --example handoff --summary --lang en
python3 -m agent_eval serve --db :memory: --lang en
```

Open [Parallel pickups](http://127.0.0.1:8765/?example=handoff&lang=en), select `HO-01`, then **Compare traces**. In the candidate run, step 2 requests a pickup for `R-17`. The receipt at step 4 names `R-42`. That's what `binding (fail) #2 #4` points to. In `HO-02` the receipts arrive out of order, but each one matches its request. That case passes.

This session discards its history on exit. Omit `--db :memory:` to keep saved runs. [Install and troubleshoot](docs/start.md) · [Docker Compose](docs/container.md) · [Walk through the case](docs/review.md)

### Try one question with your API key

Open a second terminal in the same directory. Check the [model and service address](docs/providers.md) before pasting your key at the hidden prompt. This example sends at most one request to OpenAI and may incur charges.

```sh
mkdir -p runs
EVAL_MODEL_URL=https://api.openai.com/v1/chat/completions \
EVAL_MODEL_NAME=gpt-5.4-mini EVAL_MODEL_PROTOCOL=openai \
python3 -m agent_eval model run studio-mini --ask-key --limit 1 --max-requests 1 --output runs/first.json &&
python3 -m agent_eval model score runs/first.json --summary
```

Under **More tools → [Models](http://127.0.0.1:8765/models?lang=en)**, import `runs/first.json` to see the reply and why it received that score. Scoring a saved reply makes no new request. [Switch providers or use a local model](docs/model-evaluation.md#one-request)

## Evaluate a model

Start with [two saved Qwen runs](docs/assets/models.jpg), bring your own questions and answers or [select public tasks](docs/model-benchmarks.md) from GSM8K, MMLU, CMMLU, C-Eval and more.

- **Was the answer correct?** Compare replies with the answer key. Separate wrong answers from formatting mistakes and failed requests.
- **Which option did the model prefer?** Compare the scores for A, B, C and D, even if the model never replied with a single letter.
- **Can it predict what comes next?** Given “The sun rises in the”, how likely does the model think “east” is? Compare the scores at each step using the same text and the same way of splitting it into tokens.

The last two checks require [scores for the options or the next pieces of text](docs/model-evaluation.md). With a saved chat alone, start with the first check.

## Experiments to try

- [Ask a pelican to deliver mail by bicycle](examples/datasets/README.md). Hide the model names and compare the drawings. Do the pelican's feet reach the pedals?
- [Ask two agents to read and a third to summarize](benchmarks/team_model/README.md). In the [team example](http://127.0.0.1:8765/?example=team&lang=en), open `parallel → NOTE-1` to see how two correct judgments became a wrong answer.
- [Compare two models in Codex CLI](docs/cli-compare.md) on the same 12 development tasks. The default command only previews the plan. Running it against a model can consume quota.

## Connect your agent

Run this Python example locally. A planner names a build and a reviewer looks up its status. Replace the lookup with your agent to reuse both checks.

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

Both checks pass. Change `target = build` to `target = "latest"` and rerun. Both builds failed, so the final reply stays the same. The first check catches the lookup for the latest build instead of `B-42`. [Compare two implementations in Python](docs/format.en.md#compare-two-versions)

## Models and frameworks

| What you use | How to connect it |
| --- | --- |
| Local models | We ran Qwen with [MLX LM](docs/models.md) and used [SmolLM2](docs/model-evaluation.md#perplexity) to score answer choices and predict text. |
| Model APIs | Use OpenAI Chat Completions, Responses, Anthropic Messages or Gemini. See [settings for DeepSeek, Kimi, Qwen, GLM and MiniMax](docs/providers.md). Protocol tests use simulated replies. Check your provider with one live question. |
| LangGraph and CrewAI | [Both frameworks ran real local inference](benchmarks/field/README.md). You can also [import your own records](docs/format.en.md). |
| Other integrations | Convert records with examples for [AgentScope](integrations/agentscope/README.md), [AutoGen](integrations/autogen/README.md), [OpenAI Agents SDK](integrations/openai_agents/README.md), [Spring AI](integrations/spring-ai/README.md) and [OpenTelemetry](integrations/opentelemetry/README.md). |

## Architecture

[![How Studio checks answers, agent actions, teamwork and actual outcomes](docs/assets/architecture-en.svg)](docs/architecture.md)

[Evaluations](http://127.0.0.1:8765/?view=evaluations&lang=en) has four entry points for models, single agents, teams and past production tasks. The browser, CLI and Python SDK use the same scoring rules.

To check a past task, remove sensitive data and import the agent's actions alongside records from your system. If the agent says it placed an order, did your order system record zero, one or two? Studio reads the supplied records locally and does not connect to your production system.

[Read the scoring rules](docs/metrics.en.md) · [Write your own check](docs/format.en.md) · [Reproduce the comparisons](README.en.md#reproduce-the-comparisons)

[Engine and extensions](docs/architecture.md#shared-python-engine) · [API reference](docs/reference.md) · [Share reports](docs/sharing.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Data and credits](docs/provenance.md) · [MIT](LICENSE)

[![0.6.0 · Python 3.10+ · MIT · CI workflow](docs/assets/status.svg)](.github/workflows/test.yml)
