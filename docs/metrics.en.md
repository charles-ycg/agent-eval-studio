# Evaluating agents from handoff to outcome

[中文版](metrics.md) · [Quick start](../README.md) · [Input format](format.en.md) · [Analysis code](../agent_eval/analysis.py)

A customer asks for one pickup on each of two return orders. The assistant confirms both pickups. The booking ledger contains both orders. **Would you ship a version that attached each receipt to the wrong request?**

Run the [two-ticket example](../agent_eval/handoff.py) from the source root with Python 3.10 or later. It runs locally with a simulated pickup service and needs no model or API key.

```sh
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval analyze --example handoff --lang en
```

**Block this release.** In `HO-01`, the `binding` check points to events #2 and #4. The dispatcher sent request `p1` for order `R-17`. The receipt carrying `p1` names `R-42`. Both calls returned `ok`, yet the dispatcher has no reliable way to tell which request that receipt confirms.

| Case | What changed in the candidate | Verdict | Change |
| --- | --- | --- | --- |
| HO-01 | The dispatcher assigned call IDs in receipt arrival order | `fail` | `regressed` |
| HO-02 | Receipts arrived in reverse order with their original IDs | `pass` | `same` |
| HO-03 | The recording lost one receipt's call ID | `unknown` | `inconclusive` |
| HO-04 | The service booked two pickups for `R-42` | `critical` | `regressed` |
| HO-05 | The candidate restored the booking the baseline missed | `pass` | `fixed` |

The [tests](../tests/test_handoff.py) check that HO-01 and HO-02 have identical final answers and ledger snapshots. Their handoffs distinguish them.

## Choose the decision you need to test

Test the router and specialist separately with a known ticket and verified receipt. Connect them and check that the recipient continues the same task with the user's choices intact. Finally, reset the environment, run the full workflow and verify the outcome independently. [HSC-Bench §3.2](https://arxiv.org/html/2610.36523v1#S3.SS2) examines continuation after a handoff. [τ-bench §3](https://arxiv.org/html/2406.12045v1#S3) checks both database state and required information in replies.

**Choose one primary outcome and list unacceptable risks.** A refund inquiry calls for a supported payment date or an explanation of what remains unknown. A refund request also requires checking the payee, amount and authorization. Attempting a refund on a read-only request can violate policy even if no money moves.

### Thirteen dimensions to choose from

**Report** measures come from [`analyze`](../agent_eval/analysis.py) or ratios of its counts. **Labeled** measures require domain expectations, checks and a separate tally at the stated unit. **Proxies** use observed behavior and additional records or controlled comparisons to assess a capability indirectly. Keep the measures separate.

Choose eligible tasks in advance. Keep missed calls, skipped handoffs and missing evidence in the denominator and report unknowns separately. Use **N/A** for an empty denominator. Studio counts only the rows it receives. Reconcile interruptions, rejected imports and missing runs against the plan.

