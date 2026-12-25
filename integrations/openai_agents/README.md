# OpenAI Agents SDK · shipping handoff

Triage transfers order `S-42` to Shipping. Shipping calls a local Python function and answers with its result.
The [Agents SDK runner](https://openai.github.io/openai-agents-python/running_agents/) executes the handoff and function.
A scripted `Model` chooses the actions. This tests orchestration and evidence capture. It does not measure model routing quality or query a shipping service.

## Replay the recording

From the repository root, use Python 3.10+ with the standard library only.

```sh
python3 -m agent_eval score integrations/openai_agents/sample.json --summary --gate
python3 -m unittest tests.test_openai_agents -v
```

[OA-01](sample.json) should pass all eight checks. Triage requests one handoff to Shipping (#2–3, `handoff-1`). Once control transfers, Shipping looks up order `S-42` exactly once (#4–5, `lookup-1`) and replies once, after the result (#6). The replay checks both call counts separately from the ID and order checks.

To reproduce a duplicate lookup, append copies of #4 and #5 after the answer and give both copies the call ID `lookup-2`. The new pair matches by ID, but `lookup_once` flags the two requests (#4 and #7). The `order` check also flags the result that arrived after the reply (#8 and #6).

Try changing `target_agent` at #3 to `Billing` in a copy. The CLI exits with 1 and reports `handoff (fail) #2 #3` even though the final text stays correct. Removing the field leaves the handoff `unknown` and also blocks the gate.

## Run the SDK locally

Tested with Python 3.13.1 and `openai-agents==0.30.0`. Only this regeneration step needs the SDK. After installation the example runs offline without API keys.

```sh
python3 -m venv .venv/openai
.venv/openai/bin/python -m pip install openai-agents==0.30.0
OPENAI_AGENTS_DISABLE_TRACING=1 .venv/openai/bin/python -m integrations.openai_agents.smoke > .venv/openai/run.json
.venv/openai/bin/python -m agent_eval score .venv/openai/run.json --summary --gate
diff -u integrations/openai_agents/sample.json .venv/openai/run.json
```

[smoke.py](smoke.py) disables [tracing](https://openai.github.io/openai-agents-python/tracing/) for the run. It reads [`RunResult.new_items`](https://openai.github.io/openai-agents-python/results/) and emits a `dispatch` only for a `HandoffOutputItem`. Each receipt keeps its own SDK call ID. The exporter expects one completed, non-streaming text run with exactly one handoff and one lookup. For another workflow, adapt the item mapping and checks together.
