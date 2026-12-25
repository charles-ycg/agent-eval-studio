# Compare agents through a model API · 用模型 API 对比单体和团队

Does an editor get more questions right with help from readers? [Run the example](../examples/team_api.py) against one model, then use Studio to compare the answers, handoffs and usage on the **same questions**. Each role makes a fresh, non-streaming text request through [`agent_eval.chat`](../agent_eval/models.py).

多一名或两名读者，编辑能多答对几题？示例让同一个模型分别承担不同角色，每次独立请求。Studio 按题号对齐三组轨迹，可逐题检查最终答案、交接内容和用量。

| Configuration · 配置 | Inputs to the editor · 编辑收到的输入 | Max requests per task · 每题最多请求 |
| --- | --- | ---: |
| `single` | Full question · 完整题目 | 1 |
| `serial` | Question and Reader 1's judgment of statement 1 · 题目及读者 1 对陈述 1 的判断 | 2 |
| `parallel` | Question and two independent judgments, one per statement · 题目及两名读者分别对两条陈述的判断 | 3 |

## Capture · 采集

Run from the **source root** with Python 3.10+. The client needs only the standard library. Supply a running model server separately. For an offline MLX LM server, adapt the following local settings. Verify that the server cannot forward your requests. Clear any hosted key in this shell first.

在**源码根目录**使用 Python 3.10 及以上版本。客户端只用标准库，模型服务需另行启动。以下以本地 MLX LM 为例，按实际服务替换完整地址和模型名。请先确认服务不会向外转发请求，并清除当前终端中已有的远程密钥。

```sh
unset EVAL_MODEL_KEY
export EVAL_MODEL_PROTOCOL=openai
export EVAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions
export EVAL_MODEL_NAME=default_model
```

**For a hosted API**, skip the local block. Follow the [provider guide](providers.md) and inject `EVAL_MODEL_URL` (full HTTPS POST URL), `EVAL_MODEL_NAME`, `EVAL_MODEL_PROTOCOL` (`openai`, `responses`, `anthropic` or `gemini`) and the raw `EVAL_MODEL_KEY` through your secret manager. The script sends task text and reader labels to this endpoint. **Hosted calls may incur charges.** No `.env` file is loaded.

**使用远程 API 时跳过上面的本机配置。** 参照[供应商接入指南](providers.md)，通过密钥管理工具注入完整 HTTPS 地址、模型名、协议和原始密钥。题目和读者建议会发给所选服务，可能产生费用。程序不会加载 `.env` 文件。

Choose a new output filename. The default three tasks make at most 18 requests. Start with `--limit 1` for at most six. `--limit 12` runs all [12 synthetic tasks](../benchmarks/team_model/tasks.py) in up to 72 requests. The default `--max-tokens 256` applies to each request.

每次使用新文件名。默认取前三题，最多 18 次请求。用 `--limit 1` 可先试一题，最多 6 次请求。全部 12 道自建题最多请求 72 次。每次请求默认的输出上限为 256 个 token。

```sh
mkdir -p runs
python3 -B -m examples.team_api --limit 3 > runs/team-api.json
```

## Replay offline · 离线复评

```sh
python3 -B -m agent_eval compare runs/team-api.json --lang en --summary
python3 -B -m agent_eval analyze runs/team-api.json --baseline single --candidate parallel --lang en
python3 -B -m agent_eval serve runs/team-api.json --lang en
```

Expect three configuration rows and three cases per row for `--limit 3`. In **Reference** choose `single` and in **Current** choose `parallel`. Select `DATA-1` and **Compare traces**. North converted 18/100 and South 12/50. Only South reached 20%, so the correct answer is C. A means both, B first only and D neither. Passing requires exactly one `answer`, from `Editor`, with the correct letter.

将命令中的 `en` 改为 `zh`。运行三题时，摘要有三行配置，每行分母为 3。在工作台中把“对照组”设为 `single`，“当前组”设为 `parallel`，选中 `DATA-1` 后点击“双轨对照”。北区转化率为 18%，南区为 24%，仅第二条达到 20%，正确答案是 C。A 表示两条都对，B 仅第一条对，D 都错。只有编辑给出唯一且正确的答案才通过。

## Read one trace · 核对一条轨迹

**Handoffs.** In a complete parallel answer, readers #2 and #3 each see the evidence and one statement. Each has `parents: [1]`. Editor #4 receives the question and both Y/N labels in statement order, even if Reader 2 finishes first. Inspect `data.prompt` and `parents: [1, 2, 3]`. These links show the editor's inputs. They cannot establish whether the editor relied on them or whether the server processed both requests concurrently.

