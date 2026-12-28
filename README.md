# <img src="agent_eval/ui/logo.svg" width="36" height="36" alt="" align="absmiddle"> Agent Eval Studio

[![0.5.0 · Python 3.10+ · MIT · CI workflow](docs/assets/status.svg)](.github/workflows/test.yml)　[简体中文](README_CN.md)

**An open-source framework and visual workbench for Agent workflow reliability and regression testing, with a focus on multi-agent collaboration.**

Connect your agents in Python or import recorded traces. Run the same tasks with a single agent, a sequential team and a parallel team to see how collaboration affects quality, latency and cost.

[Quick start](#quick-start) · [Watch the demo](docs/assets/walkthrough.gif) · [Python SDK](#connect-your-agent) · [Model APIs](#call-a-model-api) · [Docs](README.en.md) · [Contribute](CONTRIBUTING.md#first-contribution) · [Try online demo](https://agent-eval-studio-demo.tut65069.chatgpt.site)

[![30-second handoff evaluation replay](docs/assets/agent-eval-handoff-demo.gif)](https://agent-eval-studio-demo.tut65069.chatgpt.site)

[![From Python agents or captured events to aligned tasks, evidence and a shared report](docs/assets/architecture-en.svg)](docs/architecture.md)

- **Verify outcomes.** Check the final answer against the resulting state. Confirm that tool calls succeeded and affected the right object.
- **Trace handoff failures.** Replay the collaboration graph to see what each agent received, which tools it called and what it passed on.
- **Test changes.** Compare fixes and regressions case by case, track consistency and token use across trials, and run critical checks in CI.

## Quick start

Replay the recorded experiment with Python 3.10+. No model download, API key or package installation needed.

```sh
git clone https://github.com/charles-ycg/agent-eval-studio.git
cd agent-eval-studio
python3 -m agent_eval compare --example team --lang en --summary
python3 -m agent_eval serve --lang en --db :memory:
```

[Open the workbench](http://127.0.0.1:8765/?example=team&lang=en). The example contains failed tasks, so `BLOCK` is expected. Stop with Ctrl+C. Omit `--db :memory:` to keep saved datasets and runs.

[Install the CLI](docs/start.md) · [Docker Compose](docs/container.md) · [Seven offline examples](docs/demo.md)

## See what changed

[![Workbench with version comparison, case filters, check evidence and a multi-agent replay](docs/assets/workbench-en.jpg)](docs/assets/walkthrough.gif)

The [matrix](docs/assets/matrix.jpg) shows which cases changed. Select a cell to inspect the relevant events. [Compare traces](docs/assets/traces.jpg) puts both versions on the same check. [History](docs/start.md#compare-two-saved-runs--跨任务对比) compares saved runs without calling a judge again.

| Evaluate | How |
| --- | --- |
| Team performance | [Pair results by task](docs/value.md). Separate gains and losses from cases with missing evidence. Compare resource use on matched runs. |
| Collaboration | [Trace dependencies](docs/lineage.md) through delegation, parallel work and retries. [Change a handoff](benchmarks/handoff_effect/README.md) to test its effect. |
| Tool use and state | [Match each request to its receipt](docs/review.md) by call ID, then verify the final state independently. |
| Release readiness | Define critical checks and run `compare --gate` or [pytest](examples/pytest_gate.py) in CI. |

[13 evaluation dimensions](docs/metrics.en.md) · [Runnable checks and counterexamples](benchmarks/dimensions/README.md) · [Import a trace](docs/format.en.md#import-an-existing-trace)

## Connect your agent

Start with a local stand-in. A planner asks a reviewer to inspect build `B-42`. Both `B-42` and `latest` failed, so checking the final answer alone would miss a lookup on the wrong build.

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
result = report(run_cases([case], agent), lang="en")["rows"][0]["candidate"]
print([(c["id"], c["status"]) for c in result["checks"]])
```

The two checks pass. Change `target = build` to `target = "latest"` and run again. Only `target` fails, with events #2 and #3 as evidence. Replace the lookup with your own agent and record its actual actions with [`session.emit`](docs/format.en.md). [Compare two versions](docs/format.en.md#compare-two-versions)

## Call a model API

Set `EVAL_MODEL_URL`, `EVAL_MODEL_NAME` and `EVAL_MODEL_PROTOCOL` using the [provider guide](docs/providers.md). Supply `EVAL_MODEL_KEY` for hosted services. The next command sends one task to a single agent, a serial team and a parallel team. **Up to six requests. Hosted calls may incur charges.**

```sh
mkdir -p runs
python3 -m examples.team_api --limit 1 > runs/team-run.json
python3 -m agent_eval compare runs/team-run.json --lang en --summary
```

Only the capture calls the endpoint. [Replay recorded responses offline](docs/team-api.md) or use [`chat` and `record`](docs/models.md) in Python.

### Models and frameworks

| Entry point | What you can run | Verification |
| --- | --- | --- |
| [Local models](docs/models.md) | `chat` for a reply, `record` for replayable trials | Qwen2.5-0.5B-Instruct and Qwen3-0.6B via a local MLX LM server, both 4-bit |
| [Hosted APIs](docs/providers.md) | OpenAI Chat Completions and Responses, Anthropic Messages, Gemini `generateContent`. Compatible routes for DeepSeek, Kimi, Qwen, GLM and MiniMax | Non-streaming text. Protocol tests with simulated responses. No live hosted results |
| [LangGraph 1.3.6](integrations/langgraph/parallel/README.md) · [AgentScope 1.0.21](integrations/agentscope/README.md) | Import graph state or messages | Local graph and pipeline runs. [LangGraph Swarm](integrations/swarm/README.md) also uses model routing |
| [CrewAI 1.15.54](integrations/crewai/README.md) · [AutoGen 0.7.5](integrations/autogen/README.md) · [OpenAI Agents SDK 0.30.0](integrations/openai_agents/README.md) | Export events from the included workflows | Real framework execution with scripted model responses |
| [Spring AI 1.1.8](integrations/spring-ai/README.md) | Export Java messages | Real message objects with synthetic content |
| [OpenTelemetry 1.46.2](integrations/opentelemetry/README.md) | Convert linked spans into handoffs | Local SDK spans from two scripted readers and an editor. No collector needed |
| [Optional judge](docs/models.md) | Python callback or HTTPS Chat Completions judge | Separate from the model under test. [Check agreement](examples/agreement.md) |

## Choosing a framework

Choose by the question you need to answer. [Sources and scope](docs/alternatives.md) · [Measured results on the same 12 tasks](docs/alternatives.md#measured-results)

| Tool | What to evaluate | How to review |
| --- | --- | --- |
| **Agent Eval Studio** | Did a new teammate fix or break the workflow? | Paired cases, handoff checks and event replay |
| DeepEval | Tool arguments, outputs and receiving agents | Python metrics and test reports |
| Inspect AI | Tasks with agents, tools and sandboxes | Scorers and Inspect View |
| Langfuse | Agent and tool observations | Trace views and experiment comparisons |
| Ragas | Retrieval, tool sequence and arguments | Metrics and dataset experiments |
| AgentBench | Agents in interactive environments | Task-specific benchmark results |
| Promptfoo | Prompt, model and tool-order changes | Assertions and configuration comparisons |

In the [12-ticket experiment](benchmarks/tool_handoff/README.en.md), two lookups could safely switch order (`C04`), but permission had to precede the transfer (`C05`). A strict sequence rejected both. An unordered match accepted both. Studio’s dependency rule accepted `C04` and flagged the early transfer at event #4 in `C05`.

## Reproduce the comparisons

```sh
python3 -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
```

**Worked example.** In a local Qwen3 run, a single agent and a parallel team each passed 2 of 12 tasks. The team fixed `CODE-2`, lost `NOTE-1` and spent 24 extra requests and 1,938 more input tokens. In **Matrix**, open `NOTE-1` under `parallel` and compare the traces. Both readers sent correct judgments, but the editor chose A instead of D. The recording contains no price or latency data.

- [Single vs. serial vs. parallel](benchmarks/team_model/README.md) includes 72 Qwen3 traces from **12** constructed questions and an answer-order check. [64 adapted BIG-Bench Hard tasks](benchmarks/public_tasks/study.md) give 17, 15 and 16 passes in the original order. Neither experiment establishes a general team advantage.
- [Change the handoff](benchmarks/handoff_effect/README.md). Across 72 edits to reader suggestions, the editor’s scores shifted but its answer never changed. Reversing the order of the options changed its answer on `NOTE-1`.
- [648 interleaved traces](benchmarks/scoreboard/README.md) compare four ways to check handoffs. Both the keyed rule and the handwritten per-call checker match all fixture labels. [Compare seven AgentEvals and DeepEval configurations](benchmarks/tool_handoff/table.md).
- [τ²-Bench](benchmarks/tau2/README.md) shows why checking the final state alone can miss a required transfer. [Human agreement](benchmarks/agreement/README.md) compares published annotations and judge decisions.

## Architecture

Python handles execution and scoring. The JavaScript workbench reads the same reports and stores saved datasets and runs in SQLite. Use the CLI for inputs larger than the workbench's 2 MiB limit. [Architecture](docs/architecture.md) · [SDK, CLI and HTTP](docs/reference.md) · [Extensions](docs/format.en.md#write-checks)

[First contribution](CONTRIBUTING.md#first-contribution) · [Report an issue](.github/ISSUE_TEMPLATE/bug_report.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Data sources](docs/provenance.md) · [Cite](CITATION.cff) · [MIT](LICENSE)
