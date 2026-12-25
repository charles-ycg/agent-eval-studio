# <img src="agent_eval/ui/logo.svg" width="36" height="36" alt="" align="absmiddle"> Agent Eval Studio

**Catch multi-agent regressions, even when the final answer looks right.**

Agent Eval Studio is a Python framework and local workbench for teams building and testing agents. Compare two models, prompts or workflows on the same tasks. Follow each request to its receipt, even when calls finish out of order. Check the resulting state and jump from a regression to the exact events behind it.

[![v0.4.0 · Python 3.10+ · MIT · CI workflow](docs/assets/status.svg)](.github/workflows/test.yml)

[简体中文](README_CN.md) · [Docs](README.en.md) · [Metrics](docs/metrics.en.md) · [SDK & trace format](docs/format.en.md) · [Benchmarks](#reproduce-the-comparisons) · [Contributing](CONTRIBUTING.md) · [Install](docs/start.md) · [Roadmap](ROADMAP.md)

## Quick start

Run from the source root with **Python 3.10+**. The example runs offline with the standard library. No model, database server or API key is needed. [Install the CLI](docs/start.md) or [start with Docker Compose](docs/container.md).

```sh
python3 -m agent_eval score --example handoff --lang en --summary
```

A dispatcher sends two pickup requests before either receipt arrives. Both receipts say `ok`. The agent confirms both pickups. An independent ledger check finds one booking per return.

**`HO-01` fails.** The CLI reports `binding (fail) #2 #4`. Call `p1` starts and ends on different returns.

| Event | Call ID | Return |
| --- | --- | --- |
| #2 · Dispatcher requests pickup | `p1` | `R-17` |
| #4 · Pickup returns a receipt | `p1` | `R-42` |

In `HO-02`, receipts also arrive in reverse order. Each keeps the right call ID, so the [handoff rule](agent_eval/handoff.py) passes. In `HO-04`, the ledger check catches a duplicate booking.

```sh
python3 -m agent_eval serve --lang en
```

[Open the handoff example](http://127.0.0.1:8765/?example=handoff&lang=en) and compare the two runs of `HO-01`. Click receipt #4 to inspect the [paired traces](docs/assets/traces.jpg). The workbench and pickup example support English. Other fixtures, saved verdicts and validation errors can include Chinese.

![The local workbench compares the dispatch and pickup receipt for HO-01.](docs/assets/workbench-en.jpg)

## See what changed

```sh
python3 -m agent_eval analyze --example handoff --lang en
```

The candidate passes **2 of 5** tasks. A missing call ID makes `HO-03` inconclusive. That leaves four comparable pairs, with one fix and two regressions. The [metrics guide](docs/metrics.en.md) explains the two denominators.

Group results by the role assigned to each check. A task can involve both roles.

```python
from agent_eval import analyze, load_example, report

result = report(load_example("handoff", lang="en"), lang="en")
for role in analyze(result)["owners"]:
    print(role["name"], role["passed"], "/", role["total"])
# Dispatcher 3 / 5
# Pickup 4 / 5
```

Compare two configurations by name.

```sh
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04
```

In this [routing experiment](integrations/swarm/order.md), Qwen3 went from **12/16 to 13/16** after the department labels and example answers changed. Pairing the tasks reveals **four fixes and three regressions**. All three regressions affect refunds. [Inspect the matrix](docs/assets/matrix.jpg) or [watch the 10-second replay](docs/assets/walkthrough.gif). The 16 requests share eight templates. Leaving out just one template can erase the entire gain.

For CI, add `--gate` to `score` or `compare`. This changes the handoff example’s exit code from `0` to `1`. In a matrix, every configuration after the first must pass. The [pytest example](examples/pytest_gate.py) produces one test per candidate case.

## Connect your agent

Run directly from source or use `python3 -m pip install .` inside a virtual environment. Once installed, `agent-eval` and `python3 -m agent_eval` are interchangeable. Start with the [runnable SDK guide](docs/format.en.md). To inspect your own trace, run `agent-eval serve build.json --lang en` and follow the printed link. The workbench reads the file once. The preview stays in memory until the server exits. Saving a dataset writes a separate copy to the local database.

| Starting point | How to evaluate it |
| --- | --- |
| Your Python agent | Wrap your model client in a [session factory](docs/format.en.md). Use `run_cases` for multi-turn tasks or `run_matrix` to vary models, prompts and versions. Record requests, receipts and independent observations with `session.emit` |
| Saved traces | Add checks to [native events](docs/format.en.md#import-an-existing-trace) or [text Chat Completions messages](examples/messages.json). Replay works offline across model providers |
| Agent frameworks | Import [LangGraph](integrations/langgraph/README.md) state, [AgentScope](integrations/agentscope/README.md) messages or [Spring AI](integrations/spring-ai/README.md) exports. The [OpenAI Agents SDK example](integrations/openai_agents/README.md) records an SDK handoff and a local tool call using a scripted model |
| Local model inference | The [LangGraph Swarm experiment](integrations/swarm/README.md) runs Qwen2.5-0.5B-Instruct and Qwen3-0.6B in 4-bit precision with MLX LM. Models choose the recipient and specialists return scripted replies |
| Optional judge | Pass a scoring function to the SDK or configure `--judge` with an HTTPS `/chat/completions` endpoint. The remote judge receives the title, rubric and recorded events for each judged case |

## What to measure

| Question | Evidence and measure |
| --- | --- |
| Did this version solve the task? | Verify the reply and an independent state observation. Count passes over all tasks. |
| Where did it go wrong? | Match calls, arguments and receipts by ID. Group failed checks by assigned role. |
| Is it repeatable? | Report evidence coverage, paired fixes and regressions, and how many tasks passed every trial. |
| Is a team worth the extra work? | Compare redundant calls, elapsed time, tokens and cost per success with the same acceptance criteria. |

In our [single-agent, sequential and parallel experiment](benchmarks/coordination/README.md), all three programs finished 8/8 tasks. Parallel workers made **14 extra lookups** but reduced the sum of the longest tool-dependency paths from 64 to 48 steps. These are measured operation counts. Wall time depends on tool latency. The [measurement guide](docs/metrics.en.md) covers 13 dimensions, missing evidence, repeated trials and judge calibration.

## Reproduce the comparisons

We ran [12 synthetic tickets](benchmarks/tool_handoff/README.en.md) through AgentEvals 0.0.9 and DeepEval 4.3.7. A check mark means the trace met that column's criterion.

| Ticket | AgentEvals strict | AgentEvals unordered | DeepEval tool I/O | Studio task checks |
| --- | :---: | :---: | :---: | :---: |
| C02 · Correct request, wrong team on the receipt | ✓ | ✓ | ✗ | ✗ |
| C04 · Two independent lookups swapped | ✗ | ✓ | ✓ | ✓ |
| C05 · Permission checked after the transfer | ✗ | ✓ | ✓ | ✗ |

The DeepEval column checks arguments and outputs at threshold 1. Studio uses [12 explicit domain rules](benchmarks/tool_handoff/studio_checks.json), including a permission check before the handoff. Additional checks or references could change the results. See [all seven external configurations](benchmarks/tool_handoff/table.md) and [raw scores](benchmarks/tool_handoff/external.json).

A [second experiment](benchmarks/interleaving/README.md) covers 648 synthetic traces. Checking the first pair and counting calls accepted 12 of 216 broken traces and rejected 72 of 216 valid ones. Both the keyed `chain` rule and a handwritten per-call checker classified all 432 correctly and identified 216 traces with insufficient evidence. These fixtures test specific failure modes. They cannot estimate production error rates.

```sh
python3 -m benchmarks.interleaving.run
python3 -m benchmarks.tool_handoff.run
```

The first command runs all four checkers. The second replays Studio and verifies the saved external results. To see a real fan-out and join, [run the parallel LangGraph example](integrations/langgraph/parallel/README.md) with the application bug enabled and fixed.

We also replayed [public τ²-Bench Telecom traces](benchmarks/tau2/README.md). Of 80 runs requiring a transfer, 74 met the archived service-state check. In 25 of those, the assistant never requested a transfer. Requiring both conditions yielded 49 passes and matched all 80 recorded verdicts.

See [how to choose a framework](docs/alternatives.md) for DeepEval, Inspect AI, Langfuse, Phoenix, Ragas, AgentBench, Promptfoo and OpenAI Evals.

## Architecture

```mermaid
flowchart LR
    A[SDK run or imported trace] --> B[Align tasks and rules]
    B --> C[Score events and state]
    C --> D[Compare verdicts]
    D --> E[CLI and CI gate]
    D --> F[Local workbench]
    F -->|Save| G[(SQLite)]
```

The Python SDK, CLI and local HTTP server share the scoring engine. The browser UI uses plain JavaScript. SQLite stores versioned datasets and task reports. Changing the reference reuses existing results. The workbench accepts inputs up to 2 MiB. Use the CLI for larger files that fit in memory.

[Data handling](SECURITY.md) · [Architecture (中文)](docs/architecture.md) · [MIT license](LICENSE)


[Report an issue](.github/ISSUE_TEMPLATE/bug_report.md) · [First contribution](CONTRIBUTING.md#first-contribution) · [Releases](CHANGELOG.md) · [Cite this software](CITATION.cff)
