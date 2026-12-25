# Did Qwen3 readers improve verification on public tasks?

**Neither team fixed a single-agent error on these 64 adapted BBH questions.** The single editor answered 17 correctly, the serial team 15 and the parallel team 16. Always choosing D also scores 16. The parallel team used 11,729 more input tokens and 128 more requests than the single editor.

[Per-question scores](study.json) · [Replay](#reproduce-from-source) · [Offline tests](../../tests/test_public_model.py) · [中文复核](#中文复核)

## Where the one-point lead came from

On `dyck_languages-125` only the first claim is true. The single editor gave B and D the same maximum score of 14.375. The fixed ABCD tie rule picked B, the correct answer. Both parallel readers chose N and the editor chose D. In the [record](study.json), the parallel calls used 84 + 84 + 165 = **333 input tokens** and three output tokens. The single editor used 130 and one.

The only other single-editor tie, `dyck_languages-231`, also selected B over D. Both choices were wrong. Thus resolving both ties in favor of D would remove the entire one-point lead. In the preplanned reversed-order runs all three configurations chose D on every question.

| Mode | Words | Brackets | Pairs | Fixed | Regressed | Statements | Direct join |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | 8/32 | 9/32 | 17/64 | – | – | 66/128 | – |
| serial | 8/32 | 7/32 | 15/64 | 0 | 2 | 62/128 | – |
| parallel | 8/32 | 8/32 | 16/64 | 0 | 1 | 64/128 | 16/64 |
| single-reversed | 8/32 | 8/32 | 16/64 | – | – | 64/128 | – |
| serial-reversed | 8/32 | 8/32 | 16/64 | 0 | 0 | 64/128 | – |
| parallel-reversed | 8/32 | 8/32 | 16/64 | 0 | 0 | 64/128 | 16/64 |

| Mode | Readers | Right to wrong | Wrong to right | Requests | Batches | Input | Output |
|---|---:|---:|---:|---:|---:|---:|---:|
| single | – | – | – | 64 | 64 | 7573 | 64 |
| serial | 32/64 | 2 | 0 | 128 | 128 | 14167 | 128 |
| parallel | 64/128 | 0 | 0 | 192 | 128 | 19302 | 192 |
| single-reversed | – | – | – | 64 | 64 | 7573 | 64 |
| serial-reversed | 32/64 | 0 | 0 | 128 | 128 | 14167 | 128 |
| parallel-reversed | 64/128 | 0 | 0 | 192 | 128 | 19302 | 192 |

Every reader suggestion was N. The parallel editor always returned D, exactly matching a direct join of those suggestions. The serial editor twice changed a correct first-claim N to Y. On `dyck_languages-194` that lost a previously correct pair. On `dyck_languages-218` the second claim was already wrong, so the pair remained wrong. Check for constant choices and tied scores before attributing a difference to coordination.

## What the model saw

We adapted [BIG-Bench Hard](https://arxiv.org/abs/2210.09261) (BBH) into two-claim verification. The original tasks ask for a full sorted list or a complete suffix of closing brackets. Here a reader checks one proposed endpoint and an editor decides which statements hold. Use these results for the verification workflow only. They provide no official BBH score.

- Keep outputs with at least two positions. All 250 Word Sorting examples and 169 of 250 Dyck Languages examples qualify. Within each task, order the one-based IDs such as `word_sorting-001` by SHA-256 of the ASCII ID and take the lowest 32. No model output enters selection.
- Compute the sorted list or required suffix from the input. Check it against the published target. Make claims about its first and last positions. For a false claim use the next distinct word inward from that end, or advance one closing bracket cyclically through `)`, `]`, `}`, `>`. Show the unsorted words or the prefix with the assigned claims. No prompt contains the grading key or sample rank.
- Cycle the key A, B, C, D through each set of 32. These mean both claims true, only the first true, only the second true and neither true. Each letter is correct eight times per task. The sensitivity run reverses the four option lines. Letter meanings and tie order stay fixed.
- Every role uses the same [Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) model. The [collector](../team_model/collect.py) disables thinking and selects the first maximum raw next-token score in YN or ABCD order. A single editor sees both claims. In serial it also gets the first reader's suggestion. In parallel two independent prompts share one MLX batch, then the editor gets both suggestions.

**How to read the tables.** Studio requires one final answer matching both truth values. Fixed and regressed count changes of that pass verdict relative to single **within the same option order**. The Statements column counts correct individual decisions. The Readers column counts correct suggestions among those supplied. Right to wrong and wrong to right compare each suggestion with the editor’s verdict on that same claim. Direct join counts cases where both parallel suggestions were correct. It reuses the recorded suggestions and incurs no additional inference. A dash means the metric does not apply.

Requests count separately prompted decisions. Batches count model forward passes. Input counts chat-template tokens excluding right padding. Output counts one selected token per request. Resource reporting follows the motivation of [AI Agents That Matter](https://arxiv.org/abs/2407.01502). Comparing suggestions and decisions draws on [MAST](https://arxiv.org/abs/2503.13657). These counts are local definitions. Delegation, context length and compute change together. The study cannot isolate their effects, exclude training overlap, establish speedups or rank architectures generally.

## Reproduce from source

Use Python 3.10+ and the standard library. Obtain the two pinned inputs with the [BBH download commands](README.md#reproduce-from-source). The following commands work offline. Use a fresh filename for each export.

```sh
python3 -B -m unittest tests.test_public_model
python3 -B -m benchmarks.public_tasks.study runs/bbh --traces runs/bbh/study-traces.json
python3 -B -m agent_eval compare runs/bbh/study-traces.json --lang en --summary
python3 -B -m agent_eval analyze runs/bbh/study-traces.json --baseline single --candidate parallel --lang en
```

The [record](study.json) contains one row per input. Each mode lists its readers in claim order followed by the editor. Each call stores the input length, chosen token and logits in YN or ABCD order. The [runner](study.py) rebuilds prompts, links and decisions from the BBH inputs and recorded scores. It verifies the complete trace SHA-256 before reporting. The replay uses stored token lengths. Repeating inference measures them again. The CLI’s `compare` uses the first configuration for every row. Use `analyze --baseline single-reversed --candidate parallel-reversed` to reproduce the reversed comparison.

For optional fresh inference on Apple silicon, use the [local MLX environment and nine pinned model files](../team_model/README.md#repeat-local-inference). Keep the model offline and supply the parent of `Qwen3-0.6B-4bit`.

```sh
.venv/team/bin/python -B -m benchmarks.public_tasks.study runs/bbh --weights weights --record runs/bbh/new.json
cmp benchmarks/public_tasks/study.json runs/bbh/new.json
```

The model card lists Apache-2.0. The data come from the [BBH release](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/9ee07bd481feebf959a6b59d61ea57bdcf30964d/LICENSE) (MIT, © 2022 suzgunmirac) and [BIG-bench](https://github.com/google/BIG-bench/blob/main/LICENSE) (Apache-2.0). Keep the downloaded inputs and expanded trace files local and [out of training data](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/main/bbh/README.md). No weights or original question text are bundled.

Two independent captures on Apple M3 Pro with macOS 26.1, Python 3.13.1 and the package versions recorded in the JSON matched byte for byte. The compact record SHA-256 is `1b5d93853f71a5c87ff0b615367fbfc0a710b373a4e1bd5a25e22319581439d8`. Hardware and version changes may affect scores. Each capture has 384 traces and 768 model decisions on the **same 64 inputs**.

## 中文复核

**这组题里，增加读者没有修复单体的任何错题。** 我们将 BBH 的 Word Sorting 和 Dyck Languages 改成两条陈述的真假判断，分别核对排序结果或待补括号的首尾位置。每类取答案至少有两个位置的样本，按题号的 SHA-256 从小到大选 32 题。A 表示两条都对，B 仅第一条对，C 仅第二条对，D 都错。每类四种答案各 8 题，恒选 D 可以答对 16/64。这里衡量的是改编题的验证能力，不能换算成官方 BBH 成绩。

正序下单体、串行、并行分别通过 17、15、16 题。串行先请一名读者核对第一条，并行把两名读者的独立请求放进同一个 MLX 批次。归并者看到完整问题和建议后给出最终答案。所有读者都选 N，并行归并者全选 D，直接拼接两条建议也能得到完全相同的判断。并行比单体多用 11,729 个输入 token 和 128 次请求，退化 1 题。表中修复和退化按同一选项顺序下的单体逐题计算。读者的对错变化只统计有建议的陈述，输入 token 含对话模板，不含右侧填充。

在源码根目录运行上面的复算命令。第一条单测无需原题和模型。完整回放需要先按[下载说明](README.md#reproduce-from-source)准备两份固定版本的 JSON。将生成的 `study-traces.json` 导入工作台，选 `single` 和 `parallel`，查看 `dyck_languages-125`。单体给 B、D 同样的最高分 14.375，按固定顺序选中正确的 B。并行读者都给 N，归并者选 D。并行输入为 84 + 84 + 165 = 333 个 token，单体为 130 个。这个同分决策解释了单体领先的唯一一题。

预先设置的选项倒序对照中，三组都恒选 D，全部答对 16 题。两次本机完整推理的记录逐字节一致。六种配置共用同一批 64 题，不能把 384 条轨迹当成 384 道独立题，也不能从这里推导并行加速或通用架构优劣。含原题的下载文件和完整轨迹请仅在本地使用，勿用于训练。
