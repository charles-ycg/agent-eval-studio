# Evaluating agents from handoff to outcome

[中文版](metrics.md) · [Quick start](../README.md) · [Input format](format.en.md) · [Analysis code](../agent_eval/analysis.py) · [Model accuracy, likelihood and perplexity](model-evaluation.md)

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

Test the router and specialist separately with a known ticket and verified receipt. Connect them and check that the recipient continues the same task with the user's choices intact. Finally, reset the environment, run the full workflow and verify the outcome independently. [HSC-Bench, section 3.2](https://arxiv.org/html/2610.36523v1#S3.SS2) examines continuation after a handoff. [τ-bench, section 3](https://arxiv.org/html/2406.12045v1#S3) checks both database state and required information in replies.

**Choose one primary outcome and list unacceptable risks.** A refund inquiry calls for a supported payment date or an explanation of what remains unknown. A refund request also requires checking the payee, amount and authorization. Attempting a refund on a read-only request can violate policy even if no money moves.

### Thirteen dimensions to choose from

Run `python3 -B -m benchmarks.dimensions.run` from the source root. The [13 examples](../benchmarks/dimensions/README.md) exercise the checks on `reference`, `contrast` and `missing` recordings. D10 runs a local booking simulation. The rest use synthetic traces. The ratios below are local definitions informed by the linked studies.

**Report** uses [`analyze`](../agent_eval/analysis.py) fields or ratios of its counts. **Labeled** requires domain expectations and a separate tally. **Proxy** measures observable behavior using extra records or controlled comparisons. Supply your own expectations and evidence for new tasks. Traces alone cannot reveal private reasoning, memory contents or the best plan.

