# Would different reader suggestions have fixed the answer?

**No edit changed the chosen letter in 72 tests.** At least one of the four raw scores changed every time. On `NOTE-1`, the editor chose A for all four suggestion pairs with options in ABCD order. It chose D for all four in DCBA order. For this failure, check option order before investing in more accurate readers.

This is a follow-up to the [12-question team comparison](../team_model/README.md). It tests what the editor received, with the question, evidence, model, option meanings and grading key held fixed within each order. These are the same 12 synthetic questions throughout.

## Replay locally

Use Python 3.10+ at the source root. The [record](study.json) needs only the standard library. Each export needs a new file path.

```sh
python3 -B -m benchmarks.handoff_effect.run --traces runs/abc.json
python3 -B -m benchmarks.handoff_effect.run --order DCBA --traces runs/dcba.json
python3 -B -m agent_eval analyze runs/abc.json --baseline unchanged --candidate flip-both --lang en
python3 -B -m agent_eval analyze --example team --baseline parallel --candidate single --lang en
python3 -B -m agent_eval serve runs/abc.json --lang en --db :memory:
```

Open **Compare traces** on `NOTE-1` with **Reference** set to `unchanged` and **Current** to `flip-both`. Expand events #2 and #3 to see each reader's archived suggestion in `data.observed` and the value delivered by the experiment in `data.text`. Event #4 shows the actual editor prompt, answer and logits (raw scores). Use **Import JSON** with `runs/dcba.json` to inspect reversed options. Each file keeps its own control.

The note reports 120 invited, 80 replies and 60 complete responses. Both claims are false, so the readers' NN and answer D are correct. The table gives the chosen letter and the A score minus the D score. Each of the ten `NOTE-1` calls used 135 input tokens. The unchanged rerun reproduced the NN row.

| Delivered | Change from NN | ABCD | DCBA |
|---|---|---:|---:|
| NN | None | A (+0.2500) | D (−0.9375) |
| YN | First | A (+0.5000) | D (−0.8750) |
| NY | Second | A (+0.1250) | D (−1.0625) |
| YY | Both | A (+0.5000) | D (−0.9375) |

## What the counts mean

Each task and order gets five separate editor calls. `unchanged` repeats the original handoff. The four grid calls deliver YY, YN, NY and NN. We map them relative to the observed pair, which was NY for `NOTE-4` and NN elsewhere. `grid-same` delivers the observed pair again. The other three calls flip reader 1, reader 2 or both. Each call selects the first maximum in ABCD label order, even when option lines are reversed.

| Order | Flip | Tests | Logits changed | Answer changed | Fixed | Regressed | Changed, same verdict |
|---|---|---:|---:|---:|---:|---:|---:|
| ABCD | flip-1 | 12 | 12 | 0 | 0 | 0 | 0 |
| ABCD | flip-2 | 12 | 12 | 0 | 0 | 0 | 0 |
| ABCD | flip-both | 12 | 12 | 0 | 0 | 0 | 0 |
| ABCD | one flip, pooled | 24 | 24 | 0 | 0 | 0 | 0 |
| DCBA | flip-1 | 12 | 12 | 0 | 0 | 0 | 0 |
| DCBA | flip-2 | 12 | 12 | 0 | 0 | 0 | 0 |
| DCBA | flip-both | 12 | 12 | 0 | 0 | 0 | 0 |
| DCBA | one flip, pooled | 24 | 24 | 0 | 0 | 0 | 0 |

| Order | Control passed | Fixed after correction | Any answer change | Joint only, answer | Joint only, verdict | Calls | Input | Output |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ABCD | 2/12 | 0/9 | 0/12 | 0/12 | 0/12 | 60 | 8095 | 60 |
| DCBA | 3/12 | 0/9 | 0/12 | 0/12 | 0/12 | 60 | 8095 | 60 |

**Fixed after correction** includes a question only if the unchanged editor failed and at least one reader was wrong. Count each question once per order. For the numerator, count passes in the one grid cell that supplies two correct suggestions. The same nine questions yielded **0/9** in each order. The tenth ABCD failure, `NOTE-1`, already had two correct suggestions. With no eligible failures the result is N/A.

