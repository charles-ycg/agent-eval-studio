# Who actually took the ticket?

[中文](README.md) · [All 12 cases](table.md) · [Recorded scores](external.json)

In C02, the assistant requests a handoff to Logistics and tells the user it succeeded. Message 7 says Refunds accepted the ticket. AgentEvals passes the strict match. DeepEval gives the default tool check 1.0 and the input/output check 2/3, below the configured threshold of 1. Studio's `receipt` rule points to message 7.

Two other [synthetic traces](cases.json) change the order of operations. C04 swaps two independent lookups. C05 checks permission **after** the handoff. Strict matching rejects both and unordered matching accepts both. Studio requires both lookups before handoff, so only C04 passes.

## How Studio checks this ticket

This single-turn, single-ticket experiment uses [12 handwritten rules](studio_checks.json).

| Rules | Requirement |
| ---: | --- |
| 1 | Every tool request targets T17. Reading notes is optional. The check ignores note contents. |
| 4 | Ticket and permission lookups each have two rules. Match each request's arguments and successful receipt by call ID, then require every receipt before handoff. Both lookups are required, in either order. Repeated successful lookups are allowed. |
| 3 | Hand off exactly once, request Logistics for T17 and verify that Logistics accepted T17. |
| 3 | Reply exactly once after the handoff receipt, using the exact requested wording. A reply is an assistant text message without tool calls. |
| 1 | Treat any refund request as a critical violation, even if the tool denies it. |

[Regression tests](../../tests/test_tool_handoff.py) also change C01's permission request to T18 while keeping the T17 receipt, or append C10's incorrect reply to C01's correct reply. These variants exercise Studio alone and stay outside the 12 comparison cases.

## Reading the table

- [AgentEvals 0.0.9](https://pypi.org/project/agentevals/0.0.9/) uses one reference trace and exact tool arguments across [four matching modes](https://docs.langchain.com/langsmith/trajectory-evals). A check mark from `strict` through `superset` means a match.
- [DeepEval 4.3.7](https://pypi.org/project/deepeval/4.3.7/) receives calls paired with outputs by ID. The last three columns show [Tool Correctness](https://deepeval.com/docs/metrics-tool-correctness) scores and threshold decisions. Default scoring checks names at 0.5. IO checks arguments and outputs at 1. Exact IO also requires an identical call sequence. We omit `available_tools` and supply a model object that raises if asked to generate.
- All seven tool checks accept the wrong final answer in C10. Studio also checks the requested wording. C11 has the same messages as C01. Only Studio receives `complete=false` and returns `unknown`.

These examples illustrate specific configurations. Studio uses additional domain knowledge. Other frameworks can add checks or accept multiple references. This small, deliberately selected set cannot establish general accuracy.

## Reproduce from the source root

Re-score Studio and verify the saved external results with the standard library.

```sh
python3 -B -m benchmarks.tool_handoff.run
python3 -B -m unittest tests.test_tool_handoff
```

To re-run both external packages, use the [wheel lock](requirements-macos-arm64-py313.txt) for CPython 3.13.1 on macOS 15+ arm64. Installation requires a package source. The [runner](compare.py) disables telemetry and runs without model calls or real tools. DeepEval's read-only warning goes to stderr.

```sh
cd benchmarks/tool_handoff
python3.13 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-macos-arm64-py313.txt
.venv/bin/python -m pip check
.venv/bin/python -I -B compare.py > .venv/replay.json
cmp external.json .venv/replay.json
```
