# When the reviewer fixes a bad handoff

[中文](#中文) · [Protocol](PROTOCOL.md) · [Data and licenses](SOURCES.md) · [Repeat local inference](RERUN.md) · [Checksums](evidence/SHA256SUMS)

In `django__django-16255`, two test files changed. The analyst counted one. The reviewer corrected the count to two in LangGraph and kept it at one in CrewAI. A final-answer check tells you which run passed. Checking the message between agents shows that **both analysts made the same mistake**.

## Try it offline

Run these commands from the source checkout with Python 3.10+. No API key, extra packages or model downloads are needed. The last command serves the recorded experiment locally.

```sh
mkdir -p runs
out=$(mktemp -d runs/review.XXXXXX)
python3 -m benchmarks.field.replay --model qwen4 --studio "$out/test.json" --details "$out/checks.jsonl"
python3 -m agent_eval serve "$out/test.json" --db :memory: --lang en
```

1. Open the address printed by the server. Set **Current** to `langgraph`.
2. In **Inspect**, switch **All cases** to **Passed, check handoff** and search for `django__django-16255`.
3. Compare step 4 (`1,1,1`) with step 5 (`1,2,1`). The numbers count paths in the patch, paths in the test patch and test IDs expected to go from failing to passing.
4. Switch back to **All cases** before switching to `crewai`. Its final answer is wrong, so the passed-only filter would hide it.

The filter includes any failed optional handoff check, including a different choice of articles. The narrower comparison below counts **wrong answers** separately. The tool receipt stores a digest. [Rebuild the sources](SOURCES.md) to inspect the lists and passages.

## What was tested?

We ran the same **120 distinct tasks** in [LangGraph 1.3.6 and CrewAI 1.15.54](runners.py), once per framework and model. Each run used two real local model calls. The 480 completed runs contain 960 calls. A second run of a question does not create a new question.

- **Reading.** 60 original yes/no [HotpotQA](https://hotpotqa.github.io/) questions. The analyst reads the passages and suggests an answer and two articles. The reviewer gets the question, the draft and the selected articles. The host returns an empty list for an invalid selection. Alternative articles may support the same answer.
- **Change review.** 60 real [SWE-bench Verified](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified) records. Both agents count files and tests in the same three lists. This measures metadata review only. No repository was patched or tested.

The host reads the sources and follows the analyst's page choice. This does not test native model tool selection. The frameworks wrap the prompts differently. A single pass on these subsets cannot establish which framework is better.

### What each check sees

[The adapter](records.py) gives the evaluators the same normalized answers, recorded calls, arguments and result digests. Each real read becomes a tool call. The draft and the final answer remain separate messages. [Parsing rules](protocol.py) distinguish malformed replies from readable but wrong answers.

| Check | What must match |
| --- | --- |
| AgentEvals 0.0.9 | [Strict trajectory match](https://docs.langchain.com/langsmith/trajectory-evals) against one reference. We also recorded unordered matching. |
| DeepEval 4.3.7 | [Tool correctness](https://deepeval.com/docs/metrics-tool-correctness) with exact order, inputs and outputs at threshold 1. We also recorded the default metric. |
| DeepEval and OpenEvals 0.2.6 | Each compares the final answer with the key. |
| Studio | The final answer decides whether the task passes. A separate optional check compares the analyst's answer with the key at step 4. Reading tasks also compare the selected pages with the annotated articles. |
| Direct comparison | DeepEval ExactMatchMetric and OpenEvals exact_match each grade the analyst's answer against the same key. |

### Results by task

Each row covers 60 tasks. **Fixed** counts wrong drafts corrected by the reviewer. **Broke** counts correct drafts that ended in a failed answer. **All four passed** requires both strict tool checks and both final-answer checks to pass. **Hidden** counts the runs in that column where a readable draft was wrong. A corrected error still earns a final pass.

| Model | Framework | Task | Final correct | Invalid draft | Wrong draft | Fixed | Broke | All four passed | Hidden |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.6B | LangGraph | Change review | 0 | 3 | 57 | 0 | 0 | 0 | 0 |
| 0.6B | LangGraph | HotpotQA | 24 | 35 | 14 | 0 | 0 | 0 | 0 |
| 0.6B | CrewAI | Change review | 0 | 9 | 51 | 0 | 0 | 0 | 0 |
| 0.6B | CrewAI | HotpotQA | 24 | 3 | 34 | 0 | 0 | 2 | 0 |
| 4B | LangGraph | Change review | 46 | 0 | 14 | 4 | 4 | 46 | 4 |
| 4B | LangGraph | HotpotQA | 48 | 0 | 11 | 6 | 7 | 40 | 5 |
| 4B | CrewAI | Change review | 43 | 0 | 17 | 0 | 0 | 43 | 0 |
| 4B | CrewAI | HotpotQA | 50 | 0 | 10 | 1 | 1 | 41 | 1 |

**First run, Qwen3-0.6B.** The model never corrected a readable wrong draft. It got none of the triples right. Always guessing `1,1,1` gets 32/60. Both reading runs had 59 final `yes` answers and one invalid reply. Always answering `no` gets 35/60. There were few opportunities for these checks to miss a corrected error.

**Follow-up, Qwen3-4B-Instruct-2507.** We kept the tasks and scoring rules after seeing the first result. Of 170 runs passing all four checks, 10 had a wrong draft. They cover 9 different questions because `5add11935542994734353827` appears in both frameworks. The reviewer fixed 11 errors overall. One of those runs already failed a tool check because the articles differed. In 12 other runs the reviewer changed a correct answer to a wrong one.

**What did the extra check add?** Studio points to the draft at step 4 in all ten cases. DeepEval and OpenEvals found those same ten when given that draft to score. Their direct draft checks agreed with Studio on all 480 runs. The comparison shows when to inspect a handoff. It establishes no exclusive detection advantage over a matching check.

For the 4B runs the workbench filter shows 17 LangGraph and 10 CrewAI cases. In 17 of those 27 runs the selected articles differed from the reference. The other ten are the cases in the last column. A different page choice deserves review and does not by itself make the answer wrong.

### Per-case evidence

The replay grades the events again in Studio and checks them against saved external scores. Use `--model qwen06` for the first run. Each output file must be new. Look for `draft_only` in `checks.jsonl` to find the last column. The file also shows invalid answers, page differences and repeated wrong answers. Two agents repeating the same answer does not prove that one caused the other to err.

| Model | Analyst and reviewer replies | External judgments |
| --- | --- | --- |
| Qwen3-0.6B | [LangGraph](evidence/qwen06-langgraph.jsonl) · [CrewAI](evidence/qwen06-crewai.jsonl) | [Scores](evidence/qwen06-external.json) |
| Qwen3-4B-Instruct-2507 | [LangGraph](evidence/qwen4-langgraph.jsonl) · [CrewAI](evidence/qwen4-crewai.jsonl) | [Scores](evidence/qwen4-external.json) |

[Reference answers](evidence/references.jsonl) · [Studio scoring](replay.py) · [External scoring](compare.py)

## Rerun the other evaluators

Use an isolated CPython 3.13.1 environment on macOS arm64 for the [pinned wheels](../tool_handoff/requirements-macos-arm64-py313.txt). Only installation needs network access. Use the same shell for the example. The comparison process disables telemetry, blocks network requests and never invokes an LLM judge.

```sh
mkdir -p runs
check=$(mktemp -d runs/score.XXXXXX)
python3.13 -m venv "$check/env"
py="$check/env/bin/python"
"$py" -m pip install --only-binary=:all: --require-hashes -r benchmarks/tool_handoff/requirements-macos-arm64-py313.txt
"$py" -m pip check
model=qwen4
python3 -m benchmarks.field.replay --model "$model" --pairs "$check/pairs.json"
"$py" -IB benchmarks/field/compare.py "$check/pairs.json" > "$check/result.json"
cmp "benchmarks/field/evidence/$model-external.json" "$check/result.json"
```

Exit status 0 with no output means the scores match byte for byte. Repeat with `model=qwen06` to verify the smaller model. To verify the source records too, follow [SOURCES.md](SOURCES.md) and add `--prepared "$work/prepared"` to the replay command.

## 中文

**最后答对了，能看出中间谁说错过吗？** 以 `django__django-16255` 为例，实际改动涉及 2 个测试文件。两个团队的第一位智能体都只数到了 1 个。LangGraph 的复核者改成了 2 个，CrewAI 的复核者还是报了 1 个。

在项目根目录运行下面的命令。用 Python 3.10 或更高版本就能看，不用下载模型。

```sh
mkdir -p runs
out=$(mktemp -d runs/review.XXXXXX)
python3 -m benchmarks.field.replay --model qwen4 --studio "$out/test.json" --details "$out/checks.jsonl"
python3 -m agent_eval serve "$out/test.json" --db :memory: --lang zh
```

1. 打开终端里的地址。「当前组」选 `langgraph`。
2. 在「逐例排查」中点「全部用例」，选「已通过，交接待核对」，搜索 `django__django-16255`。
3. 看第 4 步的 `1,1,1` 和第 5 步的 `1,2,1`。中间那个数就是改过的测试文件数。先切回「全部用例」，再选 `crewai`，就能看到同一题最后没改对的记录。

**怎么数？** 每个框架都做了相同的 60 道阅读题和 60 道代码改动统计题。统计题只数真实改动里的文件和测试数量。每题先答一次，再由另一个智能体复核。两个模型各跑了一遍，共 480 次任务，仍然只有 120 道不同的题。

上表最后一列只算第一位答错、第二位改对，而且 AgentEvals 和 DeepEval 检查工具调用也都通过的次数。Qwen3-0.6B 一次也没把能读懂的错误答案改对。换成 Qwen3-4B 后，LangGraph 有 9 次、CrewAI 有 1 次符合条件。其中有 1 题重复，共涉及 9 道题。另外还有 12 次把原先正确的答案改错了。

**为什么页面上更多？** 4B 的两组分别筛出 17 条和 10 条。除了上面的 10 次，还有 17 次虽然答对，但选的文章和标注者不同。这些文章也可能支持答案，需要人来核对。

Studio 在第 4 步标出传错的答案。让 DeepEval 和 OpenEvals 也单独检查这一步，全部 480 次的判断都一致。想自己验证，可以[重新运行第三方评分](#rerun-the-other-evaluators)、[核对原题](SOURCES.md)或[在本机重新跑两套智能体](RERUN.md)。