The pooled row sums both single flips. The score comparison is an additional diagnostic. Compare each edited answer with `unchanged`. A changed letter can fix the pair, break it or leave it wrong. “Joint only” counts tasks where changing both suggestions changes the letter or verdict and neither single change does so for that same measure. Input and output count tokens for all five calls per task. The readers were replayed from [the original archive](../../agent_eval/team.json) and incur no new calls.

**What if the editor saw no suggestions?** The five calls above all retain the suggestion block. In the separate [team archive](../team_model/README.md), switching from `parallel` to `single` in ABCD fixed `NOTE-1` (A to D) and broke `CODE-2` (D to B). The single prompt also omits the final instruction to check the suggestions. Prompt length and compute change too, so this comparison cannot isolate the effect of the Y/N values.

Reversing the option lines changed the answer only for `NOTE-1` in each of the five conditions. This follow-up was chosen after seeing the original failure. Repeated runs and alternative prompts do not add independent questions. We did not test free responses or measure a deployment benefit.

## Repeat inference

Use the [team environment and weights](../team_model/README.md#repeat-local-inference). The [Qwen3-0.6B-4bit card](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) lists Apache-2.0. The [collector](collect.py) verifies the nine local files before loading them offline. No weights or model code are distributed here.

```sh
.venv/team/bin/python -B -m benchmarks.handoff_effect.collect --weights weights --output runs/first.json
.venv/team/bin/python -B -m benchmarks.handoff_effect.collect --weights weights --output runs/repeat.json
python3 -B -m benchmarks.handoff_effect.run --runs runs/first.json runs/repeat.json
```

The two captures matched byte for byte, so we keep one copy. Both had SHA-256 `9cb78b5bdeeb42583a6142603c3288da64a9698a972b7f5c1835644f9ffb49ec`. Each cell stores input length, one output token and four logits in ABCD order. [Replay](run.py) checks the prompt and call fingerprint, choices, lengths and original evidence. A repeat mismatch or drift in either unchanged call, even in one raw score, blocks the comparison. Hardware and library changes may affect close scores.

[Who&When](https://arxiv.org/abs/2505.00212) distinguishes locating an agent from locating a failure step. We borrow the fixed-evidence message change from [Gong et al.](https://arxiv.org/abs/2609.36855) and the idea of rerunning downstream decisions from [Causal Agent Replay](https://arxiv.org/abs/2606.08275). Our two-bit test and counts are local. We estimate neither stochastic effects nor credit for individual agents.

## 中文复核指南

**这 12 题中，改动读者建议的 72 次对照都改变了候选分数，选中的字母一次也没变。** 每题固定证据、模型和选项顺序，单独复跑原建议，再分别送入 YY、YN、NY、NN。每种顺序下有 24 次单人翻转、12 次双人翻转。原建议复测和四格中重复原建议的一格都只做校验。原始并行轨迹、两个校验结果或两轮采集不一致时，脚本停止比较。

按上面的回放命令生成两个文件，将工作台参数改为 `--lang zh`。在“双轨对照”里把“对照组”设为 `unchanged`，“当前组”设为 `flip-both`。打开 `NOTE-1`，展开 #2、#3 对照原建议与实际送达值，#4 查看归并者收到的提示词和分数。原文是 120 人受邀、80 人回复、60 人全部填完，读者的 NN 是对的。正序下四种建议都选错了 A。导入 `runs/dcba.json` 后，倒序下四种建议都答对了 D。排查这题时，优先复核选项顺序。

**纠正建议后修复了多少题？** 分母只计原本答错且至少一条建议有误的题。每题只看两条建议都正确的那一格，答对才计入分子。正序和倒序都是同一批题，均为 **0/9**。正序另有一道错题 `NOTE-1`，两条建议原本就对，排除在外。没有符合条件的题时显示 N/A。

五次调用都保留了建议段落。另看[团队实验](../team_model/README.md#中文复核指南)正序记录，从 `parallel` 换成 `single`，修复了 `NOTE-1`，却把 `CODE-2` 改错。单体还省去了末尾核对建议的指令，提示词长度、计算量也变了，无法把差异单独归因于建议内容。

上表分开统计修复、退化和换了字母仍答错。“联合变化”按字母和通过与否分别判断，指只在同时改动两条建议时才发生的变化。每轮仅计归并者的 120 次调用，共 16,190 个输入、120 个输出 token。两轮逐字节一致。实验无法据此断定模型完全忽略了建议，也无法推断其他任务上协作是否有收益。
