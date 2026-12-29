# Developer tasks and creative prompts · 开发题与创意题

| Question · 想比较什么 | Version 1 · 第 1 版 | How to review · 评测方式 |
| --- | --- | --- |
| Did an update break short answers? 升级后哪些题答错了？ | [cli-regression](../../agent_eval/datasets/cli-regression.json) · 12 | Match answers by ID with [model score](../../docs/model-evaluation.md). 按题号比较正确性、格式和请求错误。 |
| Which response works better, and why? 哪份作品更符合要求？ | [creative-prompts](../../agent_eval/datasets/creative-prompts.json) · 6 | Blind human review with three criteria per prompt. 每题按三条标准做人工盲评。 |

Both sets contain original English and Chinese tasks. Use them for small comparisons. For larger samples, see the [public datasets](../../docs/model-benchmarks.md), including GSM8K, MMLU, CMMLU, C-Eval, TruthfulQA and BBH.

两套中英文原创题适合快速复查，样本量不足以给模型排名。想扩大样本可用 [公开题集目录](../../docs/model-benchmarks.md)，按各自许可和固定版本单独导入。

## Check a model update · 检查模型升级

From the source root, preview [two CLI runs](../../docs/cli-compare.md) and run the [offline tests](../../tests/test_curated_datasets.py). The preview plans 12 × 2 turns. Neither command calls a model.

在源码根目录预览两组 CLI 对照，再跑离线自测。计划共 24 题次，两条命令都不会调用模型。

```sh
python3 -m examples.cli_compare --baseline OLD --candidate NEW
python3 -m unittest tests.test_curated_datasets
```

Each group has one number, exact string, JSON and single-choice question. The tasks require only the supplied text. Keep the answer key local. Send just the rendered question and choices.

每组各有数值、精确文本、JSON、单选题一道。仅凭题面作答，无需访问文件或执行代码。参考答案留在本地，发给模型的内容只含题干和渲染后的选项。

| Group · 分类 | IDs · 题号 | Coverage · 考查内容 |
| --- | --- | --- |
| `build` | cli-01 – cli-04 | Parallel builds, paths, late events, versions · 并行构建、路径、乱序事件、版本比较 |
| `data` | cli-05 – cli-08 | Joins, cursors, patches, boundaries · 连接行数、游标、配置更新、区间边界 |
| `runtime` | cli-09 – cli-12 | Backoff, eviction, rate limits, deduplication · 退避、缓存淘汰、限流、去重 |

**Existing replies · 已有回答** — Save one JSONL row per ID in `runs/replies.jsonl`, with `id` and either `text` or `error`. Keep errors such as `{"id":"cli-09","error":"timeout"}` in the file. Use a new output name each time.

在 `runs/replies.jsonl` 中每题写一行，包含 `id` 和回答字符串 `text` 或错误码 `error`。超时也要记录。以下命令离线评分，每次要换新的输出文件名。

```sh
python3 -m agent_eval model attach agent_eval/datasets/cli-regression.json runs/replies.jsonl \
  --name saved --output runs/saved.json
python3 -m agent_eval model score runs/saved.json --summary
```

**New replies · 新采集** — After [configuring a model endpoint](../../docs/providers.md), this sends up to 12 requests and may incur charges. Change the model revision, label and output path together for another run.

配置模型接口后再运行下方命令。最多发出 12 次请求，可能产生费用。换模型时记录实际版本，修改运行名称和输出路径。

```sh
mkdir -p runs
python3 -m agent_eval model run agent_eval/datasets/cli-regression.json \
  --name candidate --max-requests 12 --output runs/candidate.json
python3 -m agent_eval model score runs/candidate.json --summary
```

Compare matching raw files with `python3 -m agent_eval model score runs/saved.json runs/candidate.json --summary`. For example, 10 correct, one invalid and one timeout yield 10/12 accuracy and 11/12 coverage. A timeout leaves that pair unscored.

两份原始记录须使用同一题集和重复次数。举例来说，答对 10 题、格式无效 1 题、超时 1 题，全量正确率为 10/12，覆盖率为 11/12。超时的题次会单列为不可比。