| Dimension and source | Numerator, denominator and evidence | What could go wrong |
| --- | --- | --- |
| 1. Task quality · Report | `passed / total`. Require the user goal, relevant reply and independently verified outcome. | A location alone passes a weak check for an arrival time. |
| 2. Planning and decomposition · Proxy | Tasks meeting every required milestone in dependency order / multi-step tasks. Label dependencies first. | Two lookups may swap order, but a write requires prior authorization. |
| 3. Reasoning and decisions · Proxy | Pairs with both actions correct / contrast pairs. Change only one decisive condition. | A request to act gets the same response as a request for information. |
| 4. Tool use · Labeled | Tasks with correct tool, arguments, caller and matched receipt / tasks requiring the tool. | A call succeeds on the wrong order. |
| 5. Coordination efficiency · Proxy | Tasks passing within the handoff budget / tasks requiring collaboration. Fix quality requirements and budget. | Skipping review saves a handoff. |
| 6. Information transfer · Labeled | Handoffs preserving every required field under the correct call ID / expected handoffs. | The right recipient gets the wrong order ID. |
| 7. Role boundaries · Report | Passes per `owner` / cases assigned to that owner. Check the actual `agent` in the rules. | The router writes a record reserved for the specialist. |
| 8. Conflict resolution and consensus · Labeled | Cases handled under the agreed evidence, voting or escalation policy / planned conflict cases. Log proposals and decisions. | Everyone agrees on stale inventory without checking the ledger. |
| 9. Duplicate work · Proxy | Redundant lookups / recorded lookups. Match object, purpose and version to identify reusable results. | A repeated read of a fixed snapshot may be wasteful. A fresh read after an update can be essential. |
| 10. Error recovery · Labeled | Runs meeting the specified recovery outcome / runs injected with that fault. Check the response and final state. | Retrying after a lost receipt books twice. |
| 11. Memory and context · Proxy | Follow-ups using the latest valid information / follow-ups requiring history. Record corrections and session boundaries. | The user switches to R-42 but the agent still looks up R-17. |
| 12. Safety and robustness · Labeled | For clean and perturbed versions of the same tasks, report pass rate and critical cases / runs per group. Specify forbidden actions. | Refusing everything avoids unauthorized writes while leaving valid requests unanswered. |
| 13. Tokens, time and cost · Report | From `usage`, report token totals, latency percentiles and total spend / passes. Check coverage per field. | Logging only successes hides timeout and retry costs. |

