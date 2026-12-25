# Changelog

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

