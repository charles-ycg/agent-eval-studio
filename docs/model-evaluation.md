# Model evaluation · 基模评测

[Public benchmarks · 公开题集](model-benchmarks.md) · [Model APIs · 模型接口](providers.md) · [SDK and HTTP](reference.md) · [Agent metrics · 智能体指标](metrics.md)

**Start with the model alone.** Use the same inputs and answer key across versions. Add a tool or a second agent in a separate experiment to measure what the workflow changes.

**先测模型本身。** 固定输入和参考答案，比较不同版本。再单独接入工具或多个智能体，查看工作流对结果的影响。

| Question · 要回答的问题 | Protocol · 评测方法 | Evidence · 证据 |
| --- | --- | --- |
| Did the model answer correctly? 模型按要求答对了吗？ | [Generated answers · 实际回答](#generated-answers) | Compare the reply with the answer key and required format. 对照参考答案检查内容和格式。 |
| Which option does the model prefer? 模型更倾向选哪个答案？ | [Option scores · 选项得分](#choice-likelihood) | Compare scores for A, B, etc. A tie for first leaves the question unscored. 看 A、B 等选项谁得分最高，最高分并列时记为未判定。 |
| How predictable is the text? 模型有多擅长预测下文？ | [Next token · 预测下文](#perplexity) | Check how likely the model thinks the next part of the original text is. 只给模型看前文，检查它给原文中下一个字词的概率有多高。 |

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

## One request

**用一题测试 API。** 在源码根目录打开交互式终端，先核对[服务商、完整接口地址和模型 ID](providers.md#choose-an-endpoint--选择完整接口)。以下示例把内置题 `m01` 发给 OpenAI，最多一次请求，可能计费。看到 `API key (hidden)` 后再粘贴该服务的密钥，按回车。无需加 `Bearer`，请勿将密钥写进命令或 URL。

**Test your API with one question.** From the source root in an interactive terminal, check the [provider, complete URL and model ID](providers.md#choose-an-endpoint--选择完整接口). This example sends the bundled `m01` prompt to OpenAI at most once. Charges may apply. At `API key (hidden)`, paste the provider's raw key without `Bearer` and press Enter. Keep keys out of commands and URLs.

```sh
mkdir -p runs
EVAL_MODEL_URL=https://api.openai.com/v1/chat/completions \
EVAL_MODEL_NAME=gpt-5.4-mini EVAL_MODEL_PROTOCOL=openai \
python3 -m agent_eval model run studio-mini --ask-key --limit 1 --max-requests 1 --output runs/first.json &&
python3 -m agent_eval model score runs/first.json --summary
```

`model score` 只在本地重评。收到完整回复且答案为 `29` 时，结果是 **1/1**。答错或格式不符也说明已经收到回复。若采集返回 1，单独运行最后一条命令并去掉 `--summary` 查看错误码。重试前先核对用量，另选新文件名。

`model score` replays the file offline. A complete answer of `29` scores **1/1**. A wrong or misformatted answer still confirms a reply. If capture exits 1, run the last command alone without `--summary` to inspect the error code. Check usage and choose a fresh filename before retrying.

- `--ask-key` 只询问一次，忽略已有的 `EVAL_MODEL_KEY`。密钥不回显、不写入运行文件。无法隐藏输入时直接退出。自动化时去掉此选项，通过密钥管理工具注入 `EVAL_MODEL_KEY`。Studio 不自动读取 `.env`。
  The prompt overrides `EVAL_MODEL_KEY` for this run only. It never echoes or saves the key and stops if hidden input is unavailable. For automation, omit `--ask-key` and inject `EVAL_MODEL_KEY` through a secret manager. Studio does not load `.env`.
- `--limit 1` 取第一题，按所选题目计算 `dataset_sha256`。只加 `--max-requests 1` 会拦截整套 12 题，无法自动抽样。
  `--limit 1` selects the first question and fingerprints that subset. On its own, `--max-requests 1` rejects the 12-question plan. It never samples questions.

## Generated answers

### Start with your data · 自定义题集

Open **More tools → Models → Datasets & scoring**. Under **Score local files**, choose **Generated answers**, a dataset and one or more answer files. Click **Score files**. File names without extensions become run names in the export. To replay a previous export, use **Import JSON** with the raw runs.

打开「更多工具 → 基模评测 → 数据集与接入」。在「离线评分」下选择「实际回答」，选一份题集和一份或多份回答文件，点击「开始评分」。导出时，每组结果用回答文件的名字命名，去掉扩展名。如果已有完整的原始记录，直接点「导入 JSON」重评。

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

<a name="choice-likelihood"></a>

## Which option does the model prefer? · 模型更倾向选哪个答案？

Open **Models → Import JSON** and select [two recorded questions](../examples/smollm2-options.json). On `m02`, SmolLM2-135M gives C and D the same top score, so the result is **Unscored**. It gets the other question right. Accuracy and coverage are both 50%.

在「基模评测」点「导入 JSON」，选[这两道题的实测记录](../examples/smollm2-options.json)。打开 `m02`，你会看到 SmolLM2-135M 给 C 和 D 的分数并列第一，这题记为「未判定」。另一题答对了。这组的正确率和覆盖率都是 50%。

```sh
python3 -m agent_eval model score examples/smollm2-options.json --summary
```

For separate question and score files, use **Datasets & scoring → Option scores**. This method, called **choice likelihood**, only works with multiple-choice questions. Send the question, options and a final `Answer:` line without examples, system instructions or a chat template. Record the log probability of each space-prefixed letter (` A`, ` B`, …) over the full vocabulary. If a label spans several tokens, add their conditional log probabilities. The highest sum wins. Keep these results separate from [few-shot MMLU](https://github.com/hendrycks/test/blob/master/evaluate.py) and generated answers.

如果题集和得分放在不同文件里，在「数据集与接入」里把评分方式选为「选项得分」。这种方法叫**选项似然**，只适用于选择题。把题干、选项和最后一行 `Answer:` 给模型，不加示例、系统指令或对话模板。分别记录模型接下来写出 ` A`、` B` 等字母的对数概率，保留字母前的空格。若一个选项字母连同空格被拆成多个片段（token），就把各片段的条件对数概率相加。分数越高，模型越倾向选它。提示词和选项顺序会影响得分，请与「实际回答」分开比较。

```sh
python3 -m agent_eval model prepare custom --source runs/items.jsonl --category logic --output runs/logic.json
printf '%s\n' '{"id":"q2","option_logprobs":[-2.4,-0.6]}' > runs/labels.jsonl
python3 -m agent_eval model attach runs/logic.json runs/labels.jsonl --name example \
  --protocol choice-likelihood --output runs/labels.json
python3 -m agent_eval model score runs/labels.json --summary
```

In this example, B wins because `-0.6` is higher than `-2.4`. For actual inference on Apple Silicon, use [MLX LM](models.md) and a trusted local model directory. [This adapter](../examples/mlx_options.py) checks the tokenization boundary and refuses to truncate. Other runtimes can produce the same `option_logprobs` array in A–Z order.

示例里 A 得 `-2.4` 分，B 得 `-0.6` 分，B 分数更高，所以选 B。这两个数只用来演示怎么算。以下命令需要本机模型和 MLX LM。采集时会检查分词边界，输入过长会报错。使用其他推理框架时，也可按字母顺序填写自然对数概率。

```sh
python3 -m agent_eval model prepare studio-mini --category logic --output runs/mini-logic.json
python3 -m examples.mlx_options --model "$MODEL_DIR" --dataset runs/mini-logic.json > runs/options.json
python3 -m agent_eval model score runs/options.json --summary
```

<a name="perplexity"></a>

## Predicting the next token · 模型有多擅长预测下文？

Open **Models → Next token** to replay [four short passages](../examples/language_sample.json). After “The bicycle bell was hard to”, how likely did the model think “hear” was? The scorer checks the probability of each piece of the original text (a token), given everything before it. A word can span several tokens. Higher probabilities mean lower average loss and lower perplexity (PPL). Compare only runs with the same text, tokenizer and context rules.

打开「基模评测 → 预测下文」，可以重放[四段短文](../examples/language_sample.json)的评分。比如读到「门口有两把」时，模型觉得下一个字是「伞」的可能性有多大？实际计算时，模型把原文切成一小段一小段（token），一个字也可能被拆成几段。每次只给模型看前文，检查它给下一个真实片段多大概率。整体上，概率越高，平均损失和困惑度（PPL）就越低。只比较原文、分词方式和上下文规则都相同的结果。

Use the [local collector](../examples/mlx_likelihood.py) or import a [recording](../agent_eval/language_demo.json) with **Import JSON** inside the dialog. Scores for the model’s own replies cannot replace scores for the original text. The four passages demonstrate the calculation only.

可以用[本机采集脚本](../examples/mlx_likelihood.py)生成数据，也可以在「预测下文」窗口点「导入 JSON」载入[已有记录](../agent_eval/language_demo.json)。这里需要模型给原文的分数，只保存聊天回答或模型给自己回答的分数都不够。四段短文只用来演示算法，不能代表模型整体水平。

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
