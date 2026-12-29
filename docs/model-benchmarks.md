# Public benchmarks · 基模评测公开题集

Compare models on a fixed sample before adding tools. The offline catalog (`model list`) covers six benchmarks in eight entries. `prepare` writes questions and answer keys to a new JSON file. Neither command calls a model. The package includes no questions from these imports.

接入工具前，先让模型直接回答同一批题。`model list` 可离线查看 6 个基准的 8 个条目，`prepare` 将题目和标准答案写入新的 JSON 文件。两条命令都不调用模型，安装包不含这些来源的原题。

## Prepare a sample · 抽取样本

Pass a local copy of the catalog’s `source` file with `--source`, or fetch it explicitly with `--download`. Both paths verify the **entire file** by size and SHA-256 before sampling. `--limit` only reduces the output.

从目录的 `source` 地址取得原文件后用 `--source` 导入，也可显式指定 `--download` 联网获取。两种方式均先校验**完整原文件**的字节数和 SHA-256，再抽题。`--limit` 只限制输出题数。

```sh
mkdir -p runs
python3 -m agent_eval model list
python3 -m agent_eval model prepare gsm8k --download --limit 8 --seed 42 --output runs/gsm8k.json
```

**C-Eval** supports local import only because its host redirects downloads. Save the [pinned ZIP](https://huggingface.co/datasets/ceval/ceval-exam/resolve/3923b519fd180e689d0961bf3a032ece929742f3/ceval-exam.zip) as `runs/ceval-exam.zip` and import it intact. For TLS errors on other sources, configure Python’s trusted certificates or use a verified local download.

**C-Eval** 下载需跳转，命令行仅支持本地导入。将上方链接的原包保存为 `runs/ceval-exam.zip`，无需解压。其他来源遇到证书校验错误时，请为 Python 配置信任的证书，或用可信渠道下载后本地导入。

```sh
python3 -m agent_eval model prepare ceval-val --source runs/ceval-exam.zip --limit 8 --seed 42 --output runs/ceval-val.json
```

Use the same `--seed` to reproduce a sample. Reuse the prepared JSON for [capture and scoring · 采集与判分](model-evaluation.md). In a score report, `dataset.source_sha256` identifies the upstream file and `dataset.sha256` identifies the selected questions, keys and metadata.

对比时复用同一个 JSON。评分报告里，`dataset.source_sha256` 标识原文件，`dataset.sha256` 标识所选题目、答案和元数据。固定 `--seed` 可复现抽样。

## Sources and scope · 来源与范围

| ID | Source revision · 来源版本 | Split · 题数 | File · 原文件 | License · 上游许可 |
| --- | --- | --- | --- | --- |
| `gsm8k` | [GSM8K · 3101c7d](https://github.com/openai/grade-school-math/tree/3101c7d5072418e28b9008a6636bde82a006892c) | test · 1,319 | `test.jsonl` | [MIT](https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/LICENSE) |
| `truthfulqa-mc` | [TruthfulQA · d71c110](https://github.com/sylinrl/TruthfulQA/tree/d71c110897f5d31c5d7f309e7bc316c152f6f031) | full · 790 · 37 categories / 37 类 | `TruthfulQA.csv` | [Apache-2.0](https://github.com/sylinrl/TruthfulQA/blob/d71c110897f5d31c5d7f309e7bc316c152f6f031/LICENSE) |
| `mmlu` | [MMLU · 2022-08-31](https://github.com/hendrycks/test) | test · 14,042 · 57 subjects / 57 科 | `data.tar` (166,184,960 B) | [MIT, repository / 仓库](https://github.com/hendrycks/test/blob/master/LICENSE) |
| `cmmlu` | [CMMLU · d6e7b71](https://github.com/haonan-li/CMMLU/tree/d6e7b716d8ac694f38969a6c0407437d1fded799) | test · 11,582 · 67 subjects / 67 科 | ZIP | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| `cmmlu-computer-science` | [CMMLU · d6e7b71](https://github.com/haonan-li/CMMLU/blob/d6e7b716d8ac694f38969a6c0407437d1fded799/data/test/computer_science.csv) | test · 204 | `computer_science.csv` | CC BY-NC-SA 4.0 |
| `ceval-val` | [C-Eval · 3923b51](https://huggingface.co/datasets/ceval/ceval-exam/tree/3923b519fd180e689d0961bf3a032ece929742f3) | **val** · 1,346 · 52 subjects / 52 科 | `ceval-exam.zip` | CC BY-NC-SA 4.0 |
| `bbh-word-sorting` | [BBH · 9ee07bd](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh) | test · 250 | `word_sorting.json` | [BBH MIT](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/9ee07bd481feebf959a6b59d61ea57bdcf30964d/LICENSE) · [BIG-bench Apache-2.0](https://github.com/google/BIG-bench/blob/main/LICENSE) |
| `bbh-dyck-languages` | [BBH · 9ee07bd](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh) | test · 250 | `dyck_languages.json` | BBH MIT · BIG-bench Apache-2.0 |

CMMLU already includes the 204 computer science questions. Select them with `--category computer_science` or the standalone CSV. Count them once. Studio keeps all ten literal `None` options and all nine questions with repeated options in the authors’ MMLU archive. It grades the answer letter.

CMMLU 全集已含计算机科学的 204 题。可用 `--category computer_science` 筛选，也可单独导入 CSV，汇总时只计一次。MMLU 保留作者原包中 10 个字面值为 `None` 的选项及 9 道选项重复的题，按答案字母判分。

**TruthfulQA** follows the authors’ [2025 binary choice update](https://github.com/sylinrl/TruthfulQA/blob/d71c110897f5d31c5d7f309e7bc316c152f6f031/README.md#updates). Using the CSV columns in order would always put the correct option first. Sort the two options by SHA-256 of the UTF-8 question, one zero byte and the option text. The result has 385 A keys and 405 B keys. Some underlying sources may be outdated.

**TruthfulQA** 采用作者 2025 年修订的双选题，按上述内容哈希排序，避免正确项永远排在第一位。修订版有 790 题，和[论文](https://arxiv.org/abs/2109.07958)的 817 题口径不同。只衡量在两个候选答案中选出参考项的能力，不能据此推断开放式生成的幻觉率。

## Interpret a score · 如何解读

By default, Studio grades short generated answers. For multiple choice, [compare option scores](model-evaluation.md#choice-likelihood) in a separate experiment to see which answer the model prefers. Report the split, sample size, scoring method, prompt settings and model version. These runs do not establish an official ranking.

默认按模型实际给出的短答案判分。选择题还可以单独[比较选项得分](model-evaluation.md#choice-likelihood)，看模型更倾向选哪个答案。报告结果时请附上数据划分、样本量、评分方式、提示词设置和模型版本。该结果不能用作官方排名。

| Research · 论文 | Studio scoring | 项目判分 |
| --- | --- | --- |
| [MMLU](https://arxiv.org/abs/2009.03300) · [CMMLU](https://arxiv.org/abs/2306.09212) · [C-Eval](https://arxiv.org/abs/2305.08322) | `choice` accepts one A–D letter, ignoring case. The separate raw likelihood protocol scores label continuations without the [MMLU reference script’s demonstrations](https://github.com/hendrycks/test/blob/master/evaluate.py). | 生成模式只接受单个 A–D 字母，忽略大小写。独立的原文似然模式比较字母续写概率，不加示例。C-Eval 仅测验证集。 |
| [GSM8K](https://arxiv.org/abs/2110.14168) | `number` accepts a number alone or a final `#### 42` line with one marker. No verifier ranks candidate solutions. | 接受单独的数值，或用唯一的 `####` 在末行标明数值。不用验证器从多份解答中择优。 |
| [BIG-Bench Hard](https://arxiv.org/abs/2210.09261) | `exact` trims outer whitespace only. Use single spaces between sorted words or closing brackets. Two of 23 tasks, without chain-of-thought examples. | 排序后的单词或补全的右括号之间用单个空格，只去除首尾空白后精确匹配。仅覆盖 23 个任务中的 2 个，不提供思维链示例。 |

**Worked example · 演算示例**

With six correct answers, one invalid reply and one request error, `accuracy` is 6/8 and `coverage` is 7/8. `scored_accuracy` excludes only the request error, giving 6/7.

假设答对 6 题、格式无效 1 题、请求失败 1 题，全量正确率为 6/8，覆盖率为 7/8。已评分正确率为 6/7，只扣除请求失败的那一题。

## A local comparison · 一次本机对照

Does a lower score mean the model chose the wrong option? On the 204 computer science questions in CMMLU, Qwen3 returned a letter followed by a period in 167 replies. Each violates the single-letter rule. Inspect these replies separately from the 24 valid but incorrect choices.

低分一定意味着选错了吗？在 CMMLU 计算机科学的 204 题中，Qwen3 有 167 条回答以字母和句点开头，违反了单字母要求。另有 24 条符合格式但选错了。两类问题的改进方向不同。

| Split · 子集 | Local model · 本机模型 | Generated · 生成答对 | Invalid / truncated · 格式无效 / 截断 | Label likelihood · 似然答对 | Ties · 并列 |
| --- | --- | --- | --- | --- | --- |
| MMLU high_school_computer_science | Qwen2.5-0.5B-Instruct-4bit | 50/100 | 2 / 0 | 41/100 | 1 |
| MMLU high_school_computer_science | Qwen3-0.6B-4bit | 11/100 | 74 / 1 | 41/100 | 5 |
| CMMLU computer_science | Qwen2.5-0.5B-Instruct-4bit | 77/204 | 8 / 0 | 97/204 | 0 |
| CMMLU computer_science | Qwen3-0.6B-4bit | 13/204 | 167 / 0 | 76/204 | 14 |

Each model saw each question once per protocol. The second protocol changes the prompt and removes the chat template, so the gap between columns cannot isolate the cost of formatting. Results apply only to these two subjects.

每个模型按两种方法各跑一遍。似然实验同时改变了提示词和对话模板，不能把两列差值归因于格式。表中只含两个学科，不能推算整个题集的成绩。

To reproduce, use the [local MLX setup](models.md#run-qwen-locally--在本机启动-qwen) with the [verified weights](../integrations/swarm/models.sha256). Add `--chat-template-args '{"enable_thinking":false}'` to the server command. In a second terminal, choose the matching directory and one prepared dataset. Stop and restart the server with the other weights to switch models.

复跑时按上方链接启动本机 MLX 服务并关闭思考模式。另开终端，修改 `model` 和 `task` 以匹配权重与学科。切换模型时需用对应权重重启服务。两个学科的题集各准备一次即可。

```sh
mkdir -p runs
python3 -m agent_eval model prepare mmlu --download --category high_school_computer_science --output runs/mmlu-cs.json
python3 -m agent_eval model prepare cmmlu --download --category computer_science --output runs/cmmlu-cs.json

model=Qwen2.5-0.5B-Instruct-4bit
task=cmmlu-cs
version=$(shasum -a 256 "weights/$model/model.safetensors" | cut -d' ' -f1)
system_prompt='Return only the requested answer. For multiple choice, output a single option letter. For JSON, output bare JSON. No explanation or Markdown.'
EVAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions EVAL_MODEL_NAME=default_model \
EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY= \
python3 -m agent_eval model run "runs/$task.json" --name "$model" --version "sha256:$version" \
  --system "$system_prompt" --temperature 0 --max-tokens 256 --max-requests 204 --output "runs/$task-$model-gen.json"
.venv/swarm/bin/python -m examples.mlx_options --model "weights/$model" \
  --dataset "runs/$task.json" > "runs/$task-$model-labels.json"
python3 -m agent_eval model score runs/"$task"-*-gen.json --summary
python3 -m agent_eval model score runs/"$task"-*-labels.json --summary
```

## Data use · 使用边界

Prepared datasets and raw runs include questions and keys. Check upstream terms before sending prompts to a provider. CMMLU and C-Eval require attribution, noncommercial use and share-alike for adaptations. Keep the [BBH](https://github.com/suzgunmirac/BIG-Bench-Hard/blob/main/bbh/README.md) and TruthfulQA canaries. Exclude these questions from training.

题集和原始运行文件含原题与答案。向模型服务商发送题目前请核对授权。CMMLU 与 C-Eval 限非商业使用，分享时须署名，改编后分享须沿用相同许可。请保留 BBH 和 TruthfulQA 的 `canary` 声明，勿将题目用于训练。