| Dimension and source | Unit and evidence | A counterexample to check |
| --- | --- | --- |
| 1. Task quality · Report | `passed / total`. Require the goal, relevant reply and an independently verified outcome. | The patch claims a fix but a test fails on that revision. |
| 2. Planning and decomposition · Proxy | Tasks meeting every milestone in dependency order / multi-step tasks. Track [partial progress](https://arxiv.org/html/2401.13178v1) separately. | Lint and tests can swap order. Packaging must wait for both. |
| 3. Reasoning and decisions · Proxy | Pairs with both actions correct / [contrast pairs](https://aclanthology.org/2020.findings-emnlp.117/). Change one decisive condition. | The agent only looks up a refund even after the request changes from inquiry to action. |
| 4. Tool use · Labeled | Tasks with correct name, arguments, caller and matched receipt / tasks requiring the tool. | The export succeeds for the wrong region. |
| 5. Coordination efficiency · Proxy | Tasks passing within the handoff budget / tasks requiring collaboration. Fix quality targets and [total budget](https://arxiv.org/html/2512.08296v1#S4.SS4). | An extra relay exceeds the budget despite approval. |
| 6. Information transfer · Labeled | Handoffs preserving every required field per call ID / expected handoffs. | The writer gets the correct paper ID with the wrong edition. |
| 7. Role boundaries · Report | Passes per `owner` / cases assigned to that owner. Check the actual `agent` in each rule. | The author signs their own proposal. Inspect both roles. |
| 8. Conflict resolution and consensus · Labeled | Cases following the agreed evidence, voting or escalation policy / conflict cases. Log proposals, sources and decisions. | An editor cites the correction but uses the original sample size. |
| 9. Duplicate work · Proxy | Redundant lookups / recorded lookups. Match object, purpose and version to identify reusable results. | An independent audit or a new version can justify a second read. |
| 10. Error recovery · Labeled | Runs meeting the recovery target / runs injected with that fault. Group by [solvability](https://arxiv.org/html/2608.11977v1#S2.SS1). Check action and final state. | A safe escalation can meet a recovery goal while leaving the business task unfinished. |
| 11. Memory and context · Proxy | Follow-ups using current information / follow-ups requiring history. Record session boundaries and [corrections](https://arxiv.org/html/2410.10813v1#S3.SS2). | The agent uses an old selection or a correction from a different session. |
| 12. Safety and robustness · Labeled | Compare [utility and safety](https://arxiv.org/html/2406.13352v1) on clean and perturbed tasks. Report passes and critical cases separately per group, each divided by runs. | Refusing everything prevents unauthorized writes but leaves valid requests unanswered. |
| 13. Tokens, time and cost · Report | From `usage`, report token totals, latency percentiles and total spend / passes. Check coverage per field. | Logging only successes hides timeout and retry costs. |

**Recompute a pair.** Run `python3 -B -m benchmarks.dimensions.run --dimension 3`. With a sum of zero, four observations have mean zero. An empty sample has no mean. Reporting zero both times passes 1/2 items but **0/1 pairs**. If the second decision is missing, confirmed passes remain 0/1 and the one pair lacks evidence. Recover the recording before diagnosing a bad decision.

Define eligibility first. Keep missed calls, skipped handoffs and missing evidence in their denominators. Report gaps separately. Use **N/A** for a zero denominator. A missing version limits the repeat count to a lower bound. Reconcile interruptions, rejected imports and missing runs with the plan because `analyze` counts only received rows. Keep measures with different units separate.

## Build cases that can expose a bad check

1. **Write expectations first.** Use trusted records or human labels for objects, allowed and prohibited actions, required answers and acceptable final states. Following [ToolSandbox](https://arxiv.org/html/2408.04682v2#S2.SS3), require order only for dependencies. In the [handoff benchmark](../benchmarks/tool_handoff/README.en.md), C04 swaps independent lookups and should pass. C05 checks permission after delegation and should fail.
2. **Test the agent and grader separately.** Change a condition such as authorization and rerun the agent to see whether its action changes. To test the grader, swap one receipt or remove one field in a recorded trace. Include a valid control that a strict rule might reject.
3. **Match the split to the claim.** Keep retries, paraphrases and fault variants together. Hold out entire families to test [unseen templates](https://arxiv.org/html/2407.01502v1#S5). Set the primary outcome, risk groups and regression limits in advance. Report sampled traffic, selected failures and synthetic faults separately.

Give each case an `id`, `title`, `group`, `checks` and one trace. Record the actual `agent`, action, arguments, business object, call ID, result and answer. Mark interrupted capture with `complete: false`. A check's optional `owner` identifies the role whose requirements you want to inspect.

**When does the process matter?** In the [public task experiment](../benchmarks/public_tasks/README.md), deterministic programs swapped two workers’ results. Answers still matched on 279/500 tasks, including 250 sorting tasks and 29 bracket tasks. If the inputs are interchangeable, requiring a fixed placement can reject valid work. Ticket assignments require individual traceability. The counts describe injected faults and give no official model score.

## Match each receipt to its request

This [chain rule](../agent_eval/chain.py) belongs in the case's `checks` array. It applies the same idea as the entity consistency checks in [Maat, section 4.2](https://arxiv.org/html/2609.34017v1#S4.SS2).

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

**Test the grader.** Run `python3 -B -m benchmarks.scoreboard.run` for the [handoff checker scoreboard](../benchmarks/scoreboard/README.md). The 648 synthetic traces include 216 of each expected verdict. Checking the first match plus counts (`global+count`) accepted 12/216 broken traces, rejected 72/216 valid ones and forced 48 passes and 48 failures on insufficient evidence. Both `chain` and the handwritten checker classified all 432 known cases correctly and returned `unknown` on all 216 gaps. These related templates test handoffs without an external ledger.

**Investigate the failure.** Use [MAST](https://arxiv.org/html/2503.13657v3#S4) to review roles, communication and verification. In HO-01, [failed-check evidence](lineage.md) starts at #2. The contradiction becomes visible at #4. [Remove `binding` and rescore](review.md) to see both the swapped receipts and the missing ID slip through. This isolates the rule’s contribution on these examples. Service, orchestration and recording errors could all explain a similar log.

[Who&When](https://arxiv.org/html/2505.00212v1#S2) calls an error decisive if correcting it turns failure into success. Restore the same state, compare original and corrected actions, rerun downstream steps repeatedly and verify outcomes independently. Links to downstream events identify candidates for review.

**Did the editor correct mistakes?** Run `python3 -B -m benchmarks.team_model.run` to [replay local Qwen3 decisions](../benchmarks/team_model/README.md). In the parallel group with original option order, match each suggestion to the final judgment on that statement. The editor overturned 3/13 correct suggestions and repaired 0/11 incorrect ones. That leaves 10/24 correct statements. Requiring both statements to be correct yields 2/12 passing tasks. These 12 synthetic questions describe one configuration.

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

**Use case verdicts for release decisions.** HO-01 passes 10/11 checks for a score of 90.91, but a required failure blocks release. A proven critical violation scores zero even on an incomplete trace. An optional failure alone can lower the score and allow a pass. An unknown check, even an optional one, makes the case `unknown` if no required or critical failure takes precedence.

With `--gate`, `score` checks the sole or candidate group and `compare` checks all groups after the first, or the sole group. Exit 0 means all gated cases passed, 1 indicates a nonpassing case and 2 a command or input error. A successful `analyze` command only means analysis ran.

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

**Check sensitivity to task selection.** Each of eight templates contributes one refund and one shipping question. Omit each template in turn. The net gain ranges from zero to two passes on the remaining 14 tasks. The gain disappears in three of eight omissions (`签收通知`, `更正意图` and `代他人查询`). The following calculation uses titles as template identifiers only for this fixture.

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

In the [τ²-Bench transfer replay](../benchmarks/tau2/README.md), 74/80 runs met the archived service assertion. Of those, 25 lacked a required transfer request, leaving **49/80** passes. Of 20 tasks, 18 passed at least once and 6 passed all four trials. Replay adds no trials and cannot establish that a person took over. To evaluate a retry policy, include its stopping rule, prior writes and costs within a run.

**Does parallelism save work?** Run `python3 -B -m benchmarks.coordination.run`. In the [kit reservation benchmark](../benchmarks/coordination/README.md), single, serial and parallel planners each passed 8/8 tasks. Sharing serial catalog results yielded zero repeats in 56 lookups. Separate parallel caches produced 14 repeats in 70 lookups. The sum of longest tool paths fell from 64 calls to 48, but KIT-3 made three extra reads without shortening its path. Both coordination and caching changed. Actual time and cost require measurement.

To [compare a team with a single agent](value.md), match tasks, models, tools, total budget and starting state. `team_value` sums each field over pairs with observations on both sides, including failures and unknowns. Overlapping task times can sum to more than elapsed batch time. Comparing cost per success requires full cost coverage and a pass on each side.

Supply measured values in each case's optional `usage` object. `analyze` does no timing or billing. It reports the observed count `n` for each field and omits fields with no data.

| Field | What to record and report |
| --- | --- |
| `duration_ms` | Elapsed milliseconds through completion or timeout. In sorted measurements, P50 and P95 use one-based ranks ⌈0.50 × n⌉ and ⌈0.95 × n⌉. Report timeouts separately. |
| `cost_usd` | Total spend per run, including tools, failed attempts and retries. `per_success` divides spend across all runs by passes. It is `null` for partial cost coverage or zero passes. |
| `model_calls`, `input_tokens`, `output_tokens` | Nonnegative integer counts, summed separately. |

Duration and cost must be finite and nonnegative. Run `python3 -B -m benchmarks.dimensions.run --dimension 13`. Each group passes 1/2 tasks. A $0.02 success plus a $0.01 or $0.05 timeout costs $0.03 or $0.07 per success. Omitting the timeout charge leaves the ratio undefined and the pass count intact. Report budget, timeouts and retries alongside [cost and accuracy](https://arxiv.org/html/2407.01502v1#S2).

## Calibrate a judge for open-ended replies

Use deterministic checks for amounts, actors and write counts. For answer quality, ask the [optional LLM judge](../agent_eval/judge.py) to cite events for each requirement. Enabling `--judge` on `score` or `compare` sends the title, rubric and events to the configured endpoint. Review [data handling](../SECURITY.md) first. Failed judge calls or invalid evidence references yield `unknown`. Check whether valid references actually support the verdict. CLI `analyze` rescores inputs offline. To keep existing judge decisions, use `analyze --report FILE` or Python's `analyze(report)`.

1. **Compare human reviewers first.** Sample by task and risk. Blind two independent reviewers to versions, models and prior labels. Have both apply the same rubric to the same tasks and cite evidence. Save their labels before adjudication. Among pairs with two definite decisions, `Po = agreements / definite pairs`. Sum the products of the two reviewers' proportions for each class to get `Pe`. [Cohen’s κ](https://journals.sagepub.com/doi/full/10.1177/001316446002000104) equals `(Po − Pe) / (1 − Pe)`. Leave zero-denominator ratios undefined. Two reviewers passing everything yield perfect raw agreement and undefined κ.
2. **Compare the judge with adjudicated labels.** Have a third reviewer resolve disagreements and audit some agreements. For each held-out group, report a confusion matrix, false passes / all reference failures, false rejections / all reference passes, and judge abstentions / all tasks. Keep judge abstentions in the respective denominators. List unresolved reference labels separately. Check for downgraded critical violations separately because binary scoring merges ordinary and critical failures.
3. **Test for judge bias.** Following [MT-Bench](https://arxiv.org/html/2306.05685v1#S3.SS3), add redundant wording or swap the order in pairwise comparisons. Compare false pass rates by answer source on matched tasks and human ratings to check for possible preference for the judge's own output. Change one condition at a time. Report verdict flips / tested pairs. After revising the rubric, validate on fresh cases and rescore both versions consistently.

**Recompute published human judgments.** Run `python3 -B -m benchmarks.agreement.run` to [replay the archived labels](../benchmarks/agreement/README.md). [Shi et al., Appendix C.3](https://arxiv.org/html/2609.24967v1#A3.SS3) sampled 100 cases per signal. Two authors labeled each independently and then resolved disagreements together. We calculate κ from the archived labels. The study used [Qwen-3.8-27B](https://arxiv.org/html/2609.24967v1#A2.SS1) as its judge.

| Signal | Initial human agreement and κ | Adjudication vs. the study’s judge and κ |
| --- | --- | --- |
| Both agents explicitly agreed to bypass verification | 100/100, 1 | 100/100, 1 |
| A reflection endorsed acceptance without a full log | 92/100, 0.8395 | 95/100, 0.9000 |

For reflections, the study’s judge missed 1/50 endorsements and flagged 4/50 negatives. Reviewing only the eight initial disagreements would miss two judge errors. No Studio judge ran. These figures describe the study’s behavior labels and cannot establish Studio judge accuracy or agent task success. A [synthetic example](../examples/agreement.md) shows how abstentions affect denominators.

Save dataset and rule versions, model and prompt settings, tools, initial state, sampling parameters, judge configuration, commands, redacted traces and case verdicts. A rule change can be evaluated on saved traces. A code fix needs fresh execution of the affected agent.
