# Changelog

## 0.5.1

- Use the distinct distribution name `agent-eval-workbench` to avoid installing the unrelated PyPI project named `agent-eval-studio`. The import `agent_eval`, `agent-eval` command and evaluation behavior are unchanged. Use a fresh virtual environment rather than co-installing distributions that may provide the same command or module.
- Keep the GitHub repository and product name Agent Eval Studio. Publish an absolute-link registry description and update package build documentation.

## 0.5.0

- Compare [one agent with a team](docs/value.md). The new `team` example includes 72 local Qwen3 traces. `analyze` reports paired gains, losses and usage on matched observations.
- [Record conversations](docs/providers.md) through Chat Completions, Responses, Messages or `generateContent`. A [Python example](docs/team-api.md) collects the same tasks from three agent configurations. Replay remains offline.
- Inspect [event dependencies](docs/lineage.md), step through the workbench replay, compare resource usage and [export replayable inputs](docs/sharing.md). The workbench opens an existing run or the team example.
- [Compare two completed runs](docs/reference.md#compare-saved-runs) in History or over local HTTP. Keep the original decisions and export the pair together.
- [Build synthetic traces](examples/safe-trace.md) that retain crossed receipts and missing evidence without exposing the original records.
- Reopen [full reports](docs/sharing.md) read-only, or run `analyze --report FILE` to study saved judgments without scoring again. [Vary handoffs](benchmarks/handoff_effect/README.md) while keeping the editor and task fixed.
- Use `max_completion_tokens` on the MiniMax China and global Chat Completions endpoints.
- Require [explicit final-response markers](docs/providers.md#protocol-limits--协议边界) in all four model protocols and the optional judge. When upgrading a compatible gateway, check a single response first.
- Mark an impossible handoff as failed on a complete, nonempty trace, even if some role labels are missing. A missing label still produces `unknown` when a valid handoff remains possible.
- Reject a saved outcome whose status contradicts its checks before comparing reports or computing team value. Keep matrix navigation on the selected case when titles change between versions.
- Prevent truncated, refused or non-final judge messages from passing the gate. Failed model captures expose [sanitized error codes](docs/providers.md), including HTTP status where available.
- Convert [OpenTelemetry span links](integrations/opentelemetry/README.md) to handoffs in an offline Python recipe. Check for swapped votes even when the editor’s final decision is correct.
- Add [CrewAI](integrations/crewai/README.md) and [AutoGen](integrations/autogen/README.md) workflows, [13 runnable dimensions](benchmarks/dimensions/README.md), [public verification tasks](benchmarks/public_tasks/README.md) and [human agreement](benchmarks/agreement/README.md).
- Build an [offline guide](docs/site.md), check outgoing history with an [optional local hook](docs/prepush.md) and compare independent package builds in CI.

### Upgrading from 0.4

1. Stop the workbench and back up the database selected by `--db` (default `~/.agent-eval-studio/studio.sqlite3`). Keep that copy for rollback. Version 0.5 reads stored SQLite history with its original decisions. [Read-only JSON review](docs/sharing.md#review-saved-judgments) requires a complete 0.5 report with `lineage`. Keep the original inputs for rescoring.
2. Rename any custom top-level `judge` fields called `status`, `reason` or `evidence` in both the [check](docs/format.en.md#write-checks) and callback. Resolve [conflicting user turns](docs/format.en.md#compare-and-analyze-runs) in interrupted traces before comparing. Re-record tasks that received different inputs.
3. Report parsers should accept `lineage` and new fields such as `team_value` in paired analyses. The pickup example checks who answered as well as the answer text. Use the same check definitions on both sides of a comparison.

## 0.4.0

- Reject unknown options on deterministic checks before scoring. Move custom annotations on those checks to the case. Python judge callbacks can still use custom fields.
- Match every handoff by call ID with [`chain`](docs/format.en.md). The [two-order example](integrations/langgraph/parallel/README.md) shows how a wrong join can survive an answer check and a ledger check.
- Open a [local trace](docs/format.en.md) with `agent-eval serve build.json --lang en`. The CLI validates the input and displays a link to an in-memory preview.
- Compare configurations in the workbench, open a category or role, and jump to the events behind a failed check. The workbench and pickup example have [English and Chinese views](README.md).
- Use [`analyze`](docs/metrics.en.md) for paired outcomes, evidence coverage, repeated trials and recorded usage. The exact paired test requires an explicit independence assumption.
- Reproduce [two controlled comparisons](README.md#reproduce-the-comparisons), replay [τ²-Bench Telecom traces](benchmarks/tau2/README.md) and export handoffs from the [OpenAI Agents SDK](integrations/openai_agents/README.md).

- Compare [one agent and two team designs](benchmarks/coordination/README.md), calibrate [agreement](examples/agreement.md) and record [replay speed](benchmarks/performance/README.md).
- Export [counts without trace content](docs/sharing.md). Build [verified local packages](docs/distribution.md) with a runtime inventory.
- Preserve named assistants, keep contiguous AgentScope text together and accept interleaved LangGraph calls within one turn. Reject impossible step orders even when a call ID is missing.

### Upgrading from 0.3

Keep the original input traces. A saved report records the old verdicts. Rerun the inputs to score them under the new rules.

[Comparison](docs/format.en.md#compare-and-analyze-runs) checks group, scenario, trial and ordered checks for each case ID. Complete runs must agree on user inputs. When checks or tasks change, evaluate each version separately or apply the same updated checks to all recorded runs. Review any scripts that assume the complete set of output keys is fixed. Reports now include a `breakdown` object. Stored matrix reports use one shared baseline. Version 0.4 reads older records. Back up the database while the server is stopped before upgrading. Use a separate database if switching back to 0.3.