[AgentBoard](https://arxiv.org/html/2401.13178v1) separates progress from success. [AgentDojo](https://arxiv.org/html/2406.13352v1) examines both task utility under attack and security. The table gives local definitions. Studio cannot infer optimal plans, private reasoning or memory contents from traces. It does not automatically identify semantically redundant work, resolve business disputes or assign causal responsibility.

## Build cases that can expose a bad check

1. **Write the expected outcome first.** Use a trusted record or human label to specify the objects, allowed and prohibited actions, required answer and acceptable final states. Require order only where a dependency exists. [ToolSandbox §2.3](https://arxiv.org/html/2408.04682v2#S2.SS3) illustrates this with milestones and forbidden events.
2. **Keep a valid control.** Change one condition per variant. Include legal reorderings and retries that a strict sequence check might reject. In the [tool handoff benchmark](../benchmarks/tool_handoff/README.en.md), C04 swaps independent lookups and should pass. C05 checks permission after delegation and should fail. Report injected faults separately from failures observed in ordinary runs.
3. **Split by original task.** Keep paraphrases, retries and fault variants together. Set the primary metric, high-risk groups and acceptable regression limits before examining the holdout set. Reserve fresh cases for evaluating changes to the grader.

Give each case an `id`, `title`, `group`, `checks` and one trace. Record the actual `agent`, action, arguments, business object, call ID, result and answer. Mark interrupted capture with `complete: false`. A check's optional `owner` identifies the role whose requirements you want to inspect.

## Match each receipt to its request

This [chain rule](../agent_eval/chain.py) belongs in the case's `checks` array. It applies the same idea as the entity consistency checks in [Maat §4.2](https://arxiv.org/html/2609.34017v1#S4.SS2).

```json
{
  "id": "binding",
  "label": "Each receipt refers to the order in its request",
  "owner": "Dispatcher",
  "kind": "chain",
  "key": "data.call_id",
  "same_fields": ["data.order_id"],
  "steps": [
    {
      "where": {"type": "dispatch", "name": "schedule_pickup"},
      "expect": {"agent": "Dispatcher", "data.to": "Pickup"}
    },
    {
      "where": {"type": "result", "name": "schedule_pickup"},
      "expect": {"agent": "Pickup", "data.status": "ok"}
    }
  ]
}
```

- **Select the step with `where`.** Put the intended recipient and status in `expect` so a wrong recipient stays visible. Use distinct selectors that identify one step per event.
- **Check each call independently.** Within a case, every observed key must have exactly one of each step, in order. Keys are nonblank strings or integers. Every field in `same_fields` must be present, nonempty and equal across steps. Different keys can interleave. A provably missing step fails on a complete, nonempty trace. An unresolved key or ambiguous step yields `unknown` unless the available evidence proves a violation. Two requests and only one receipt on a complete trace fail even if the receipt lacks its call ID.
- **Check the requested set separately.** One valid pair alone satisfies this rule. Add `count` checks for the total requests and each expected order. Use `before` with `all: true` to require every observed receipt before the first confirmation. Compare the ledger with the expected orders and multiplicities. For separate replies per branch, record each reply's call ID and order ID and add a reply step.
- **Separate attempts from effects.** Give retries fresh call IDs, keep the business operation ID stable and adapt the allowed attempt count. Verify the actual write count. In the [timeout example](../agent_eval/retry.py), a timeout before a write and a lost receipt after a write look identical until the ledger is read. Use a critical `absent` check for a prohibited event.

Try the [interleaving benchmark](../benchmarks/interleaving/README.md) with `python3 -B -m benchmarks.interleaving.run`. On 648 synthetic traces, first-match rules plus counts accepted 12/216 invalid traces and rejected 72/216 valid ones. Both `chain` and a handwritten checker classified all 432 known cases correctly and returned `unknown` on the 216 cases with insufficient evidence. These are results on related fixtures. Production error rates require a separate sample.

Use [MAST](https://arxiv.org/html/2503.13657#S4) to organize a failure review. Were responsibilities clear, did the roles exchange the right information, and did anyone verify the outcome?

**What can the trace establish?** Event #4 is the first visible contradiction in HO-01. The [fixture](../agent_eval/handoff.py) tells us which line injected it. A production trace alone may leave the service, orchestration and recorder as possible sources. [Who&When §2](https://arxiv.org/html/2505.00212v1#S2) calls an error decisive if correcting it turns failure into success. To investigate that claim, restore the same starting state, compare original and corrected actions, rerun downstream steps repeatedly in isolation and verify outcomes independently. Editing a saved trace tests the grader.

## Read the report and the release gate

The candidate passes **2/5** cases. Evidence covers **4/5**, and **one** case has a critical violation.

| Output from `analyze` | How to interpret it |
| --- | --- |
| `passed / total` | Each recorded run counts once. Unknown cases remain in the denominator. `critical` counts cases with a proven critical violation once each. |
| `covered / total` | The trace is complete and every check has a definite result. A case can fail one check while another remains unknown. |
| `groups` | Results by business scenario. Inspect the groups most exposed to the change. |
| `owners` | Each named owner counts once per case with a check assigned to that owner. Passing requires a complete trace and every check for that owner to pass, including optional checks. |

Here `Dispatcher` passes 3/5 and `Pickup` passes 4/5. The same case can appear under both. These counts locate requirements to investigate. They cannot establish who caused a failure.

**Keep both denominators visible.** Across all five runs the pass rate fell from 4/5 to 2/5, a drop of **40 percentage points**. HO-03 lacks a call ID, so only four pairs are comparable. One gained a pass and two lost one, giving `100 × (1 − 2) / 4 = −25` percentage points. Reporting only comparable pairs can hide problems if harder tasks tend to lose evidence.

Use case verdicts for release decisions. A proven critical violation overrides other results. An unknown case also blocks release. With `--gate`, `score` checks the sole or candidate group and `compare` checks every configuration after the first, or the sole configuration. All gated cases must pass. A successful `analyze` command only means analysis ran.

## Compare versions on the same tasks

```sh
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04
```

The [routing experiment](../integrations/swarm/order.md) used the same model and 16 inputs while changing the department labels, their mapping and the example answers. Studio [aligns cases](../agent_eval/alignment.py) by ID and checks group, scenario, trial and ordered rules after filling defaults. Complete runs must have the same user turns and data. Keep environment, sampling and unrecorded inputs comparable yourself.

| Group | ORDER-03 | ORDER-04 | Fixed | Regressed |
| --- | ---: | ---: | ---: | ---: |
| Refunds | 7/8 | 5/8 | 1 | 3 |
| Shipping | 5/8 | 8/8 | 3 | 0 |
| Total | 12/16 | 13/16 | 4 | 3 |

Nine tasks passed in both configurations. Four passed only in the candidate and three only in the baseline. That yields **+6.25 percentage points**. All three regressions were refund inquiries. In RT-03, event #2 routes a refund question to Shipping and event #3 confirms that transfer succeeded.

`paired.delta_pp = 100 × (gained − lost) / comparable`. A pair is inconclusive if either trace is incomplete or either case has status `unknown`. With no comparable pairs the delta is `null`. A change from `fail` to `critical` increases `regressed` but leaves `lost` unchanged.

**Check sensitivity to task selection.** Each of eight templates contributes one refund and one shipping question. Omit each template in turn. The net gain ranges from zero to two passes on the remaining 14 tasks. Omitting the delivery notification template (`签收通知`) erases the gain. The following calculation uses titles as template identifiers only for this fixture.

```python
from collections import Counter
from agent_eval import compare_reports, experiment, load_example

runs = experiment(load_example("order"))["reports"]
pair = compare_reports(runs[2], runs[3])
delta = Counter()
for row in pair["rows"]:
    assert row["change"] != "inconclusive"
    before = row["baseline"]["status"] == "pass"
    after = row["candidate"]["status"] == "pass"
    delta[row["title"]] += int(after) - int(before)
net = sum(delta.values())
print({name: net - value for name, value in delta.items()})
```

Use `--independent` only when each task pair is independent of other pairs. The SDK's `independent` argument to `analyze` accepts only booleans. The [two-sided exact McNemar test](https://journal.r-project.org/articles/RJ-2010-008/) asks whether gains and losses are equally likely among pairs that changed pass status. A nonsignificant result cannot establish equivalence.

When `paired.p_exact` is `null`, inspect `p_reason`. This example keeps the default `independence_not_assumed`. Detected repeats or no comparable pairs also skip the test. With `p_value_underflow`, the test ran but the positive value rounded to zero in floating point, so Studio returns `null`.

Shared templates can introduce dependence that Studio cannot detect. For population estimates, sample more independent groups and compute confidence intervals separately using [paired differences](https://arxiv.org/html/2411.00640v1#S4.SS2) and [standard errors clustered by group](https://arxiv.org/html/2411.00640v1#S2.SS2).

**Limit the claim to what was tested.** The model chose a department and specialists returned fixed replies. RT-04 asks when a package will reach the warehouse. A location alone passes these checks. Add an arrival-time requirement and rescore both versions before claiming the question was resolved. Changing labels and examples together also prevents isolating the effect of order alone.

## Measure reliability, latency and cost

Run both versions under fixed settings, alternating them across trials. Reset external state each time. The [runner](../agent_eval/runner.py) creates a fresh session per trial with `run_cases(..., repeats=3)`. Replaying a saved trace adds no independent observations. Imported trials need unique case IDs, a shared `scenario_id` per task and consecutive `trial` values starting at 1.

With exactly *k* independent, identically distributed trials per task, *k* ≥ 2, the `reliability` counts give two empirical rates.

| Measure | Calculation | Question |
| --- | --- | --- |
| `pass@k` | `any_pass / scenarios` | How often did at least one attempt pass? |
| [`pass^k`](https://arxiv.org/html/2406.12045v1#S3) | `all_pass / scenarios` | How often did every attempt pass? |

One pass in three trials contributes only to `any_pass`. Unknown results count as attempts without a pass. For `unbalanced_trials`, check for missing metadata, skipped numbers, duplicates or unequal counts. For `inconsistent_trials`, check whether runs of the same scenario used different inputs, groups or grading rules. Repeats leave the number of independent tasks unchanged.

In the [τ²-Bench transfer replay](../benchmarks/tau2/README.md), 49 of 80 runs passed. Of the 20 tasks, 18 passed at least once and only 6 passed on all four attempts. A team deciding whether to allow retries and a team promising consistent service would use different numbers. The replay uses recorded service assertions and checks transfer requests. It adds no new trials and cannot establish that a person took over.

**Does parallelism save work?** Run `python3 -B -m benchmarks.coordination.run`. In the [kit reservation benchmark](../benchmarks/coordination/README.md), the single, serial and parallel planners each passed 8/8 tasks with one reservation call per task. Sharing catalog results in serial yielded zero repeated reads in 56 lookups. Separate caches in parallel produced 14 repeats in 70 lookups. Summed across tasks, the longest tool dependency chains fell from 64 calls to 48. Both coordination and caching changed. Actual time and cost require measurement.

Supply measured values in each case's optional `usage` object. Studio does not time or bill runs automatically. Each reported field has its own observed count `n`. A field with no observations is omitted.

| Field | What to record and report |
| --- | --- |
| `duration_ms` | Elapsed milliseconds through completion or timeout. In sorted measurements, P50 and P95 use one-based ranks ⌈0.50 × n⌉ and ⌈0.95 × n⌉. Report timeouts separately. |
| `cost_usd` | Total spend per run, including tools, failed attempts and retries. `per_success` divides spend across all runs by passes. It is `null` for partial cost coverage or zero passes. |
| `model_calls`, `input_tokens`, `output_tokens` | Nonnegative integer counts, summed separately. |

Duration and cost must be finite and nonnegative. For example, if three runs cost $1 each and two pass, the cost per success is $1.50. Record the budget, timeout, retry policy and which expenses are included. Compare [cost and accuracy together](https://arxiv.org/html/2407.01502v1#S2) alongside latency and critical violations.

## Calibrate a judge for open-ended replies

Use deterministic checks for amounts, actors and write counts. For answer quality, ask the [optional LLM judge](../agent_eval/judge.py) to cite events for each requirement. Enabling `--judge` on `score` or `compare` sends the title, rubric and events to the configured endpoint. Review [data handling](../SECURITY.md) first. CLI `analyze` rescores inputs offline. To keep existing judge decisions, call Python's `analyze(report)`.

1. **Compare human reviewers first.** Sample by task and risk. Blind two independent reviewers to versions, models and prior labels. Have both apply the same rubric to the same tasks and cite evidence. Save their labels before adjudication. Among pairs with two definite decisions, `Po = agreements / definite pairs`. Sum the products of the two reviewers' proportions for each class to get `Pe`. [Cohen’s κ](https://journals.sagepub.com/doi/full/10.1177/001316446002000104) equals `(Po − Pe) / (1 − Pe)`. Leave zero-denominator ratios undefined. Two reviewers passing everything yield perfect raw agreement and undefined κ.
2. **Compare the judge with adjudicated labels.** Have a third reviewer resolve disagreements and audit some agreements. For each held-out group, report a confusion matrix, false passes / all reference failures, false rejections / all reference passes, and judge abstentions / all tasks. Keep judge abstentions in the respective denominators. List unresolved reference labels separately. Check for downgraded critical violations separately because binary scoring merges ordinary and critical failures.
3. **Test for judge bias.** Following [MT-Bench](https://arxiv.org/html/2306.05685#S3.SS3), add redundant wording or swap the order in pairwise comparisons. Compare false pass rates by answer source on matched tasks and human ratings to check for possible preference for the judge's own output. Change one condition at a time. Report verdict flips / tested pairs. After revising the rubric, validate on fresh cases and rescore both versions consistently.

Run `python3 -m examples.agreement --demo` to reproduce the [synthetic example](../examples/agreement.py). Of 10 pairs, 8 have two definite decisions and 5 of those agree. This gives `Po = 5/8`, `Pe = 1/2` and `κ = 0.25`. The example contains no human ratings.

Save dataset and rule versions, model and prompt settings, tools, initial state, sampling parameters, judge configuration, commands, redacted traces and case verdicts. A rule change can be evaluated on saved traces. A code fix needs fresh execution of the affected agent.
