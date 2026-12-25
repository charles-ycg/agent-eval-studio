# Models and providers · 模型与供应商

[English quick start](../README.md) · [中文首页](../README_CN.md) · [Trace formats](format.en.md) · [轨迹格式](format.md)

Choose whether to **run an agent**, **replay a recording**, or **ask a judge**. These three operations have separate data flows.

先区分被测模型、历史轨迹和语义裁判。三个入口的数据流相互独立。

| Goal · 目标 | Entry point · 接入方式 |
| --- | --- |
| Run a model · 运行被测模型 | Wrap your own client in `run_cases` or `run_matrix`. The adapter selects a client and controls authentication, network access and tool side effects. 模型名只标记配置，适配器负责选择客户端、鉴权、请求和工具执行。 |
| Replay · 离线回放 | Import [text Chat Completions messages](../examples/messages.json) or [other traces](format.en.md#import-an-existing-trace). No vendor SDK or key is needed. 导入已有记录即可用本地规则重评，无需调用原模型。 |
| Grade text · 语义评分 | A `judge` check uses a Python callback or the optional HTTPS client below. 裁判只给已有轨迹打分，配置裁判不会启动被测模型。 |

## Offline model adapter · 离线接入示例

Run from the source root with Python 3.10+. This scripted model exercises the adapter boundary without inference, dependencies or network access.

在源码根目录运行。示例使用固定回复，验证适配与评分流程，无需模型权重或密钥。

```sh
python3 - <<'PY'
from agent_eval import run_cases, report

class LocalModel:
    def reply(self, text):
        return {"Where is P7?": "Shelf A"}.get(text, "Unknown")

def factory(session):
    client = LocalModel()
    return lambda turn: client.reply(turn["text"])

task = {
    "id": "P7", "group": "stock", "title": "Locate P7",
    "turns": [{"text": "Where is P7?"}],
    "checks": [{"id": "location", "label": "Correct shelf", "kind": "equals",
                "where": {"type": "answer"}, "path": "data.text", "value": "Shelf A"}]
}
cases = run_cases([task], factory)
result = report(cases)["rows"][0]["candidate"]
print(result["status"], result["checks"][0]["evidence"])
assert result["status"] == "pass" and result["checks"][0]["evidence"] == [2]
PY
```

Expect `pass [2]`. The runner records the user at #1 and the answer at #2. Replace `LocalModel` with your client. Each trial gets a fresh factory call. Return text per turn, set timeouts on your client, and use `session.emit` for observed tool requests and receipts. `session.call` consumes scripted fixtures. An adapter exception records its type and sets `complete=false`.

预期输出 `pass [2]`。每次试验重新创建客户端，同一次试验可跨轮保留状态。切换供应商时替换客户端、设置超时并逐轮返回文本。用 `session.emit` 记录实际调用和回执，`session.call` 只消费预设回执。适配器异常会记录异常类型并标记轨迹不完整。

For [local inference in Swarm](../integrations/swarm/README.md), MLX LM runs 4-bit Qwen2.5-0.5B-Instruct and Qwen3-0.6B for routing. Specialists use scripted replies. The [OpenAI Agents SDK example](../integrations/openai_agents/README.md) uses a scripted model.

Swarm 示例仅在路由环节运行上述本地模型，专员按脚本回复。OpenAI Agents SDK 示例使用脚本模型。以上示例仅验证各自的执行路径，未验证供应商托管接口。

## Optional remote judge · 可选远程裁判

Add a check like this to a case's `checks` array. For the example above, use this rubric to allow a paraphrase.

将下列检查项加入用例的 `checks` 数组。它允许用不同措辞表述相同的货架位置。

```json
{"id":"meaning","label":"Location stated","kind":"judge","rubric":"Does the reply place P7 on shelf A?"}
```

Set these process variables through your shell or secret manager. [The template](../.env.example) is for reference only. Studio does not load dotenv files.

通过终端或密钥管理工具设置以下进程环境变量。程序不会自动加载 `.env`，请勿把密钥写入配置样例、输入轨迹或版本库。

| Variable | Value · 取值 |
| --- | --- |
| `EVAL_JUDGE_URL` | Full HTTPS endpoint ending in `/chat/completions`, without credentials or fragment. 完整接口地址，路径须以 `/chat/completions` 结尾。 |
| `EVAL_JUDGE_MODEL` | Nonblank model ID accepted by the endpoint. 服务支持的裁判模型标识。 |
| `EVAL_JUDGE_KEY` | Raw key without whitespace. The client adds `Authorization: Bearer`. 只填原始密钥，客户端添加 Bearer 前缀。 |

Only run these commands on reviewed, redacted inputs. Replace the filenames with your own.

确认目标服务和脱敏数据后再执行，文件名替换成自己的输入。

```sh
python3 -m agent_eval score cases.json --judge --gate
python3 -m agent_eval compare variants.json --judge --gate
```

- **Scope · 范围** — Each `judge` check on a complete, nonempty trace makes one request per configuration, including the baseline. Local checks, `analyze` and the workbench do not call the judge. 多组实验连同基线逐项请求，可能产生费用。仅设置变量不会触发请求。
- **Request · 请求** — HTTPS POST with a JSON body containing `model` and `messages`. A fixed Chinese system instruction precedes a user message encoding `title`, `rubric` and **all normalized events** as JSON. Each entry is `{"index":1,"event":...}` with one-based numbering. 请求包含用例标题、本项评分标准和全部标准化事件。工具参数、回执和用户文本不会自动脱敏。
- **Response · 响应** — HTTP 200 with `choices[0].message.content` containing a plain JSON string, for example `{"pass":true,"reason":"The reply names shelf A.","evidence":[2]}`. Return a boolean, a nonblank reason and a nonempty list of valid event numbers. 返回内容须为 JSON 文本，结论为布尔值，理由非空，证据编号从 1 开始且不能超出事件总数。客户端不解析流式响应或 Markdown 代码块。
- **Failure · 失败** — The built-in client uses a 30-second socket timeout, caps responses at 1 MiB and does not retry or follow redirects. Transport errors, invalid responses, missing judges and incomplete traces yield `unknown` for the check. 执行失败或证据不足时，该项无法判定。候选用例未全部通过时 `--gate` 返回 1。无效输入或启用 `--judge` 时配置缺失返回 2。未启用门禁时，成功生成报告可返回 0，即使用例未通过。

Other protocols can use a Python `judge(case, check)` callback passed to `evaluate`, `report` or `experiment`. It receives copies of the normalized case and check and returns the same verdict object. Review custom code and redact reports as well as inputs.

其他协议可自行实现同一返回格式的裁判回调。回调能读取完整用例及检查项，网络访问由回调控制。分享前还需检查报告中的原始事件和裁判理由。参见 [数据安全](../SECURITY.md) 和 [裁判实现](../agent_eval/judge.py)。
