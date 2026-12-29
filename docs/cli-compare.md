# Compare Codex CLI models · 对比 Codex CLI 中的模型

Did a model change break the output your scripts consume? Send the same [12 developer questions](../agent_eval/datasets/cli-regression.json) to two model IDs through one installed CLI. Inspect the answers that changed and distinguish wrong results from formatting failures. The CLI adds its own instructions and defaults. For a direct model API benchmark, use [`model run`](model-evaluation.md#generated-answers).

换模型后，原来能解析的输出还符合要求吗？用同一套 CLI 给两个模型各做 12 道开发题，点开退化项，区分算错、格式变化和采集失败。结果包含 CLI 默认指令和设置的影响。直接评测模型接口时请用 [`model run`](model-evaluation.md#generated-answers)。

## 1. Preview offline · 离线预览

Run from this source checkout with Python 3.10+. The [example](../examples/cli_compare.py) previews the plan without starting the CLI, inspecting sign-in or writing files. The default plan is 12 questions × 2 models = 24 CLI turns.

在源码根目录用 Python 3.10+ 运行。预览不需要安装 CLI，不检查登录状态，也不写文件。默认 12 题 × 2 个模型，共 24 次 CLI 调用。

```sh
python3 -m examples.cli_compare --baseline OLD --candidate NEW
```

## 2. Capture a small comparison · 先试两题

Replace `OLD` and `NEW` with distinct model IDs available to your already authenticated CLI. Review the prompts before adding `--execute`. **This sends prompts to the service and may incur charges.** Use a fresh output filename. Check `codex exec --help` for the required flags if your CLI differs from `codex-cli 0.144.5`.

将 `OLD`、`NEW` 换成已登录 CLI 可用的两个不同模型 ID。先检查题干，再加 `--execute`。**执行会向服务发送题目，可能消耗额度或产生费用。** 每次请换用新文件名。参数依据 `codex-cli 0.144.5` 的帮助核对，其他版本请先检查 `codex exec --help`。

```sh
mkdir -p runs
python3 -m examples.cli_compare --baseline OLD --candidate NEW \
  --limit 2 --max-requests 4 --timeout 120 --execute --output runs/cli.json
python3 -m agent_eval model score runs/cli.json --summary
python3 -m agent_eval serve runs/cli.json --db :memory: --port 0
```

Open the complete printed URL. In Models, inspect **Regressed** and **Fixed** first, then check coverage. Stop the server with Ctrl+C. For all 12 questions, remove `--limit 2`, set `--max-requests 24` and choose a new file. Use `--dataset FILE` for a [local JSON or JSONL set](model-evaluation.md#generated-answers).

打开终端输出的完整地址，在基模评测页先看退化、修复，再核对覆盖率。按 Ctrl+C 停止服务。跑满 12 题时去掉 `--limit 2`，把上限改为 `--max-requests 24`，并换用新文件。可用 `--dataset FILE` 指定[本地 JSON 或 JSONL 题集](model-evaluation.md#generated-answers)。

## 3. Keep today's baseline · 分两次留存

If the old model might become unavailable, save its raw file now. Run the second command after switching models. Reuse the exact dataset and selection. Score the old file first or import both raw files into `/models`. Check the CLI versions before attributing a change to the model.

旧模型可能下线时，先执行第一条采集命令。切换后再用相同题集和选题范围采集新模型。重评时旧文件在前，也可将两份原始文件一起导入 `/models`。若两次 CLI 版本也变了，单凭这个对比无法确定变化来自模型。

```sh
mkdir -p runs
python3 -m examples.cli_compare --baseline OLD --execute --output runs/old.json
python3 -m examples.cli_compare --candidate NEW --execute --output runs/new.json
python3 -m agent_eval model score runs/old.json runs/new.json --summary --lang zh
```

## Reading the evidence · 如何判断结果

For example, `cli-01` asks for a bare number. A change from `48` to `48 seconds` would count as a regression in format. The [number grader](model-evaluation.md) also accepts an explanation followed by a single final `#### 48` line. A timeout leaves this pair unscored. A small sample cannot establish a model ranking.

以 `cli-01` 为例，题目要求只输出数字。假设旧版答 `48`，新版答 `48 seconds`，这会计为格式退化。[数值判分](model-evaluation.md)也接受推导后以单独一行 `#### 48` 结束的回答，全文只能有一个这样的标记。若新版超时，这对回答不可比。小样本不足以给模型排名。

| Setting · 设置 | What to check | 核对要点 |
| --- | --- | --- |
| `--max-requests` | Defaults to 64 CLI turns across both models. Over-budget plans stop before capture. The wrapper runs serially without retries. The CLI's internal request count and charges may vary. | 默认两组合计最多 64 次，超出时整批拒绝。脚本串行调用，不重试。CLI 内部请求次数和费用可能不同。 |
| `--timeout` | Defaults to 120 seconds per turn. Ctrl+C during a turn marks it `interrupted`, marks pending turns `not_run` and saves earlier answers. | 每题每模型默认 120 秒。答题时按 Ctrl+C，当前题标为 `interrupted`，后续题标为 `not_run`，已采集的回答会保留。 |
| `--output` | Keep the file private. It contains the answer key, dataset fingerprint, requested model ID, CLI version, tool policy, elapsed time, reported input/output tokens and final text or error. `offline` denotes local replay in Studio. | 原始文件含参考答案、题集指纹、请求的模型 ID、CLI 版本、工具策略、耗时、已上报的输入和输出 Token 以及终答或错误码，请妥善保存。`offline` 表示可在本地重评。 |
| Exit code · 退出码 | 0 means preview or complete capture, even with wrong answers. 1 preserves incomplete results. Inspect `timeout`, `cli_error`, `tool_event` or `invalid_response` before rerunning. 2 indicates a plan, setup or file error. | 0 表示预览成功或已采集全部回答，答错也可能返回 0。1 会保留不完整记录，请先检查超时、CLI 失败、工具事件或终答无效。2 表示参数、环境或文件有误。 |

If you see `model_metadata`, the CLI reported missing model metadata. Check the model ID and update the CLI, then repeat both runs with the same version. A fallback setting can change behavior, so Studio excludes this pair from the comparison. `cli_error` denotes another CLI failure. The raw diagnostic stays out of the result file.

`model_metadata` 表示 CLI 找不到模型元数据。核对模型 ID 和 CLI 版本后，使用同一版 CLI 重跑两组。回退配置可能改变模型行为，该题保留为采集错误，不参与修复与退化比较。其他 CLI 错误记为 `cli_error`，原始诊断信息不写入结果文件。

## Boundaries · 执行边界

Only rendered questions and choices go to stdin. Keep answers and secrets out of prompts. Each [non-interactive turn](https://developers.openai.com/codex/noninteractive/) uses a fresh temporary working directory, read-only sandbox, ephemeral session and the CLI's own saved authentication. It skips user configuration and rules, clears MCP settings and requests [feature restrictions](https://developers.openai.com/codex/config-reference/) on command execution, hooks, apps, plugins, browser, search and subagents. The CLI may still expose built-in tools. A recorded tool event invalidates that answer. Use a trusted CLI and trusted datasets. Machine or organization policies may affect available tools. For untrusted inputs use a separate isolated host.

脚本通过标准输入只传渲染后的题干和选项，切勿把答案或密钥写进题干。每题使用独立临时工作目录、只读沙箱和临时会话，由 CLI 自行复用登录状态。脚本跳过用户配置和规则文件，清空 MCP 配置，并请求关闭命令执行、钩子、应用、插件、浏览器、搜索及子代理。CLI 仍可能提供内置工具。检测到工具事件时该题记为采集失败。机器和组织策略仍可能影响工具可用性，请使用可信 CLI 和题集。不可信输入应在单独隔离的主机上运行。