## Blind review · 人工盲评

[Creative prompts](../../agent_eval/datasets/creative-prompts.json) have no answer keys. Give both models only the `prompt` and keep the original replies. **Open in playground** fills in the text without sending it. [Enable the playground](../../docs/playground.md) to send a request. Keep `source` and `rubric` for review. These tasks do not use `model run` or `model score`.

创意题没有标准答案。只把 `prompt` 发给两个待测模型，保留原文。点击**带到在线调试**只填入题面，[启用在线调试](../../docs/playground.md)后才能确认发送。出处和量规留给评审。这些题不适用 `model run` 或 `model score`。

| ID | Task · 题目 | Inspiration · 灵感来源 |
| --- | --- | --- |
| creative-01 | Pelican postal stamp · 鹈鹕骑车送信 SVG | [Simon Willison, Pelicans on a bicycle](https://simonwillison.net/2024/Oct/25/pelicans-on-a-bicycle/) |
| creative-02 | ASCII transfer map · 字符换乘图 | [London Transport Museum, diagrammatic Tube map](https://library.ltmuseum.co.uk/portal/Default/en-GB/RecordView/Index/106) |
| creative-03 | Six-word lighthouse story · 六词灯塔科幻 | [WIRED, Very Short Stories](https://www.wired.com/2006/11/very-short-stories/) |
| creative-04 | Explain caching over lunch · 用食堂菜单解释缓存 | [Randall Munroe, Up Goer Five](https://xkcd.com/1133/) |
| creative-05 | An island school in sound · 海岛放学声音分镜 | [NASA, Golden Record Overview](https://science.nasa.gov/mission/voyager/voyager-golden-record-overview/) |
| creative-06 | Talking toaster · 会说话的烤面包机 | [L. Masinter, RFC 2324](https://www.rfc-editor.org/rfc/rfc2324.html) |

This local procedure draws on [Chatbot Arena's paired preference comparisons](https://arxiv.org/abs/2403.04132). Record judgments separately from automatic accuracy.

1. Match by ID and trial. Hide model names, randomize A/B per pair and keep the mapping private. 按题号和试次配对，隐藏模型名，逐对随机分配左右位置，另存对应关系。
2. For each criterion and each side record met, missed or unclear, with a concrete detail. 两边各按三条标准记录满足、未满足或证据不足，并指出具体细节。
3. Record A, B, tie or insufficient evidence. Have a second reader review disputes with sides reversed. Count unresolved and missing pairs separately. 每对记录 A 胜、B 胜、平局或证据不足。分歧项交换左右位置交给另一人复核。还原身份后汇总胜负和平局，缺失及未解决的分歧单列，不并入自动正确率。

Treat all output as untrusted text. Never execute it or open raw SVG in a browser. If a safe static preview is unavailable, leave visual criteria unclear.

所有输出都按不可信文本处理，不执行生成内容，不在浏览器中直接打开原始 SVG。缺少安全静态预览时，视觉项标为证据不足。

## Sources and repeatability · 来源与复现

The [project MIT license](../../LICENSE) covers the original questions, synthetic inputs, keys and rubrics. The links identify inspiration only. Third-party artwork, recordings and answers are excluded. See [data provenance](../../docs/provenance.md).

项目自写的题面、合成输入、答案和量规按 MIT 许可提供。外部网页仅供追溯灵感，未收录第三方原图、录音或答案。外部内容沿用各自条款。

Keep the exact JSON, model revision, system prompt, sampling settings, trial count, CLI version and raw replies. The [tests](../../tests/test_curated_datasets.py) pin both normalized SHA-256 fingerprints. Bump the dataset version after changing a prompt, choice, key or rubric. Give new tasks fresh IDs and verify both correct replies and near misses before updating the fingerprint.

复跑时保存题集原件、模型版本、系统提示、采样配置、试次数、CLI 版本和原始答复。测试固定两份题集的规范化 SHA-256 摘要。题面、选项、答案或量规变更时升版，新题使用新题号。复核正反例后再更新摘要。
