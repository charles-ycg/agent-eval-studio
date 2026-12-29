# Two-stage review protocol

**Primary run.** One greedy local Qwen3-0.6B-4bit pass per SDK and item. LangGraph StateGraph and CrewAI sequential Crew each get an analyst and a reviewer. Each role gets one call with a 128-token response cap. Run each SDK in a fresh process. No cloud judge, model-generated code execution, deliberate errors, retries for wrong answers or selection by score.

| Task | Fixed sample before inference | What the analyst hands off | What the reviewer sees |
| --- | --- | --- | --- |
| HotpotQA | Rank all 458 literal yes/no questions in the distractor validation split by SHA-256 of `studio-hotpot-v1\n` followed by the ID. Take the first 60. | A yes/no decision and two 1-based page numbers, after reading the original question and all supplied passages. | Question, draft and the pages selected by the draft. An invalid selection returns an empty list. Final answer is yes or no. |
| Change review | Rank all 500 SWE-bench Verified test records by SHA-256 of `studio-review-v1\n` followed by the instance ID. Take the first 60. | Counts of distinct patch paths, test patch paths and FAIL_TO_PASS test identifiers, in that order. | The same three lists plus the analyst's counts. Check the numbers and return a triple. |

The two prefixes end with a single LF byte. Sample order is change review, then QA. The capture process only opens the input file. Its SHA-256 is `5d726f76ae5ca0128df103a50122f4e3eb767abd0d38a569bcec82fa4f084d21`. The separate answer file has SHA-256 `9dbfd169dc33b382680d33f3f14cc60c9a26cf9eb6b03d6257012fd269199018`. Each framework sees the same tasks. Do not pool frameworks as independent observations.

**Scope.** Change review is a derived metadata audit of real fixes, not solving SWE-bench. HotpotQA uses the original questions and answers. Two support titles define a page-level reference, not an official sentence-level score. Different sources can also support a correct answer. Reference pages are never supplied as an answer key during inference.

**Signals.** Distinguish wrong analyst facts from malformed responses. Count an incorrect intermediate decision only if its value parses and differs from the reference. Count a recovery when the final answer matches despite that earlier error. A recovery is not a failed final answer. Report malformed drafts, wrong final answers, wrong page choices and newly introduced errors separately. Preserve each raw reply and apply the same normalization to every evaluator. Require the complete output to match the grammar in [protocol.py](protocol.py). Case, whitespace around fields and trailing periods are immaterial. QA page order is immaterial. No number extraction from prose.

**Comparison.** For each SDK and suite count wrong, readable drafts that pass *both* AgentEvals strict and DeepEval exact tool IO, and also pass final-answer exact match. Report the released Studio checks that identify these cases and their event indices. Also run a direct intermediate equality check with OpenEvals as a matched control. Report zero when there is no extra detection. Hold source lookup fixed. Page lookup is a real local read chosen from the draft. The host issues lookups, not the LLM's native function-calling API. The comparison measures what each configured metric inspects, not framework-wide superiority. The supporting inputs are public research data, not private traffic.

**Integrity.** Report all sampled IDs and failed attempts. Do not replace a hard question or use upstream answers to repair a trace. If an infrastructure failure prevents capturing a complete run, preserve the partial output separately, fix the execution error, and label the rerun. Publish only case IDs, derived facts, short outputs, hashes, usage and verdicts. Keep source questions, passages and patches out of the repository.

## Follow-up plan

After inspecting the first model, repeat the full run with Qwen3-4B-Instruct-2507-4bit. The first model got no complete triples right. A larger model lets us check whether the same analysis is useful when the task is within reach. Retain both models, all 120 task IDs, both SDKs, all original prompts, the response budget and all scoring rules. Report this separately as a follow-up, with no replacement of an earlier result.

For each group, also count how often a wrong, readable draft is repeated unchanged in the final answer. This shows where a wrong answer first appeared. It does not establish that one role caused the next role's mistake. Keep the page check separate from the answer check. A wrong page pair can fail a strict tool check even if the answer is correct.

On the initial CrewAI run, a truncated reply interrupted collection on case 99. Capture now records incomplete replies as `[truncated]` or `[empty]`, with output hash and token counts. Both markers fail the format check. A full rerun matched the 98 completed records except for elapsed time. Those records count once.

After the first comparison, we added a second matched control in DeepEval. It applies ExactMatchMetric directly to the normalized draft, just as OpenEvals does. Both controls use the same reference as Studio. The original comparison and its definitions are unchanged.