**交接。** 并行组用两个线程发起独立请求。读者 #2 和 #3 各看到证据和一条陈述，都只依赖问题 #1。编辑 #4 收到完整题目和按陈述编号排列的两个 Y/N 标签。可在 `data.prompt` 和 `parents` 中核对。依赖关系无法证明编辑采纳了建议或服务端同时执行了推理。

**Failures.** An invalid label or extra prose fails the task. Only surrounding whitespace is ignored. A request or response error makes the case incomplete and `unknown`. Either reader error skips the editor and preserves the other reader's result. Capture exits 1 on incomplete traces and 0 on complete captures. Use `compare --gate` to require passing candidates.

**失败。** 忽略首尾空白后，模型必须返回规定的大写单字母。格式错误记为失败。请求或响应异常记为采集不完整，判定为 `unknown`。任一读者出错会跳过本题编辑，保留另一名读者的记录。采集退出码 1 表示有不完整轨迹，仍可复评。退出码 0 仅表示采集完整。要检查候选组是否全部通过，可用 `compare --gate`。

**Usage.** Each case reports elapsed wall time across all its requests. Call and token counts require full coverage for each field. Inspect the paired count `n` in `analyze` under `team_value.usage`. Missing costs remain unknown.

**用量。** 每题记录实际总耗时，并行时不会累加两名读者的耗时。调用次数和 token 数按字段汇总，缺少任一请求的对应计数就略去该项。用 `analyze` 查看 `team_value.usage` 中各项的有效配对数 `n`。没有费用数据不能按零计费。

## Local check · 本地验证

We used [these weights](../integrations/swarm/models.sha256) behind the OpenAI-compatible HTTP endpoint of MLX LM 0.32.2, temperature 0, with thinking disabled for Qwen3. Each run used `--limit 12`. Each cell gives **passed tasks / 12 and observed HTTP requests**.

本机通过 MLX LM 0.32.2 的 OpenAI 兼容接口分别运行两套权重，温度为 0，Qwen3 关闭思考模式。每格依次为**通过题数 / 12 和实际请求数**。

| Local model · 本机模型 | `single` | `serial` | `parallel` |
| --- | --- | --- | --- |
| [Qwen2.5-0.5B-Instruct-4bit](../examples/team-api-qwen25.json) | 3/12 · 12 | 3/12 · 24 | 3/12 · 36 |
| [Qwen3-0.6B-4bit](../examples/team-api-qwen3.json) | 3/12 · 12 | 2/12 · 21 | 3/12 · 34 |

Reproduce the counts offline with the two linked inputs. 用表中的原始输入离线复算。

```sh
python3 -m agent_eval compare examples/team-api-qwen25.json --lang en --summary
python3 -m agent_eval compare examples/team-api-qwen3.json --lang en --summary
```

Every valid editor answer was A. On Qwen2.5's `NOTE-1`, both parallel readers correctly returned N, yet the editor chose A instead of D. On Qwen3, invalid reader labels prevented three serial and two parallel editor requests. Those cases stayed in the denominator. We tested formatting prompts on the first three questions. These runs check integration on 12 distinct questions, with no hosted calls or evidence of a general team advantage. The [archived 72 traces](../benchmarks/team_model/README.md) use local logits and two option orders. This example generates text and uses one order.

两套模型的有效编辑答复全部选 A。Qwen2.5 的 `NOTE-1` 中，两名并行读者都正确回答 N，编辑仍选了 A，正确选项是 D。Qwen3 有 3 条串行和 2 条并行轨迹因读者标签无效跳过编辑，这些题仍计入分母。前三题用于试验输出格式。两次验证只覆盖同一批 12 道题，未调用云端模型，无法推断团队普遍更好。[已归档的 72 条轨迹](../benchmarks/team_model/README.md) 使用本地 logits 和两种选项顺序。本例通过 API 生成文本，只用一种顺序。

## Use your own tasks · 替换题目

Pass a list of `(id, title, source, first_statement, second_statement, key)` tuples to [`collect`](../examples/team_api.py) with the same keyword arguments as `chat`. Use unique IDs and an A/B/C/D answer key. The grader keeps the answer key local. The JSON includes prompts, labels, usage and checks. It omits connection settings and free-form model output. Review the file before sharing, and record the model version and sampling settings separately.

在 Python 中调用 `collect(tasks, endpoint=..., model=..., protocol=..., api_key=...)`，每题按顺序提供唯一题号、标题、证据、两条陈述和正确选项。标准答案仅用于本地判分。JSON 保存提示词、有效标签、用量和检查项，不保存连接配置或模型自由文本。分享前请检查文件内容，另行记录模型版本及采样设置。
