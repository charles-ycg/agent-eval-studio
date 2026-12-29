![Agent Eval Studio · Test models. Trace agents. Compare teams.](docs/assets/banner.svg)

# Documentation

[Quick start](README.md#quick-start) · [中文首页](README_CN.md) · [中文使用手册](项目总览.md) · [Install and troubleshoot](docs/start.md)

## Evaluate a model or an agent

| What you have | Where to start |
| --- | --- |
| A model or saved predictions | [Score generated answers or measure reference-text perplexity](docs/model-evaluation.md) · [Prepare public benchmarks](docs/model-benchmarks.md) |
| A conversation or trace | [Record a case and define the expected outcome](docs/format.en.md) |
| A Python agent | [Run a new session per trial](docs/format.en.md#run-your-own-agent) · [Models and judges](docs/models.md) |
| A model endpoint | [Choose a provider](docs/providers.md) · [Record one agent, a serial team and a parallel team](docs/team-api.md) |
| Framework messages | [LangGraph](integrations/langgraph/README.md) · [AgentScope](integrations/agentscope/README.md) · [Spring AI](integrations/spring-ai/README.md) · [OpenAI Agents SDK](integrations/openai_agents/README.md) · [CrewAI](integrations/crewai/README.md) · [AutoGen](integrations/autogen/README.md) |
| A prompt, model or routing change | [Compare configurations](README.md#see-what-changed) · [Read the matrix](docs/assets/matrix.jpg) · [Trace a handoff](docs/lineage.md) |
| OpenTelemetry spans | [Join concurrent reader spans using explicit links](integrations/opentelemetry/README.md) |
| A saved experiment | [Compare two runs](docs/start.md#compare-two-saved-runs--跨任务对比) · [Reopen a report](docs/sharing.md#review-saved-judgments) · [Interpret the metrics](docs/metrics.en.md) · [Measure team value](docs/value.md) · [Check human agreement](examples/agreement.md) · [Share counts only](docs/sharing.md#share-counts-only) |
| A CI pipeline | [CLI, SDK and HTTP reference](docs/reference.md) · [pytest gate](examples/pytest_gate.py) · [Verification workflow](.github/workflows/test.yml) |

## Reproduce the comparisons

- [The 13 dimensions](benchmarks/dimensions/README.md) and [a worked case review](docs/review.md).
- [Qwen3 readers and an editor](benchmarks/team_model/README.md), [a controlled handoff change](benchmarks/handoff_effect/README.md) and [the adapted BIG-Bench Hard study](benchmarks/public_tasks/study.md).
- [Four handoff checks](benchmarks/scoreboard/README.md) and [independent human annotations](benchmarks/agreement/README.md).
- [Framework selection guide](docs/alternatives.md) and [12 handoff cases](benchmarks/tool_handoff/README.en.md).
- [648 interleaved traces](benchmarks/interleaving/README.md) and [a runnable LangGraph parallel join](integrations/langgraph/parallel/README.md).
- [Single agent vs. sequential and parallel teams](benchmarks/coordination/README.md).
- [Recorded routing decisions from two local models](integrations/swarm/README.md) and [a regression hidden by the overall pass rate](integrations/swarm/order.md).
- [τ²-Bench Telecom replay](benchmarks/tau2/README.md) and [local performance measurements](benchmarks/performance/README.md).

## Run and contribute

[Offline guide](docs/site.md) · [Data sources](docs/provenance.md) · [Local containers](docs/container.md) · [Architecture](README.md#architecture) · [First contribution](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Reporting privately](SECURITY.md) · [Changelog](CHANGELOG.md) · [Citation](CITATION.cff)
