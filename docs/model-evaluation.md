# Model evaluation · 基模评测

[Public benchmarks · 公开题集](model-benchmarks.md) · [Model APIs · 模型接口](providers.md) · [SDK and HTTP](reference.md) · [Agent metrics · 智能体指标](metrics.md)

**Start with the model alone.** Use the same inputs and answer key across versions. Add a tool or a second agent in a separate experiment to measure what the workflow changes.

**先测模型本身。** 固定输入和参考答案，比较不同版本。再单独接入工具或多个智能体，查看工作流对结果的影响。

| Question · 要回答的问题 | Protocol · 评测方法 | Evidence · 证据 |
| --- | --- | --- |
| Can the model return a usable answer? 能按要求答对吗？ | [Generated text · 生成答题](#generated-answers) | Exact reply, grade, error and usage · 原始答复、判定、错误和用量 |
| Which option does the model prefer? 更倾向哪个选项？ | [Label likelihood · 选项似然](#choice-likelihood) | Log probability of each label given a raw prefix · 每个字母续写的条件对数概率 |
| How well does it predict reference text? 能否预测原文？ | [Token loss · 原文损失](#perplexity) | Teacher-forced log probabilities, grouped loss and perplexity · 逐词元概率、分组损失与困惑度 |

## Replay offline · 离线体验

From this source tree with Python 3.10+. No downloads or model calls. Use fresh output filenames. The commands below require the model evaluation feature in this source tree, which is absent from the v0.5.0 release.

在含本功能的源码根目录用 Python 3.10+ 运行。无需密钥或模型。`--output` 只写新文件，重复运行请换文件名。已发布的 v0.5.0 不含这些命令。

```sh
mkdir -p runs
python3 -m agent_eval model score --summary
python3 -m agent_eval model ppl
python3 -m agent_eval model demo --output runs/demo.json
python3 -m agent_eval serve runs/demo.json --db :memory:
```

Open the printed link or [Models in English](http://127.0.0.1:8765/models?lang=en). Select `m12`. The reference is `B`. One model returned the letter, the other added a sentence. The second reply violates the format even though it starts with the right letter. Inspect the exact text before interpreting a regression. Stop the service with Ctrl+C.

打开终端给出的[本机页面](http://127.0.0.1:8765/models)，查看 `m12`。参考答案是 `B`，一组只答了字母，另一组加了一句解释。后者以正确字母开头，仍违反格式要求。判断知识能力是否退化前，请先查看原文。按 Ctrl+C 关闭服务。

[![Answer comparison for m12 · 两组回答的判定差异](assets/models.jpg)](assets/models-zh.jpg)

[The 12 original questions and both local Qwen runs](../agent_eval/model_demo.json) exercise math, logic, text processing, extraction, evidence and context in English and Chinese. This is a workflow check, too small for a model ranking. Local preview accepts up to 2 MiB in total, 5,000 predictions and 8 MiB of expanded questions. Use the CLI for larger jobs.

[12 道原创中英文题与两组 Qwen 实测回答](../agent_eval/model_demo.json)覆盖数学、逻辑、文本处理、信息抽取、证据判断和上下文理解。示例用来验证流程，样本量不足以排名。页面支持多文件导入，合计最多 2 MiB、5,000 条预测、展开题目最多 8 MiB。更大的文件请用命令行处理。

The [recordings](../agent_eval/model_demo.json) used MLX LM 0.32.2, a local server with `--chat-template-args '{"enable_thinking":false}'`, temperature 0, a 256-token limit, one worker and no retries. For a rerun, reuse `runs[].settings.system` as `--system` and check each [weights digest](../integrations/swarm/models.sha256) against `runs[].version`.

示例使用 MLX LM 0.32.2，服务端关闭思考模式，温度 0，最多生成 256 个词元，单并发、不重试。复跑时沿用记录中的系统提示词和权重摘要。模型名称相同也可能使用不同的量化版本。

## Generated answers

### Start with your data · 自定义题集

In **Models → Datasets & scoring → Score local files**, choose a dataset and one or more prediction files. Select the grading protocol, then **Score files**. File names without extensions become run names in the export. To replay a previous export, use **Import JSON** with the raw runs.

打开**基模评测 → 数据集与接入 → 离线评分**，选择一份题集和一份或多份回答，指定评分方式，点击**开始评分**。回答文件名会作为运行名称写入导出文件。已导出的原始运行文件可直接用**导入 JSON** 重评。

A complete offline example. The dataset may also be a JSON array or a versioned object with `name`, `version`, `split` and `items`. Each ID must be unique. Pass existing answers in any order. An incomplete trial needs an explicit error code.

以下命令可全程离线运行。也可传入 JSON 数组，或含 `name`、`version`、`split`、`items` 的完整 JSON 对象。题号唯一，回复按题号对齐。未完成的题也要留一条错误记录。

```sh
mkdir -p runs
cat > runs/items.jsonl <<'EOF'
{"id":"q1","category":"math","prompt":"7 + 5? Return one integer.","metric":"number","answer":"12"}
{"id":"q2","category":"logic","prompt":"Which is even?","metric":"choice","choices":["3","4"],"answer":"B"}
EOF
cat > runs/replies.jsonl <<'EOF'
{"id":"q2","text":"B"}
{"id":"q1","text":"12.0"}
EOF
python3 -m agent_eval model prepare custom --source runs/items.jsonl --name arithmetic \
  --version 1 --split test --output runs/tasks.json
python3 -m agent_eval model attach runs/tasks.json runs/replies.jsonl --name saved --output runs/saved.json
python3 -m agent_eval model score runs/saved.json --gate --summary
python3 -m agent_eval serve runs/saved.json --db :memory: --port 0
```

Expect **2/2**. Open the full printed URL, including `?input=1`. Keep the raw file from `attach` or `run` for replay. The report from `model score` is for reading. To try [GSM8K](model-benchmarks.md), prepare it once and use that same file for both models.

预期结果为 **2/2**。打开包含 `?input=1` 的完整地址。重评需要 `attach` 或 `run` 生成的原始记录，`model score` 输出的报告仅供查阅。换用 [GSM8K](model-benchmarks.md) 时，两个模型请使用同一份准备好的题集。

| `metric` | Reference · 参考答案 | Rule · 判分规则 |
| --- | --- | --- |
| `choice` | `"B"`, `choices` in label order | One ASCII letter, case-insensitive. 2–26 个选项，答案用大写字母。解释、多个答案或越界字母均为格式无效。 |
| `exact` | `"red\|blue"` | Trim outer whitespace only. 保留内部空白、大小写和标点。 |
| `number` | `"-1200.5"` | Signed decimal string, optional thousands separators. Accept a bare value or a final `#### -1,200.50` line with one marker. 精确比较十进制数值，不猜单位、不做容差匹配。 |
| `json` | `{"count":2}` or `["A","B"]` | Parse one object or array. Reject duplicate keys. 对象键的顺序可变，数组顺序和类型须一致，`true`、`1`、`1.0` 不同。 |

### Capture a run · 采集新的模型回答

`model run --output` reserves a new file before sending requests. If another process replaces or removes it during capture, the CLI exits with code 2 and prints the name of a `model-recovery-*.json` file saved in the same directory. Score that file before retrying any requests.

`model run --output` 在发起请求前独占创建新文件。如果采集期间其他程序替换或删除了该文件，命令会以状态码 2 退出，并提示同目录下的 `model-recovery-*.json` 恢复文件名。先对恢复文件评分，避免重复调用。

With a local OpenAI-compatible service [already running](models.md#run-qwen-locally--在本机启动-qwen), the example below makes **at most two requests** for the two tasks above. Change the model and the run name for a second capture. [Other protocols and provider settings](providers.md) include Responses, Anthropic and Gemini. Hosted endpoints may charge. Only prompts, rendered choices and the optional system instruction are sent as message content. Keep answer keys out of prompts.

以下示例假定本机已启动兼容 Chat Completions 的服务。运行前两道题最多发出两次请求。切换模型后请修改运行名称。托管服务可能产生费用。程序只把题干、渲染后的选项和可选系统指令放入消息，参考答案留在本地。请勿在题干中泄露答案。

```sh
EVAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions \
EVAL_MODEL_NAME=default_model EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY= \
python3 -m agent_eval model run runs/tasks.json --name local --version local-v1 \
  --temperature 0 --max-tokens 256 --max-requests 2 --output runs/local.json
python3 -m agent_eval model score runs/saved.json runs/local.json --summary
```

- `--system`, `--temperature` and `--top-p` are optional. A provider may reject specific combinations. Record the real model revision or weights hash with `--version`. 控制实验要固定提示词、模型模板、量化、思考开关和采样预算。切换参数时把差异写入运行名称。
- `--workers` 1–32, `--repeats` per question, `--retries` 0–3 on transient failures, `--timeout` in seconds. Defaults are 1, 1, 0 and 60. `--max-requests` checks the worst case before any call. 最多请求数为题数 × 重复次数 × (1 + 重试次数)。单组上限 100,000 题次，超时也可能计费。此上限控制请求数，不能保证美元费用。
- For repeated offline trials include `"trial":1`, `"trial":2` and so on for every ID. Use `{"id":"q1","trial":2,"error":"timeout"}` for missing evidence. 调用不完整时 `model run` 写出原始记录并返回 1。评分前检查错误码。
- Set **both** `--input-price` and `--output-price` in USD per million tokens for estimated cost. Token coverage may be partial after retries. Durations measure the whole request including retries and backoff. 接口不返回用量时保留缺失。耗时统计为本机观测的端到端时间，不提供首词元延迟、并发压测或独立计费的推理词元分析。

`model run` extracts final text. It removes a leading `<think>…</think>` block and records an empty or blank final reply as `invalid_response`. For offline imports, provide the final text as delivered to the grader. An empty `text` counts as a format error. Use `error` for missing replies.

`model run` 提取最终回答，去掉开头的思考标签及其内容，空白终答记为采集错误，覆盖率会降低。离线导入的 `text` 视为已提取的最终回答，空白文本计入格式无效，仍计入覆盖率。没有拿到回答时请传 `error`。

## Choice likelihood

Replay [two recorded questions](../examples/smollm2-options.json) from pretrained SmolLM2-135M offline. On `m02`, C and D tie for first. The run scores one correct answer out of two with 50% coverage. Picking C by position would hide the tie.

离线复核两道真实记录。预训练模型 SmolLM2-135M 在 `m02` 上给 C 和 D 相同的最高分，平台记为未判定。另一题答对，因此全量正确率和覆盖率都是 50%。

```sh
python3 -m agent_eval model score examples/smollm2-options.json --summary
```

Use this protocol for **multiple choice only**. Give a causal model the question, options in order and a final `Answer:` line, without demonstrations, system instructions or chat templates. Score each space-prefixed label (` A`, ` B`, …) over the full vocabulary. For a label spanning several tokens, add their conditional log probabilities. The highest sum wins. An exact tie is unscored. The rules differ from [few-shot MMLU](https://github.com/hendrycks/test/blob/master/evaluate.py) and from grading generated text.

只用选择题。给因果语言模型输入题干、选项和末行 `Answer:`，不套对话模板，不加示例。分别计算带前导空格的字母标签的条件对数概率，多词元标签逐项相加。唯一最高分即所选字母，并列记作未判定。选项顺序和提示词都可能影响结果。平台禁止在同一张表混比生成结果与选项似然。

```sh
python3 -m agent_eval model prepare custom --source runs/items.jsonl --category logic --output runs/logic.json
printf '%s\n' '{"id":"q2","option_logprobs":[-2.4,-0.6]}' > runs/labels.jsonl
python3 -m agent_eval model attach runs/logic.json runs/labels.jsonl --name example \
  --protocol choice-likelihood --output runs/labels.json
python3 -m agent_eval model score runs/labels.json --summary
```

The two numbers above are a worked example. For actual inference on Apple Silicon, use [MLX LM](models.md) and a trusted local model directory. [This adapter](../examples/mlx_options.py) checks the tokenization boundary and refuses to truncate. Other runtimes can produce the same `option_logprobs` array in A–Z order.

以上两个数仅用于演算。以下命令需要已有权重和已安装 MLX LM 的环境。采集器检查前缀分词边界，不静默截断。其他推理框架也可按字母顺序导入自然对数概率。

```sh
python3 -m agent_eval model prepare studio-mini --category logic --output runs/mini-logic.json
python3 -m examples.mlx_options --model "$MODEL_DIR" --dataset runs/mini-logic.json > runs/options.json
python3 -m agent_eval model score runs/options.json --summary
```

## Perplexity

For a pretrained causal model, use **reference tokens**. Supply a [corpus](../examples/language_sample.json) and run the [optional local collector](../examples/mlx_likelihood.py), or import a compatible [recording](../agent_eval/language_demo.json). The built-in sample uses four original short passages. It tests the calculation and cannot measure general language ability.

评测预训练模型时，按原文前缀预测下一个真实词元。四段原创短文用于核验计算，不能代表模型整体水平。普通对话输出或模型自己生成的词元分数无法替代原文的概率。

`model ppl` replays [SmolLM2-135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M/tree/93efa2f097d58c2a74874c7e644dbc9b0cee75a2). Across **111 scored tokens** the mean loss is **3.0396 nats** and perplexity is **20.8973**. To collect fresh scores, set `MODEL_DIR` to the local model directory. The [eight file digests](../examples/smollm2.sha256) identify the build used here.

直接运行 `python3 -m agent_eval model ppl` 即可复算内置的预训练模型记录。共计 **111 个有效词元**，平均损失 **3.0396 nats**，困惑度 **20.8973**。重新采集时，将 `MODEL_DIR` 指向本机的模型目录。以下命令先校验示例模型的 8 个文件。

```sh
manifest="$PWD/examples/smollm2.sha256"
(cd "$MODEL_DIR" && shasum -a 256 -c "$manifest")
python3 -m examples.mlx_likelihood --model "$MODEL_DIR" --corpus examples/language_sample.json > runs/loss.json
python3 -m agent_eval model ppl runs/loss.json
```

Each independent segment contains `id`, `group` and either nonpositive `logprobs` or `tokens` plus **total** `nll_nats`. The collector scores tokens 2…N with their full prefix, without extra special tokens. The maximum is 512 tokens per segment or the model context limit if smaller.

每段提供 `id`、`group`，再提供原文的逐词元 `logprobs`，或已计分的 `tokens` 和该段总负对数似然 `nll_nats`。本地示例各段独立，首词元不计分，不添加特殊词元。每段最多 512 词元，且不超过模型上下文长度。

**Loss = Σ NLL / Σ scored tokens** in nats. **PPL = exp(loss)**. Pool token counts before exponentiating. Compare only with the same corpus digest, tokenizer and context protocol. [Perplexity and tokenization](https://huggingface.co/docs/transformers/perplexity).

按有效词元加权后再取指数，不能把各段 PPL 直接平均。比较前核对语料摘要、分词器和上下文规则。

## Interpret results · 看懂结果

| Field | Meaning · 口径 |
| --- | --- |
| `summary.accuracy` | Correct / planned trials. 全量正确率。格式违规、截断和未判定都保留在总分母中。 |
| `coverage`, `scored_accuracy` | Scored / planned and correct / scored. 有效判定包括格式错误。全无判定时，后者为空。 |
| `macro_accuracy` | Mean of the per-category planned accuracies. 每个分类等权，与题目等权的全量正确率分开。 |
| `paired` | Compare each candidate with the first run, matching question ID and trial. `delta_pp = 100 × (fixed − regressed) / comparable`. 任一侧未判定的题次单列。限定独立题目时可加 `--independent` 计算双侧精确 McNemar 检验，重复试验不做该检验。 |
| `reliability` | With repeated trials, count questions ever correct and always correct. 分别统计至少答对一次和每次都对的题数。 |
| `usage` | Recorded counts, latency P50/P95, input/output tokens and estimated USD per success if cost coverage is complete. 仅全量计费且至少答对一次时给出单位成功成本。 |

Use `model score BASE.json NEXT.json --gate --min-accuracy 0.8` to gate candidates on planned accuracy and complete coverage. With a single run the gate applies to that run. Default threshold is 1. Exit 0 means success, 1 indicates an unmet gate or incomplete capture, and 2 indicates an input, configuration or I/O error. Use `--export-traces` to replay these same answer checks with `compare` and `analyze`.

对比会校验题目、选项顺序、参考答案、版本、分片和重复次数。提示与采样参数允许变化，请在“配置与来源”核实。门禁只检查候选组，单组时检查该组。更换模型要重新采集，修改已有记录中的模型名称不会产生新的回答。

Keep the **raw runs** to rescore. A score report is for reading. Both may contain prompts, answer keys and user data. Check rights and remove sensitive material before sharing. For open-ended writing, [evaluate a trace with a separate judge](models.md#optional-remote-judge--可选远程裁判) and [check agreement with human labels](../examples/agreement.md). The CLI `--summary` reduces output size but evaluates all trials in memory.

请保存原始记录以便重评。报告只供查阅。两类文件都可能含题目、答案、提示和业务数据，分享前请核对授权并脱敏。开放式生成、越狱安全、多轮工具调用和真实业务收益需要另设任务与评审方案，不能从上述分数推断。
