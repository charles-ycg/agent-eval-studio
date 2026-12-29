# Capture, replay and judge · 采集、回放与裁判

[Provider URLs and SDK · 厂商接口](providers.md) · [CLI / SDK / HTTP](reference.md) · [Trace format](format.en.md) · [轨迹格式](format.md)

**Already have a trace?** Score it offline. To test a new model, record fresh replies first. A judge is a separate, optional way to check an existing reply.

**已有轨迹可以直接离线评分。** 更换被测模型后需要重新采集。语义裁判只负责核对已有答复，使用独立配置。

| Goal · 目标 | Entry point · 入口 | Data sent · 发送内容 |
| --- | --- | --- |
| Model benchmark · 基模评测 | [`model run`, `model score`, `model ppl`](model-evaluation.md) | Only `run` sends questions and optional system instructions. 评分时参考答案留在本机。 |
| Replay · 离线回放 | `score`, `compare`, `analyze`, **Import JSON / 导入 JSON** | Local by default. 无需模型、密钥或外网。 |
| Get a reply · 获取答复 | [`chat`](providers.md) | One text history to the selected model. 发送一次文本会话。 |
| Capture trials · 采集轨迹 | `record` in Python or the CLI | One request per turn, with this trial's previous replies. 每轮发送本次会话历史，检查规则留在本地。 |
| Run an agent · 运行智能体 | [`run_cases`, `run_matrix`](format.en.md#run-your-own-agent) or [team example · 团队示例](team-api.md) | Your adapter controls clients, tools and side effects. 自有适配器控制模型和工具，配置标签本身不会发起请求。 |
| Judge · 语义评分 | `judge=fn` or explicit `--judge` | The built-in judge receives the title, rubric and all events. 内置远程裁判接收标题、评分标准与全部事件。 |

## Replay a real recording · 回放实测记录

Use Python 3.10+ at the source root. The [saved input](../examples/recorded.json) contains **two trials of one question** from a local MLX LM server running Qwen2.5-0.5B-Instruct-4bit. Both returned `3`. These commands make no model requests.

在源码根目录执行。两条记录来自同一道计数题的两次本机 HTTP 请求。预期 `COUNT-01@1`、`COUNT-01@2` 均通过、各 100 分，门禁退出码为 0。打开终端打印的链接可查看用户输入和答复，按 Ctrl+C 退出。

```sh
python3 -m agent_eval score examples/recorded.json --lang en --summary --gate
python3 -m agent_eval serve examples/recorded.json --lang en --db :memory:
```

## Run Qwen locally · 在本机启动 Qwen

**Terminal 1 · 终端一** — On Apple Silicon, use the [Swarm environment and weights](../integrations/swarm/README.md#重新运行真实推理) or an existing MLX LM 0.32.2 installation with the same local weights. The linked setup downloads optional dependencies and models. Only the Qwen2.5 directory is needed here. Verify it against the [checksums](../integrations/swarm/models.sha256) before starting the server.

本例使用 Apple Silicon 与 MLX LM 0.32.2。首次准备环境和权重需要下载，请按上方说明检查模型使用条件。已有对应模型时直接使用本地目录。下列命令只开放本机端口，供开发测试使用。

```sh
grep 'weights/Qwen2.5-0.5B-Instruct-4bit/' integrations/swarm/models.sha256 | shasum -a 256 -c - &&
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 \
  .venv/swarm/bin/mlx_lm.server --host 127.0.0.1 --port 8080 \
  --allowed-origins http://127.0.0.1:8080 --temp 0 \
  --model "$PWD/weights/Qwen2.5-0.5B-Instruct-4bit"
```

**Terminal 2 · 终端二** — Wait for your server to start. From the same source root, use the server's `default_model` alias. The empty key overrides any inherited provider key. Use a fresh output filename on each run.

确认服务已在指定端口启动后，在相同源码目录执行。若端口被占用，请同步更改两处服务端参数和客户端地址。每次另取文件名，避免覆盖已有记录。采集结束后可在终端一按 Ctrl+C 停止模型。

```sh
mkdir -p runs
EVAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions \
EVAL_MODEL_NAME=default_model EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY= \
  python3 -m agent_eval record examples/prompts.json --repeats 2 --lang en > runs/qwen.json &&
python3 -m agent_eval score runs/qwen.json --lang en --summary --gate
```

Inspect `runs/qwen.json` even if capture exits 1. The saved example has one model call, 50 input tokens and 2 output tokens per trial. New replies, token counts and timings may vary. A successful capture says the model replied. Only scoring verifies the reply. Keep a separate record of the exact model revision and sampling settings. The capture file omits connection settings.

即使采集返回 1，也可查看已输出的记录。样本中每次调用输入 50、输出 2 个 token。实际答复、用量和耗时可能不同。采集成功仅表示取得答复，随后评分才核对答案。采集文件不保存连接配置，请另记模型版本和采样设置。

## Record your own cases · 采集自己的问题

Start with [prompts.json](../examples/prompts.json). Use a nonempty array with exactly `id`, `title`, `group`, `checks` and `turns` per scenario. Every turn has only `text`, a nonblank string. Use `"where":{"type":"answer","turn":2}` for the second answer. Without `turn`, an `equals` check can pass on an earlier answer.

按样例修改任务与规则。每个场景只填上述五个字段，`id` 在数组内唯一。每轮只能包含非空白的 `text`。想检查第二轮答复时指定 `turn: 2`。需要系统提示词可用 [`chat`](providers.md)，需要模拟工具或真实回执可用 [`run_cases`](format.en.md#connect-a-real-client)。

The SDK takes explicit arguments. This alternative to the CLI sends two more local requests if you run it while the server is up. Use the [hosted API guide](providers.md) for remote calls. **Only send approved, redacted input after confirming the destination and budget.**

也可以用 Python 直接采集和评分。下例会另发两次本机请求。接入托管服务请看[远程 API 指南](providers.md)，只在明确获准、确认脱敏范围与预算后调用。

```python
import json
from pathlib import Path
from agent_eval import record, report

tasks = json.loads(Path("examples/prompts.json").read_text(encoding="utf-8"))
rows = record(tasks, endpoint="http://127.0.0.1:8080/v1/chat/completions",
              model="default_model", repeats=2)
result = report(rows, lang="en")
print(result["summary"]["pass"], result["breakdown"]["reliability"])
```

- **Requests · 请求数** — Up to `repeats × sum(len(task["turns"]) for task in tasks)` requests. Each trial starts fresh. No automatic retry. 每次试验重新开始，后续轮次重发本次会话历史，输入用量会随之增加。
- **Usage · 用量** — A complete trial sums each field reported on every turn. `duration_ms` sums client request times. Cost is never inferred. 只有各轮均有的用量字段才会合计。缺值留空，费用请按账单另填。
- **Errors · 异常** — A failed request stops its trial, records an `error` event with the exception type and sets `complete=false`. Other trials continue. The incomplete row has no usage totals. Read completeness with `row.get("complete", True)`. 一次失败只中止当前试验，后续仍可能收费。CLI 输出轨迹并以 1 退出。配置或输入校验失败返回 2。详见[接口速查](reference.md)。

### Run a team · 运行团队

For [Swarm](../integrations/swarm/README.md), local models choose a route and scripted specialists reply. The [OpenAI Agents SDK example](../integrations/openai_agents/README.md) uses a scripted model. For fresh single, serial and parallel calls to one configured API, follow [the team example](team-api.md).

Swarm 的本机推理只负责分流，专员按脚本回复。OpenAI Agents SDK 示例使用脚本模型。若要在同一模型接口上实跑单体、串行和并行三组，请看[团队采集](team-api.md)。

The [source example](../examples/team_api.py) generates text directly. The built-in `team` example uses constrained label selection. The script reads the same `EVAL_MODEL_*` settings as `record`. The inline settings above expire after the command. Configure your intended endpoint again before running the example. Three tasks can send **up to 18 requests**. With the local MLX server still running, use the following from the source root.

[团队示例](team-api.md)复用 `EVAL_MODEL_*`。前面命令行的临时设置不会保留。以下仅使用本机 MLX 接口，三题最多请求 18 次。需先启动本机模型并确认端口，输出文件请使用新名称。该示例直接生成文本，结果可能与内置 `team` 的限定选项推理不同。

```sh
mkdir -p runs
EVAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions \
EVAL_MODEL_NAME=default_model EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY= \
  python3 -B -m examples.team_api --limit 3 > runs/team-api.json &&
python3 -m agent_eval compare runs/team-api.json --summary --lang en
```

In a local Qwen2.5 run, the editor always chose A. Each configuration passed 1/3 across the same three questions. All 18 requests returned successfully. The summary showed `BLOCK` for both candidates. A new model run may give different answers.

本机 Qwen2.5 实跑中，三组分别发出 3、6、9 次成功请求，编辑每题都选 A，各答对 1/3。两个候选组的门禁都未通过。若要让命令退出码体现门禁结果，请给 `compare` 加 `--gate`。

## Optional remote judge · 可选远程裁判

To test a judge, save one synthetic case as `runs/judge.json` after creating `runs/`. With no judge, the check is `unknown`. The optional command below makes one HTTPS request when configured correctly.

先创建 `runs/`，把以下数组保存为 `runs/judge.json`。默认未启用裁判时，检查为证据不足。启用后会向指定裁判发送一次请求，可能另行计费。

```json
[{
  "id": "shelf", "group": "stock", "title": "Locate P7",
  "events": [
    {"type":"result","name":"lookup","data":{"item":"P7","shelf":"A"}},
    {"type":"answer","name":"reply","data":{"text":"P7 is on shelf A."}}
  ],
  "checks": [{"id":"meaning","label":"Supported location","kind":"judge",
              "rubric":"Does the reply match the shelf in the lookup receipt?"}]
}]
```

Use a secret manager to inject the three `EVAL_JUDGE_*` variables listed in [the template](../.env.example). Studio does not load dotenv files. **Only run this after explicit approval** for the destination, data and cost.

通过密钥管理工具注入 `EVAL_JUDGE_URL`（完整 HTTPS 地址，以 `/chat/completions` 结尾）、`EVAL_JUDGE_MODEL` 和 `EVAL_JUDGE_KEY`（原始密钥）。程序不会自动加载 `.env`。请先确认外发与费用授权。

```sh
python3 -m agent_eval score runs/judge.json --judge --lang en --summary --gate
```

- **Scope · 范围** — `score` and `compare` send one request per `judge` check on each complete, nonempty trace, including the baseline. Workbench scoring and CLI `analyze` stay local. 多组实验含基线，设置变量本身不会触发请求。
- **Request · 请求** — The [client](../agent_eval/judge.py) adds Bearer authentication. The body contains `model` and `messages`. A Chinese instruction precedes the title, rubric and **all normalized events** with one-based indices. 工具参数、回执和用户文本不会自动脱敏。
- **Response · 响应** — Return HTTP 200 and plain JSON text in `choices[0].message.content`, e.g. `{"pass":true,"reason":"Shelf A matches the receipt.","evidence":[1,2]}`. Use a boolean, a nonblank reason and valid event numbers. 不接受空证据、越界编号、流式响应或 Markdown 代码块。
- **Failure · 失败** — A 30-second socket timeout, a 1 MiB response limit, no redirects and no retries apply. Request errors or invalid verdicts yield `unknown`. 缺证会拦截门禁，`--gate` 返回 1。启用裁判时配置不合法返回 2。

For another protocol, pass a [Python callback](format.en.md#add-a-judge) to `evaluate`, `report` or `experiment`. It receives copies of the normalized case and check and returns the same verdict object. 回调能读取完整用例，网络访问由回调控制。分享前请检查[原始轨迹和裁判理由](../SECURITY.md)。
