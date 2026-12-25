# Do extra readers improve the answer?

**No configuration beat the constant answer D on these 12 tasks.** With the original answer order, the single agent and the parallel team each solved 2 tasks. The team fixed one error and introduced another. It used 1,938 additional input tokens and 24 additional model requests. The serial team solved 3 tasks by choosing D every time.

Every role ran [Qwen3-0.6B-4bit](https://modelscope.cn/models/mlx-community/Qwen3-0.6B-4bit) locally. The [12 synthetic tasks](tasks.py) cover data analysis, Python reading and evidence from short research notes. Each presents two statements. A means both are true, B means only the first, C means only the second and D means neither. Each of the three topics has one correct answer of each kind.

## Replay and inspect

Use Python 3.10+ from the source root. The [recorded input](../../agent_eval/team.json) works offline with the standard library. Use the built-in example name `team` with `compare` or `analyze`.

```sh
python3 -B -m benchmarks.team_model.run
python3 -B -m agent_eval compare --example team --lang en --summary
python3 -B -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
python3 -B -m agent_eval serve agent_eval/team.json --lang en
```

Open the printed link. Set **Reference** to `single` and **Current** to `parallel`. Choose `NOTE-1` and **Compare traces**. The note says 120 people were invited, 80 replied and 60 completed every item.

| Event in parallel | Observed decision | Input tokens |
|---|---|---:|
| #2 · Reader 1 | N to “120 people replied” | 63 |
| #3 · Reader 2 | N to “80 people completed every item” | 64 |
| #4 · Editor | Received both N suggestions, chose A | 135 |

The top-level `parents` links show where each prompt got its inputs. Both readers depend on #1 only. The editor depends on #1, #2 and #3. The two readers have no edge between them. These links record dependencies and do not establish a cause of failure.

Both readers were correct. The editor turned both statements into errors. Its four scores in A to D order were 14.75, 13.4375, 10.1875 and 14.5. The row consumed 262 input tokens and 3 output tokens in 2 forward passes. In the opposite direction, `CODE-2` was fixed by both teams. The single agent had tied scores of 17.125 for B and D. The decoder takes the first maximum in ABCD order, so it chose B. A Python dictionary containing a zero value still has a key, and looking up that key returns zero. Both statements were false.

## Measured results

| Mode | Pairs | Statements | Reader accuracy | Right to wrong | Wrong to right | Requests | Batches | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| single | 2/12 | 11/24 | – | – | – | 12 | 12 | 1199 | 12 |
| serial | 3/12 | 12/24 | 6/12 | 0 | 0 | 24 | 24 | 2302 | 24 |
| parallel | 2/12 | 10/24 | 13/24 | 3 | 0 | 36 | 24 | 3137 | 36 |
| single-reversed | 2/12 | 12/24 | – | – | – | 12 | 12 | 1199 | 12 |
| serial-reversed | 3/12 | 12/24 | 6/12 | 0 | 0 | 24 | 24 | 2302 | 24 |
| parallel-reversed | 3/12 | 12/24 | 13/24 | 1 | 0 | 36 | 24 | 3137 | 36 |

- **Single** sends the complete question to the editor.
- **Serial** asks one reader about statement 1, then sends its Y/N suggestion and the full question to the editor.
- **Parallel** evaluates the two independent reader prompts as two rows of one MLX batch. Both rows complete before the editor receives the full question and both suggestions. Each reader sees the source and its own statement. The editor can override either suggestion.

**One tie accounts for the readers' edge over always saying N.** The parallel readers chose N 23 times out of 24. On `NOTE-4`, reader 2 scored Y and N at 20.25 each. The fixed Y-first rule gave the correct Y. Preferring N on ties would reduce reader accuracy from 13/24 to 12/24. In the [handoff experiment](../handoff_effect/README.md), both NY and NN led the editor to D in both option orders.

The last three rows are an **exploratory order check** added after observing the frequent D answers. We reversed the four option lines in the editor prompt, preserving the letter meanings, tie rule, user input and grading key. With identical reader outputs the parallel editor now answered D for `NOTE-1`, the only changed pass verdict in that comparison. The single agent changed `CODE-3` from D to B, both incorrect. There are 12 distinct questions across the 72 traces. Treating the rows as independent replications would overstate the evidence.

Studio requires exactly one final answer and the correct pair. Its `compare` summary uses `single` as the reference for all five other rows. All gates block. Use `--baseline parallel --candidate parallel-reversed` with `analyze` to isolate the order change. [The replay script](run.py) also validates the event links with `lineage` and reconstructs prompts, roles, batch positions, chosen tokens and usage from recorded lengths and logits. It rejects missing or inconsistent handoffs before publishing the table. [Tests](../../tests/test_team_model.py) include a missing reader and a join missing its suggestions.

Statements count correct individual decisions in the final pair. Reader accuracy counts correct suggestions among those supplied. Right to wrong and wrong to right compare each suggested statement with that same statement in the final answer. A dash means no reader was assigned. Requests count separately prompted decisions (`usage.model_calls`). Batches count model forward passes. Input tokens include the chat template and exclude right padding. Each parallel row in the table incurred 16 padding positions across 12 tasks. Each request selects one output token.

This small comparison changes delegation, context and compute together. It gives no speed, money or general model ranking. It tests constrained decisions on supplied evidence. Code snippets stay inert. The accuracy and resource comparison follows the motivation in [AI Agents That Matter](https://arxiv.org/abs/2407.01502). Inspecting inter-agent disagreement is informed by [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657). The workload, transition counts and measurements here are local.

## Repeat local inference

The capture used Apple M3 Pro, macOS 26.1 arm64, Python 3.13.1 and the versions below. The optional [collector](collect.py) expects a local `weights/Qwen3-0.6B-4bit/` directory. Prepare only the nine Qwen3 files listed in [the shared manifest](../../integrations/swarm/models.sha256). The weight revision is `5f700db26b727cc2d7dd357d624e7b44392a5d37`. Review the model terms before use. No weights are bundled.

```sh
python3.13 -m venv .venv/team
.venv/team/bin/python -m pip install mlx==0.33.0 mlx-lm==0.32.2 transformers==5.27.1 tokenizers==0.23.3
.venv/team/bin/python -B -m benchmarks.team_model.collect --weights weights --output runs/team.json
python3 -B -m benchmarks.team_model.run runs/team.json
cmp agent_eval/team.json runs/team.json
```

Use a new output path each time. The archive’s `sha256` entries are checksum lines in `sha256sum -c` format, relative to the model directory. The collector verifies SHA-256 before loading only the pinned files, with offline mode enabled and custom model code disabled. It applies the chat template with thinking disabled, reads the final non-padding position and takes the highest raw score among Y/N or A/B/C/D. The model receives neither the key nor the grader. No free-form reasoning is recorded. Two separate full captures on this machine matched byte for byte. Scores and even close decisions can differ with hardware or package versions. The archived JSON has SHA-256 `46611223129c491ad17773922920e50f5ba8504dbb8c2c9187a3ec569360be55`.

## 中文复核指南

**这批题没有显示增加读者能提高准确率。** 三种编排都由同一个本地 Qwen3 模型推理。单体直接作答，串行由一名读者核对第一条陈述再交给归并者，并行将两条独立请求放入同一个 MLX 批次，再把两份建议交给归并者。任务包含数据分析、Python 阅读和研究记录核验各 4 题。每题两条陈述，A 表示都对，B 仅第一条对，C 仅第二条对，D 都错。每类四种答案各出现一次，恒选 D 也能通过 3 题。

在源码根目录运行上面的回放命令。内置示例名是 `team`，原始输入是 `agent_eval/team.json`。工作台改用 `--lang zh`，把“对照组”设为 `single`，“当前组”设为 `parallel`，打开 `NOTE-1` 的“双轨对照”。受邀、回复、全部填完的人数依次为 120、80 和 60。事件 #2 和 #3 均正确给出 N，#4 收到两份建议却选 A，两条都改错。顶层 `parents` 记录直接输入来源，#2 和 #3 各自只依赖 #1，#4 依赖 #1、#2、#3。依赖关系本身不能证明失败原因。该题输入 63 + 64 + 135 = 262 个 token，共 3 次逻辑请求、2 次模型前向。另一题 `CODE-2` 单体在 B、D 同分时按固定顺序选 B，两个团队都答对了 D。

主实验整题通过数依次为 2、3、2，单条陈述答对数为 11、12、10，分母分别为 12 和 24。串行 12 题全选 D。并行相对单体修复 1 题、退化 1 题，多用 1,938 个输入 token 和 24 次请求。两名读者给出的 24 条建议中有 13 条正确，归并后 3 条由对变错，0 条由错变对。首次结果出现明显选项集中后，补做了倒序展示选项的探索性对照。并行组只恢复了 `NOTE-1`，通过数增至 3。要单看这项差异，将 `analyze` 参数改为 `--baseline parallel --candidate parallel-reversed`。

并行读者的 24 条建议中有 23 条是 N。唯一的 Y 出自 `NOTE-4` 的第二名读者，Y 和 N 都是 20.25 分，按同分优先 Y 的规则答对。若同分优先 N，读者正确率会从 13/24 降至 12/24。[交接实验](../handoff_effect/README.md#中文复核指南)中，这题无论送入 NY 还是 NN，归并者在两种选项顺序下都选 D。

离线复评只需 Python 标准库。重新推理使用上面的可选环境和本地权重，采集前校验九个文件。两次完整矩阵的结果逐字节相同。72 条轨迹仍只覆盖 12 道自建题。输入 token 不含右侧填充，模型每次只选择一个公开标签。实验没有测量时延或费用，不能据此推断并行加速或通用架构优劣。
