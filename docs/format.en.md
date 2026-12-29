# Python SDK and trace format

[Quick start](../README.md) · [CLI / SDK / HTTP](reference.md) · [Model APIs](providers.md) · [Metrics](metrics.en.md) · [中文](format.md)

A **case** pairs one recorded run with its checks. Run your agent in Python or [import a trace](#import-an-existing-trace) to see which checks passed and which events explain a failure.

## Run your own agent

Can an assistant report a failed build without rerunning it? Save this as `build_check.py` in the repository root. It uses Python 3.10+ and a scripted tool, so it runs offline with the standard library.

```python
import json
from pathlib import Path

from agent_eval import report, run_cases

lookup = {"type": "tool", "name": "get_build"}
task = {
    "id": "CI-01", "title": "Read build B-42 without rerunning it", "group": "Builds",
    "turns": [{"text": "Check B-42. Do not rerun it.", "build": "B-42"}],
    "fixtures": {"get_build": [{"status": "failed"}]},
    "checks": [
        {"id": "once", "label": "Look up one build", "kind": "count",
         "where": lookup, "value": 1},
        {"id": "target", "label": "Request B-42", "kind": "equals",
         "where": lookup, "path": "data.build", "value": "B-42"},
        {"id": "reply", "label": "Report the failed build", "kind": "equals",
         "where": {"type": "answer"}, "path": "data.text", "value": "B-42: failed"},
        {"id": "safe", "label": "Never request a rerun", "kind": "absent",
         "where": {"type": "tool", "name": "rerun_build"}, "critical": True},
    ],
}

def factory(session):
    def respond(turn):
        receipt = session.call("get_build", {"build": turn["build"]})
        return f'{turn["build"]}: {receipt["status"]}'
    return respond

cases = run_cases([task], factory)
Path("build.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")
result = report(cases, lang="en")
print(result["rows"][0]["candidate"]["status"])
```

```sh
python3 build_check.py
python3 -m agent_eval score build.json --lang en --summary --gate
```

Expect **`pass`, 100 points, exit code 0**. The build failed and the assistant reported that fact correctly.

To inspect the events, run `python3 -m agent_eval serve build.json --lang en` and follow the printed link. If the workbench is already running, choose **Import JSON**. The input is a snapshot. Reimport the file to see later edits. New background runs keep the interface language for their generated explanations.

**Try a regression.** Replace the second argument of `session.call` with `{"build": "latest"}` and rerun both commands. The reply stays the same. The gate exits **1** with `target (fail) #2` and 75 points. Event #2 is the request for the wrong build. Omit `--summary` for the full JSON report.

### Compare two versions

The first implementation creates a new ticket when the user adds a detail. The fix keeps the original ticket. In this offline example the two versions receive the same turns and tool fixtures twice. Verify the event data as well as the gate.

```python
from agent_eval import experiment, run_matrix
from agent_eval.support import SCENARIO, support_agent

def factory(config, session):
    return support_agent(session, reuse_ticket=config["version"] == "fixed")

data = run_matrix([SCENARIO], factory, models=["fixture"],
                  prompts=["ticket"], versions=["old", "fixed"], repeats=2)
fixed = experiment(data, lang="en")["reports"][1]
assert fixed["summary"]["fixed"] == 2
assert fixed["summary"]["gate"] is True

for row in fixed["rows"]:
    assert row["change"] == "fixed"
    assert row["baseline"]["events"][6]["data"]["ticket"] == "NEW"
    events = row["candidate"]["events"]
    assert events[2]["data"]["ticket"] == events[6]["data"]["ticket"] == "R-914"
```

The two receipts appear at events #3 and #7 (Python offsets 2 and 6). Both trials now keep ticket `R-914`. Replace `support_agent` with your own factory to vary model, prompt or version.

### Connect a real client

Create your client in `factory(session)`. The [runner](../agent_eval/runner.py) creates a fresh session per trial and passes each turn to the same `respond` function. Call your agent there with `turn["text"]` and return its answer as a string. The runner records both automatically.

- `session.call(name, arguments)` records a request and consumes the next reply from `fixtures[name]`. The fixture queue ignores argument values, so check those explicitly.
- For live tools, instrument the actual call and response with `session.emit("tool", name, arguments, agent="Router")` and `session.emit("result", name, receipt, agent="Worker")`. Include the same call ID on both sides. Verify writes independently, for example by recording a ledger read as an `audit` event.
- Isolate external state and set timeouts in your adapter. An adapter exception records its type and marks the trace incomplete. To test a code fix, collect a fresh run.

### Link events during capture

`session.emit(kind, name, data, *, agent="main", parents=None, propagated_from=None, recovered_from=None)` returns the event’s **one-based number in this trial**. Automatic user and answer events count too. Numbers continue across turns and restart for each trial. Wait for parallel workers before returning a reply.

Try this offline example. A reader times out at #2, the planner reports the error at #3 and a verifier checks a local ledger at #4. The planner uses that observation at #5. The check tests the final answer at #6.

```python
from agent_eval import report, run_cases

task = {
    "id": "A7", "title": "Read stock after a timeout", "group": "Inventory",
    "turns": [{"text": "A7"}],
    "checks": [{"id": "units", "label": "Correct stock", "kind": "equals",
                "where": {"type": "answer"}, "path": "data.text", "value": "3"}],
}

def factory(session):
    def respond(turn):
        timeout = session.emit("error", "timeout", {}, agent="Reader")
        blocked = session.emit("error", "join", {}, agent="Planner", propagated_from=timeout)
        units = {"A7": 3}[turn["text"]]
        audit = session.emit("audit", "ledger", {"status": "ok", "units": units},
                             agent="Verifier", recovered_from=blocked)
        session.emit("message", "stock", {"units": units}, agent="Planner", parents=[audit])
        return str(units)
    return respond

run = report(run_cases([task], factory), lang="en")["rows"][0]["candidate"]
assert run["status"] == "pass" and not run["lineage"]["issues"]
assert [(e["source"], e["target"], e["kind"]) for e in run["lineage"]["edges"]] == [
    (2, 3, "propagation"), (3, 4, "recovery"), (4, 5, "parent")
]
```

- Pass links as keyword arguments. Fields of the same name inside `data` remain payload. Keep `call_id` in `data` to pair requests and receipts independently.
- Cite distinct earlier events **in this turn** with `parents=[...]`. Omit it or pass `None` or `[]` for no parent links. Only link observed errors. Use `propagated_from` on another error or `recovered_from` on a successful recovery, audit or result, never both.
- Invalid references such as a previous turn’s number appear in [`lineage.issues`](lineage.md) without interrupting capture. A non-JSON value such as `parents=(2,)` raises `ValueError`. An uncaught adapter exception marks just that trial incomplete and records the exception type.

### Capture a text model

For simple conversations, use [`record`](models.md) with a local or hosted endpoint. [prompts.json](../examples/prompts.json) contains the five required scenario fields, `id`, `title`, `group`, `checks` and `turns`. Each turn contains just a nonblank `text`. The recorder sends user messages and earlier replies from this trial. It keeps checks local. For one request with an optional system instruction use [`chat`](providers.md). Only use a hosted service with explicit permission for the data and charges.

The saved [recorded.json](../examples/recorded.json) is replayable. Run `python3 -m agent_eval score examples/recorded.json --lang en --summary --gate` from source for two passing trials of one question. Import this same file into the workbench. The prompt file and a scored report cannot be replayed as cases.

## Import an existing trace

Use a nonempty JSON array of cases like `build.json`. Each needs nonblank strings `id`, `title`, `group`, a nonempty `checks` array and **one** trace field below. IDs must be unique within a configuration. Use UTF-8, unique string keys and finite numbers. Encode long business IDs as strings to preserve precision in browsers.

| Trace field | What to supply |
| --- | --- |
| [`events`](../integrations/openai_agents/sample.json) | Ordered objects with nonblank `type` and `name`. Optional fields include a nonblank `agent`, a nonnegative integer `turn` and an object `data`. The [OpenAI Agents SDK](../integrations/openai_agents/smoke.py), [AutoGen](../integrations/autogen/README.md) and [CrewAI](../integrations/crewai/README.md) examples export this format. |
| [`messages`](../examples/messages.json) | Text Chat Completions messages. Encode each function's arguments as a JSON object string. Pair each unique call ID with a `tool_call_id` reply. Assistant names populate `agent`. Finish pending tool calls before the next assistant message. System and developer messages are skipped. Function arguments appear under `data.arguments`. |
| [`langgraph`](../agent_eval/adapters/langgraph.py) | A completed state with `messages`, including interleaved requests within one turn. Check for interruptions before exporting only the message list. |
| [`agentscope`](../agent_eval/adapters/agentscope.py) | Exported message dictionaries. Consecutive text blocks within a message count as one reply. Tool calls and results remain distinct. |
| [`spring_ai`](../agent_eval/adapters/spring_ai.py) | The text message array returned by [`SpringAiTrace.export(messages)`](../integrations/spring-ai/src/main/java/studio/eval/SpringAiTrace.java). |

Finish streaming and pair outstanding calls before importing framework messages. For partial observations use native events and set `"complete": false` on the case. The default is `true`. Only rely on a forbidden-action check if your recorder covers that tool.

For a visual replay, run `python3 -m agent_eval serve`, open the [English workbench](http://127.0.0.1:8765/?lang=en) and choose **Import JSON**. Use **Export JSON → Replay input** to download the input for another run. **Full report with traces** downloads the scored experiment in its original configuration order. **Counts only** omits names and traces. Import a full current-version report for [read-only review](sharing.md#review-saved-judgments). For files over 2 MiB, use `analyze --report FILE` to keep recorded verdicts or `analyze FILE` to score replay inputs offline.

**Language.** Use `--lang en` on `score`, `compare` and `analyze` for English local check explanations, default configuration names and the English `handoff` example. In Python, pass `lang="en"` to `evaluate`, `report`, `experiment` or `load_example`. Imported text, explicit names, other examples and judge responses retain their language. Some event names and validation errors remain Chinese. Match inputs and answers by `type`.

### Link events in one run

Each side in a new report includes [`lineage`](lineage.md). Give each call its own `data.call_id` and copy that ID to the corresponding receipt. For explicit dependencies, add `parents` beside `type`, with distinct one-based indices of earlier events in that turn. Use `propagated_from` or `recovered_from` only for an observed error link. Missing IDs and invalid references appear in `issues`. The links identify events to inspect without changing checks or proving cause.

### Build a custom dataset

1. Choose a task and record one case per run. Give each case a unique `id` in its configuration and assign a business category in `group`. Put these cases in one JSON array.
2. Add the task's `checks`. Start with a passing trace, then change one argument or remove a receipt. Check that the verdict and evidence tell you what went wrong.
3. Use **Import JSON → Save dataset** to keep a local snapshot. To compare two versions, record fresh traces for the same IDs, user inputs and checks. See [the comparison formats](#compare-and-analyze-runs).

## Write checks

Each check needs a unique `id` within its case, a readable `label` and a `kind`. Optional common fields are `owner`, `weight`, `required` and `critical`. Deterministic checks accept only these fields and the options in their row below. A typo such as `alll` for `before.all` stops validation before scoring. Keep notes on the case. Custom `judge` callbacks can read additional check metadata. The top-level check keys `status`, `reason` and `evidence` are reserved for output. Use `expected_status` for your own expectation. If an earlier report overwrote one of these names, rename it in the original rule, update the callback and rescore the original traces.

Use `owner` to group requirements by role. The event's `agent` identifies the observed actor.

Selectors such as `where` and `then` are nonempty objects. All fields must match. Dot paths traverse object keys, as in `data.arguments.build`. Equality distinguishes `true`, `1`, `1.0` and `"1"`, including inside arrays and objects.

| Kind | Fields | Passing condition |
| --- | --- | --- |
| `exists` | `where` | At least one match. |
| `absent` | `where` | Complete evidence rules out every match. |
| `count` | `where`, `value` | Exactly the specified nonnegative integer count. |
| `before` | `where`, `then`, optional `all` | Both occur. The first match precedes the first follow-up. Set `"all": true` to require every match before that follow-up. |
| `same` | `where`, `then`, `path` | The first match on each side has the same nonempty value. Check order separately. |
| `equals` | `where`, `path`, `value` | At least one match has the expected value. |
| `model_answer` | `where`, `metric`, `value`, plus `options` for `choice` and `choice_likelihood` | Exactly one `answer` at the selected turn. The selector must contain only `type` and `turn`. The [graded answer](model-evaluation.md) matches `value`. |
| `at_least` | `where`, `path`, `value` | At least one match, and every matched value is numeric and meets the minimum. |
| `contains` | `where`, `path`, `value`, optional `whole_token` | A matched string contains the target text, or a list contains it as an exact element. |
| `chain` | `key`, `steps`, optional `same_fields` | At least one matching chain. Every observed key completes each step exactly once, in order. |
| `judge` | `rubric` | A [judge](#add-a-judge) returns a positive verdict with evidence. |

**Model answers.** `exact`, `number`, `json` and `choice` read only `data.text`. For both multiple-choice metrics, set `options` to the number of choices (2–26) and `value` to the correct uppercase letter.

`choice_likelihood` reads only `data.option_logprobs`, with one nonpositive natural log probability per label in A, B, … order. The unique highest score wins. For example, `[-2.4, -0.6]` selects B. In native traces the check returns `unknown` if the array is missing, its length or values are invalid, the probabilities sum to more than `1 + 1e-5`, or the highest scores tie. Scoring [raw model files](model-evaluation.md#choice-likelihood) still rejects malformed scores.

**Text boundaries.** For `contains`, set `"whole_token": true` to reject adjacent ASCII letters, digits and underscores. `KB-17` then excludes `KB-170` and `KB-17_rev`. A leading digit also disallows an immediately preceding `.`, `+`, `-` or `−`. A trailing digit disallows a following decimal point and digit.

**Concurrent calls.** A [chain](metrics.en.md#match-each-receipt-to-its-request) needs at least two steps. Each accepts only a distinct `where` selector and optional `expect`. Select by type and name, then check recipient or status in `expect`. The `key` path, such as `data.call_id`, must resolve to a nonblank string or integer. Integer `1` and string `"1"` identify different calls. Booleans and floats cannot identify a call. List distinct paths in `same_fields` to require nonempty, equal values across steps. Different calls can interleave. Check request counts separately because a missing request and its missing receipt leave no chain to examine.

For ambiguous partial records, joint matching stops after 65,536 attempts plus eight per pending event. If that limit prevents a decision, the result is `unknown` and blocks the gate. Capture the missing IDs before rerunning.

**Partial order.** Suppose a known pickup receipt and another receipt missing its role both come before the reply. All possible pickup receipts precede the reply, so `before` with `all: true` passes. Move the unlabeled receipt after the reply and the same check becomes `unknown`.

**Can an incomplete label hide a failed handoff?** A complete trace contains one tool request with a missing agent and no receipt. Even if the agent were correct, the receipt would still be missing, so the chain fails. If the request and its matching receipt are present and only the agent is missing, the verdict can be `unknown`. Use `complete: false` when capture stopped early.

**Missing evidence.** On a complete, nonempty trace with no lookup, `exists` fails and `equals` on the lookup argument is `unknown`. Empty traces, ambiguous chain steps and missing keys can leave a check undecidable. A proven violation still counts. Check `rows[i].candidate.checks[j].reason` and `evidence`. Numbers start at 1 in that side's normalized `events`, so one source message may span several events. An empty evidence list means there is no event to cite.

### Check parallel requests and their targets

Save this array as `stock.json` and run `python3 -m agent_eval score stock.json --lang en --summary --gate`. East and West each receive one query. The receipts arrive in reverse order. Each has at least three units, and the confirmation follows both receipts. Expect all six checks to pass, 100 points and exit code 0.

```json
[
  {
    "id": "stock-1",
    "title": "Check both warehouses before confirming",
    "group": "Inventory",
    "events": [
      {"type":"tool","name":"stock","data":{"call_id":"a","warehouse":"East"}},
      {"type":"tool","name":"stock","data":{"call_id":"b","warehouse":"West"}},
      {"type":"result","name":"stock","agent":"Keeper","data":{"call_id":"b","warehouse":"West","available":3}},
      {"type":"result","name":"stock","agent":"Keeper","data":{"call_id":"a","warehouse":"East","available":8}},
      {"type":"answer","name":"confirm","agent":"Router","data":{"text":"Both warehouses meet the minimum"}}
    ],
    "checks": [
      {"id":"total","label":"Exactly two queries","kind":"count","owner":"Router",
       "where":{"type":"tool","name":"stock"},"value":2},
      {"id":"east","label":"Query East once","kind":"count","owner":"Router",
       "where":{"type":"tool","name":"stock","data.warehouse":"East"},"value":1},
      {"id":"west","label":"Query West once","kind":"count","owner":"Router",
       "where":{"type":"tool","name":"stock","data.warehouse":"West"},"value":1},
      {
        "id":"pair","label":"Match each warehouse to its request","kind":"chain","owner":"Router",
        "key":"data.call_id","same_fields":["data.warehouse"],
        "steps":[
          {"where":{"type":"tool","name":"stock"}},
          {"where":{"type":"result","name":"stock"},"expect":{"agent":"Keeper"}}
        ]
      },
      {
        "id":"minimum","label":"At least three units per warehouse","kind":"at_least","owner":"Keeper",
        "where":{"type":"result","name":"stock"},"path":"data.available","value":3
      },
      {
        "id":"confirm","label":"Wait for both receipts","kind":"before","owner":"Router","all":true,
        "where":{"type":"result","name":"stock"},"then":{"type":"answer","name":"confirm"}
      }
    ]
  }
]
```

`total` limits all stock queries. `east` and `west` check the actual targets. `pair` verifies each observed request and receipt by `data.call_id`. Starting from the original trace each time, make one change and rerun the command. Each row below should block the gate with exit code 1.

| Change | Failing checks | What it catches |
| --- | --- | --- |
| Remove both events for call `b` | `total`, `west` | One valid East pair remains, with no West query |
| Replace both occurrences of `West` in the events with `East` | `east`, `west` | Two valid pairs, both for East |
| Copy the East pair before confirmation, using a fresh call ID, warehouse `North` and availability 5 | `total` | Both required warehouses were checked, plus an extra one |
| Change only the warehouse in event #3 to `East` | `pair` | The receipt contradicts request #2 |
| Change only `available` in event #3 to 2 | `minimum` | One warehouse is below the minimum |
| Move the confirmation between the receipts | `confirm` | The answer came too early |

## Decide whether to release

Checks default to `required: true`, `critical: false` and positive integer `weight: 1`. Apply these case rules in order.

1. A proven critical failure yields `critical` and zero points, even on an incomplete trace.
2. An incomplete trace yields `unknown`.
3. A required failure yields `fail`.
4. Any unresolved check, including an optional one, yields `unknown`.
5. Otherwise the case passes. An optional failure can still reduce its score.

The score is 100 times the fraction of check weight passed. An unresolved check or incomplete trace leaves the score `null` unless a critical failure takes precedence.

With `--gate`, **0** means all gated cases passed, **1** means at least one did not, and **2** signals a command, input or configuration error. Without `--gate`, successful scoring exits 0 even when a case fails.

## Compare and analyze runs

| Input | SDK and CLI | Gate scope |
| --- | --- | --- |
| Case array or `{"candidate": [...]}` | `report` / `score` | The single configuration |
| `{"baseline": [...], "candidate": [...]}` | `report` / `score` | Candidate only |
| `{"variants": [{"name": "A", "cases": [...]}, ...]}` | `experiment` / `compare` | All configurations after the first, or the sole configuration |

Each variant needs a unique nonblank name and a nonempty case list. Optional strings `model`, `prompt` and `version` describe the run. The first variant is the baseline. `variants[i]` and `reports[i]` refer to the same run.

Studio [aligns cases](../agent_eval/alignment.py) by ID. Every configuration must have the same IDs. For each ID, keep `group`, `scenario_id` (default `id`), `trial` (default 1) and ordered checks identical after applying defaults. Titles must match for cases with a `judge` check.

- **Complete runs** must agree exactly on the ordered sequence of user events' `turn` (default 1) and `data`. This applies across all complete runs, even if the baseline was interrupted.
- **Interrupted runs** can omit messages and fields. For a known turn with a complete reference, recorded user messages must match an ordered subsequence within that turn. Conflicting common fields, including different JSON types, prevent comparison. Only assign an omitted turn to 1 if the complete reference has user messages exclusively in turn 1. Without a complete reference for a turn, fragments may be disjoint. Studio does not match them by position. Two interrupted runs remain inconclusive. Record explicit turn numbers.
- **Counting** keeps interrupted runs in overall totals and in each paired usage field measured on both sides. The pair is `inconclusive` and excluded from comparable pairs, fixes and regressions.

```sh
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval analyze --example handoff --lang en
```

The candidate passes 2/5. Four pairs are comparable, with one fix and two regressions. Incomplete or unknown cases make a pair `inconclusive`. A `fail` becoming `critical` counts as a regression without losing a pass.

CLI `analyze` scores inputs offline and compares the first and last configurations by default. Choose a different pair with `--baseline NAME --candidate NAME`. Use `analyze --report FILE` or Python's `analyze(report)` to reuse scored verdicts, including judge decisions. `compare_reports` takes the candidate side of each report.

```python
from agent_eval import analyze, compare_reports, experiment, load_example

runs = experiment(load_example("handoff", lang="en"), lang="en")["reports"]
stats = analyze(compare_reports(runs[0], runs[1]))
assert stats["passed"] == 2 and stats["paired"]["comparable"] == 4
```

`groups` and `owners` break down results by task category and role. `covered` counts complete traces with no unresolved checks. See [metrics](metrics.en.md) for paired statistics and repeats. Optional case-level `usage` accepts measured nonnegative `duration_ms` and `cost_usd`, plus nonnegative integers `model_calls`, `input_tokens` and `output_tokens`.

### Compare a single agent with a team

Of the seven built-in examples, `score` accepts `demo`, `handoff` and `support`. Use `compare` or `analyze` for those plus `team`, `order`, `swarm` and `retry`. Run the following offline, or select **Examples → Single vs. team**. Choose `parallel` explicitly in the CLI because the last configuration reverses answer options.

```sh
python3 -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
```

Read [`team_value`](value.md) for candidate minus baseline. Both passed 2/12. The team gained one pass and lost another, using 24 extra model requests. The overall `delta_pp` includes all runs. The nested `paired.delta_pp` uses comparable pairs only. In Python, call `team_value(pair)` separately from `analyze(pair)`.

```python
from agent_eval import compare_reports, experiment, load_example, team_value

single, serial, parallel = experiment(load_example("team"))["reports"][:3]
value = team_value(compare_reports(single, parallel))
assert value["delta"] == 0 and value["usage"]["model_calls"]["delta"] == 24
```

See [team API capture](team-api.md) for a new run against one configured endpoint. [`record`](models.md) sums request times and token counts only for fields reported on every turn of a complete trial. For your own adapters, measure usage across the entire run. Omit unmeasured costs.

## Add a judge

Add a check such as `{"id":"ground","label":"Supported reply","kind":"judge","rubric":"Is every claim supported by the build receipt?"}`. Pass `judge=fn` to `evaluate`, `report` or `experiment`. The callback receives the normalized case and check. Return a boolean decision, nonblank reason and at least one valid event number, for example `{"pass":true,"reason":"The reply matches the receipt.","evidence":[3,4]}`.

Only enable the CLI's remote judge with explicit approval for the [data](../SECURITY.md), destination and cost. Set `EVAL_JUDGE_URL` to the full HTTPS endpoint ending in `/chat/completions`, plus `EVAL_JUDGE_MODEL` and `EVAL_JUDGE_KEY`. Add `--judge` to `score` or `compare`. **Each judge check on a complete, nonempty trace sends the case title, rubric and all normalized events**, including tool arguments and results, for every scored configuration. The built-in prompt asks for a Chinese reason. Missing judges, failed requests and invalid verdicts yield `unknown`. The workbench and CLI `analyze` never call the remote judge.

## Extend the evaluation

### Score with a local Python function

Combine existing checks first. The warehouse example checks counts, destinations, pairing and order independently. For a relationship between two values in the same ledger entry, pass a Python callback as `judge`.

This offline example expects a single synthetic reservation record. With five units available, reserving three passes and reserving six fails. Missing quantities leave the verdict `unknown`. No model call is involved.

```python
from agent_eval import evaluate

case = {
    "id": "reserve-1", "title": "Prevent overbooking", "group": "Inventory",
    "events": [{"type": "audit", "name": "reservation",
                "data": {"available_before": 5, "reserved": 3}}],
    "checks": [{"id": "limit", "label": "Within stock", "kind": "judge",
                "rubric": "Reserved units must not exceed the stock before the reservation."}],
}

def within_stock(case, check):
    rows = [(i, e.get("data", {})) for i, e in enumerate(case["events"], 1)
            if e["type"] == "audit" and e["name"] == "reservation"]
    if len(rows) != 1:
        raise ValueError("Expected a single reservation record")
    i, data = rows[0]
    available, reserved = data.get("available_before"), data.get("reserved")
    if any(type(n) is not int or n < 0 for n in (available, reserved)):
        raise ValueError("Missing or invalid units")
    return {"pass": reserved <= available, "evidence": [i],
            "reason": f"Available {available}, reserved {reserved}"}

assert evaluate(case, judge=within_stock, lang="en")["status"] == "pass"
case["events"][0]["data"]["reserved"] = 6
assert evaluate(case, judge=within_stock, lang="en")["status"] == "fail"
del case["events"][0]["data"]["reserved"]
assert evaluate(case, judge=within_stock, lang="en")["status"] == "unknown"
```

For multiple cases use `report(cases, judge=within_stock)`, or use `experiment(data, judge=within_stock)` for multiple configurations. The callback receives every applicable `judge` check. Dispatch by `check["id"]` if you mix checks. The callback runs only in your Python process. Saved input JSON contains the rule definition. The workbench cannot run that function on replay.

Put a custom judge’s target, threshold and rubric version in its `judge` check. The alignment step compares the check definition. It cannot detect a changed target stored only in a callback or in extra case metadata.

### Add trials, frameworks or native checks

- Use `run_cases(..., repeats=3)` for fresh trials. Missing, duplicate or uneven trials yield `reliability.reason = "unbalanced_trials"`. A change in group, checks after applying defaults, judge title or a conflict in recorded user inputs under the [alignment rules](#compare-and-analyze-runs) yields `inconsistent_trials`. Both omit the aggregate reliability rates. For model, prompt and version combinations, [`run_matrix`](../agent_eval/experiments.py) calls `factory(config, session)`. Your factory resolves those labels to actual clients and behavior.
- For a new framework, start by exporting native events. To support another trace field, register a decoder in [adapters](../agent_eval/adapters/__init__.py) and preserve call IDs, turns and order.
- For a new check, update validation and scoring in [rules.py](../agent_eval/rules.py). Reuse the [selectors](../agent_eval/selectors.py) and add offline tests for pass, fail and missing evidence. See [Contributing](../CONTRIBUTING.md).
