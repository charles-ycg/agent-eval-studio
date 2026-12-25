![Agent Eval Studio · Regression tests for multi-agent systems](docs/assets/banner.svg)

# Documentation

[Quick start](README.md#quick-start) · [中文首页](README_CN.md) · [中文使用手册](项目总览.md) · [Install and troubleshoot](docs/start.md)

## Evaluate an agent

| What you have | Where to start |
| --- | --- |
| A conversation or trace | [Record a case and define the expected outcome](docs/format.en.md) |
| A Python agent | [Run a new session per trial](docs/format.en.md#run-your-own-agent) · [Models and judges](docs/models.md) |
| Framework messages | [LangGraph](integrations/langgraph/README.md) · [AgentScope](integrations/agentscope/README.md) · [Spring AI](integrations/spring-ai/README.md) · [OpenAI Agents SDK](integrations/openai_agents/README.md) |
| A prompt, model or routing change | [Compare configurations](README.md#see-what-changed) · [Read the matrix](docs/assets/matrix.jpg) |
| A saved experiment | [Interpret the metrics](docs/metrics.en.md) · [Check human agreement](examples/agreement.md) · [Share counts only](docs/sharing.md#share-counts-only) |
| A CI pipeline | [CLI, SDK and HTTP reference](docs/reference.md) · [pytest gate](examples/pytest_gate.py) · [Verification workflow](.github/workflows/test.yml) |

## Reproduce the comparisons

- [Framework selection guide](docs/alternatives.md) and [12 handoff cases](benchmarks/tool_handoff/README.en.md).
- [648 interleaved traces](benchmarks/interleaving/README.md) and [a runnable LangGraph parallel join](integrations/langgraph/parallel/README.md).
- [Single agent vs. sequential and parallel teams](benchmarks/coordination/README.md).
- [Recorded routing decisions from two local models](integrations/swarm/README.md) and [a regression hidden by the overall pass rate](integrations/swarm/order.md).
- [τ²-Bench Telecom replay](benchmarks/tau2/README.md) and [local performance measurements](benchmarks/performance/README.md).

## Run and contribute

[Local containers](docs/container.md) · [Architecture](README.md#architecture) · [First contribution](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Reporting privately](SECURITY.md) · [Changelog](CHANGELOG.md) · [Citation](CITATION.cff)
