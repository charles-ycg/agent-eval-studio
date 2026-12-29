# Model API guide · 模型 API 接入

For [model evaluation](model-evaluation.md), use these settings with `model run` to collect answers. To check which option the model prefers, supply scores for each option. Next-token prediction needs scores for the original text, either per token or summed over each passage. A chat reply alone is not enough.

做[基模评测](model-evaluation.md)时，按本页配置接口，用 `model run` 采集实际回答。想看模型更倾向选哪个答案，需要每个选项的得分。想看模型有多擅长预测下文，需要它给原文中每个片段（token）的概率或每段文字的汇总分数。只拿到聊天回答还不够。

[Local Qwen, capture and judges · 本机 Qwen 与裁判](models.md) · [Team API · 团队采集](team-api.md) · [CLI / SDK / HTTP](reference.md)

**Start offline.** From the source root, `python3 -m agent_eval score examples/recorded.json --lang en --summary --gate` replays [two real Qwen replies](../examples/recorded.json). Both trials pass. To get new replies, use `chat` for one request or `record` for replayable cases. Neither requires a vendor SDK.

**默认离线。** 上述命令只重评已采集的记录。工作台导入轨迹时离线评分，导入完整报告时保留原判定。要取得新答复，单次请求用 `chat`，批量采集用 `record`。可复现[本机 MLX LM 实测](models.md)，也可按下表选择托管接口。裁判另行配置。

## Call a local model · 本机调用

Use Python 3.10+ with Ollama already running and [`llama3.2:1b`](https://ollama.com/library/llama3.2%3A1b) installed, or substitute a local tag from `ollama list`. [Disable cloud features](https://docs.ollama.com/faq) by setting `OLLAMA_NO_CLOUD=1` on the **server** and restarting it. A loopback address alone cannot prevent a server from forwarding data.

先确认 Ollama 服务已关闭云功能并装有本地权重。[本地接口无需密钥](https://docs.ollama.com/api/authentication)。在源码根目录运行下例，检查模型能否严格按要求只回答一个词。

```sh
python3 - <<'PY'
from agent_eval import chat, evaluate

messages = [{"role": "user", "content": "Reply with exactly the word BLUE."}]
reply = chat(messages, endpoint="http://127.0.0.1:11434/v1/chat/completions",
             model="llama3.2:1b")
case = {
    "id": "color-1", "group": "format", "title": "One word",
    "messages": messages + [{"role": "assistant", "content": reply["text"]}],
    "usage": reply["usage"],
    "checks": [{"id": "word", "label": "Exactly BLUE", "kind": "equals",
                "where": {"type": "answer"}, "path": "data.text", "value": "BLUE"}],
}
print(repr(reply["text"]), evaluate(case, lang="en")["status"], reply["usage"])
PY
```

`'BLUE'` passes. `'BLUE.'` fails. The model determines the reply. 句号或额外空白都会导致精确匹配失败。多轮任务可在 [`run_cases`](format.en.md) 的适配器中维护消息历史，每轮返回 `reply["text"]`。

## Choose an endpoint · 选择完整接口

**Checked against provider documentation on 2026-12-25.** These examples cover non-streaming, single-turn text. Hosted requests were tested with simulated responses only. Ollama is a configuration example. The live HTTP capture used MLX LM. Choose a model available to your account and use the key issued for that site and region. Each URL includes the POST path. Supply the exact API model ID, including case.

**2026-12-25 按官方文档核对，未做云端实测。** 托管服务只验证了请求格式与模拟响应。下表按单轮、非流式、纯文本列示。模型名区分大小写，账号权限、地域和额度以对应控制台为准。下列每行均需传完整地址，SDK 不会自动拼接路径。

| Provider · 官方文档 | `endpoint` | `protocol` · `model` | Conditions · 适用条件 |
| --- | --- | --- | --- |
| [Ollama](https://docs.ollama.com/api/openai-compatibility) | `http://127.0.0.1:11434/v1/chat/completions` | `openai` · `llama3.2:1b` | Installed chat model · 已安装的本机对话模型 |
| [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) | `https://api.openai.com/v1/chat/completions` | `openai` · [`gpt-5.4-mini`](https://developers.openai.com/api/docs/models/gpt-5.4-mini) | Chat Completions in [supported regions](https://developers.openai.com/api/docs/supported-countries) · 仅支持该接口的模型 |
| [OpenAI Responses](https://developers.openai.com/api/reference/python/resources/responses/methods/create/) | `https://api.openai.com/v1/responses` | `responses` · [`gpt-5.4-mini`](https://developers.openai.com/api/docs/models/gpt-5.4-mini) | [Stateless text](https://developers.openai.com/api/docs/guides/conversation-state) · 仅回传可见对话，不续接服务端会话 |
| [Anthropic](https://platform.claude.com/docs/en/get-started) | `https://api.anthropic.com/v1/messages` | `anthropic` · [`claude-haiku-5-5`](https://platform.claude.com/docs/en/models/overview) | [Workspace-scoped key](https://platform.claude.com/docs/en/api/overview) in [supported regions](https://www.anthropic.com/legal/supported-regions) · 使用工作区密钥，组织级密钥需要另加请求头 |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/generate-content/text-generation) | `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent` | `gemini` · [`gemini-3.5-flash-lite`](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) | [Gemini API regions](https://ai.google.dev/gemini-api/docs/available-regions) · 换模型时同步改路径和 `model` |
| [DeepSeek](https://api-docs.deepseek.com/) | `https://api.deepseek.com/chat/completions` | `openai` · `deepseek-v4-pro` | [Thinking defaults on](https://api-docs.deepseek.com/api/create-chat-completion/) · 预留思考所需的输出额度 |
| Kimi · [中国](https://platform.kimi.com/docs/api/chat) / [Global](https://platform.kimi.ai/docs/api/chat) | CN `https://api.moonshot.cn/v1/chat/completions` · Global `https://api.moonshot.ai/v1/chat/completions` | `openai` · `kimi-k2.6` | Single turn · 需回传 `reasoning_content` 的多轮模式请用自有客户端 |
| Qwen · [北京](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope) / [Singapore](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) | 北京 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions` · SG `https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions` | `openai` · [`qwen-plus`](https://help.aliyun.com/zh/model-studio/deep-thinking) | Replace `{WorkspaceId}` · 填实际业务空间 ID，密钥与地域须匹配 |
| GLM · [智谱](https://docs.bigmodel.cn/cn/api/introduction) / [Z.ai](https://docs.z.ai/api-reference/llm/chat-completion) | CN `https://open.bigmodel.cn/api/paas/v4/chat/completions` · Global `https://api.z.ai/api/paas/v4/chat/completions` | `openai` · `glm-5.4` | General API · GLM-5.4 开启思考，请核对[模型输出上限](https://docs.bigmodel.cn/api-reference/模型-api/对话补全) |
| MiniMax · [中国](https://platform.minimax.cn/docs/guides/text-generation) / [Global](https://platform.minimax.io/docs/guides/text-generation) | CN `https://api.minimax.cn/v1/chat/completions` · Global `https://api.minimax.io/v1/chat/completions` | `openai` · `MiniMax-M4` | [Thinking counts toward the cap](https://platform.minimax.io/docs/api-reference/text-openai-api) · 额度过小可能没有最终文本 |

## Opt in to a hosted call · 主动调用远程模型

**Hosted calls send your messages and can cost money.** Only proceed with explicit authorization for the destination, redacted inputs and budget. Run one of the following alternatives in a clean shell without command tracing. Each uses a different input and makes **one** request. The SDK reads only its arguments. Studio never loads `.env` automatically.

**远程调用会发送消息，可能计费。** 仅在明确获准并核对目标、脱敏输入和预算后操作。以下两种方式任选其一，每种各发一次请求。请关闭命令跟踪，通过密钥管理工具注入原始密钥，不加 `Bearer` 前缀。请勿把密钥写入 URL、文件或命令历史。

### CLI

This example assumes a secret manager has injected `OPENAI_API_KEY`. It maps that variable to Studio's `EVAL_MODEL_KEY` for just the capture process. Use a new filename for each run.

以下示例假定已通过密钥管理工具注入 `OPENAI_API_KEY`，只给当前采集进程设置模型配置。在源码根目录执行。采集后使用同一文件离线评分，或将其导入工作台。

```sh
mkdir -p runs
EVAL_MODEL_URL=https://api.openai.com/v1/chat/completions \
EVAL_MODEL_NAME=gpt-5.4-mini EVAL_MODEL_PROTOCOL=openai \
EVAL_MODEL_KEY="${OPENAI_API_KEY:?Inject the approved OpenAI key first}" \
  python3 -m agent_eval record examples/prompts.json --lang en --max-tokens 256 > runs/api.json &&
python3 -m agent_eval score runs/api.json --lang en --summary --gate
```

For a different service, change the URL, model, protocol **and key source together**. The `record` command reads only the four `EVAL_MODEL_*` settings. An unrecognized or missing key may fail at the provider. Check the [capture exit codes](reference.md#cli) before resubmitting.

切换厂商时请同时修改地址、模型、协议和密钥来源。`record` 只读取四项 `EVAL_MODEL_*` 配置，不会自动读取厂商密钥。若采集不完整，先核对退出码和输出文件，再决定是否重发。要比较同一接口下单体与团队的表现，请先看[调用次数与示例](team-api.md)。

### Python

Inject `EVAL_MODEL_URL`, `EVAL_MODEL_NAME`, `EVAL_MODEL_PROTOCOL` and `EVAL_MODEL_KEY` for a single row of the table above. For example, the Anthropic row maps to `https://api.anthropic.com/v1/messages`, `claude-haiku-5-5`, `anthropic` and your workspace-scoped Claude API key.

按上表同一行注入四个环境变量。以 Gemini 为例，`EVAL_MODEL_PROTOCOL=gemini`，模型 ID 必须与 URL 中 `/models/` 和 `:generateContent` 之间的部分完全相同。以下脚本显式传参，可直接运行。

```sh
python3 - <<'PY'
import os
from agent_eval import chat

reply = chat([{"role": "user", "content": "Reply with exactly the word BLUE."}],
             endpoint=os.environ["EVAL_MODEL_URL"], model=os.environ["EVAL_MODEL_NAME"],
             protocol=os.environ["EVAL_MODEL_PROTOCOL"], api_key=os.environ["EVAL_MODEL_KEY"],
             timeout=60, max_tokens=256)
print(repr(reply["text"]), reply["usage"])
PY
```

## Protocol limits · 协议边界

Studio requires nonempty final text and an explicit end marker. When a [MiniMax response](https://platform.minimax.io/docs/api-reference/text-chat-openai) includes `base_resp`, both the model and judge adapters require `status_code=0` even on HTTP 200.

| Protocol | End marker accepted by Studio |
| --- | --- |
| [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) and the optional judge | `choices[0].finish_reason` is `stop` |
| [Responses](https://developers.openai.com/api/reference/python/resources/responses/methods/create/) | Both response and final message have `status=completed`. A reasoning item may omit its status. If present it must be `completed` |
| [Anthropic Messages](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) | `stop_reason` is `end_turn` or `stop_sequence` |
| [Gemini generateContent](https://ai.google.dev/api/generate-content) | `candidates[0].finishReason` is `STOP` |

Incomplete captures stay `unknown` even if a fragment matches the expected answer. With an older compatibility proxy, check its end markers before a batch. A missing or null end marker yields `invalid_response`. Explicit length limits, including the [GLM](https://docs.z.ai/api-reference/llm/chat-completion) marker `model_context_window_exceeded`, yield `truncated`.

使用兼容网关时，先用一条请求核对上表的结束标记。缺失或空标记会记为 `invalid_response`，明确超长记为 `truncated`。即使片段碰巧答对，未完整采集的结果仍是 `unknown`。

- **Messages · 消息** — Each item has only `role` and nonblank string `content`. Start with an optional `system`, then a `user`. Use `user` and `assistant` for visible text history. Use your client if the provider needs additional state between turns. For streaming, tools, media or custom headers, [wrap your client](format.en.md). 若需要流式、工具、多模态、自定义请求头、跨轮保留推理字段，请接入自有客户端。
- **Protocol · 协议** — `openai` uses Bearer and sends `max_completion_tokens` to `api.openai.com`, `api.moonshot.cn`, `api.moonshot.ai`, [`api.minimax.cn`](https://platform.minimax.cn/docs/api-reference/text-chat-openai) and [`api.minimax.io`](https://platform.minimax.io/docs/api-reference/text-chat-openai), otherwise `max_tokens`. `anthropic` uses [`x-api-key`](https://platform.claude.com/docs/en/api/messages/create), [`anthropic-version: 2023-06-01`](https://platform.claude.com/docs/en/api/versioning) and `max_tokens`. `gemini` uses `x-goog-api-key` and `generationConfig.maxOutputTokens`. 兼容服务必须接受对应字段并返回完整文本。
- **Responses** — `responses` uses Bearer, `input`, `max_output_tokens` and [`store: false`](https://developers.openai.com/api/docs/guides/migrate-to-responses). The adapter accepts one completed assistant message with final text. It excludes progress and reasoning items, rejects refusals, tools and [truncation](https://developers.openai.com/api/docs/guides/reasoning), and replays prior assistant answers with `phase=final_answer`. It does not preserve encrypted reasoning or provide a data retention guarantee. 仅保留最终文本，需完整跨轮状态时请使用原厂客户端。输出用量使用 `output_tokens`，不重复计算推理用量。
- **Limits · 边界** — One POST over HTTPS, HTTP only on loopback. Defaults are a 60-second socket timeout and 256 output tokens. No redirects or retries. Keep credentials and fragments out of URLs. The only supported query is a single `api-version` parameter. The response must be HTTP 200 with a nonblank final text and fit in 1 MiB. An explicit length stop raises an error. 超时或截断仍可能计费。推理模型可能耗尽额度，调整上限前先确认预算。
- **Usage · 用量** — A successful call returns `text` and `usage` with `model_calls=1`, client `duration_ms` and available token counts. Anthropic input includes reported [cache reads and writes](https://platform.claude.com/docs/en/build-with-claude/prompt-caching). Gemini output includes reported [thought tokens](https://aistudio.google.com/api-reference/generate-content). Missing counts stay unknown. 缺失的计数留空，耗时只覆盖该请求。`record` 按试验合计各轮都有的字段。费用以账单为准。
- **Judge · 裁判** — [`--judge`](models.md) separately sends the title, rubric and recorded events for eligible checks to an HTTPS Chat Completions endpoint. 裁判使用独立的 `EVAL_JUDGE_*` 配置，可能另计费。切换裁判不会重新运行被测模型。

## Troubleshoot a capture · 采集排错

If `record` exits 1, keep the JSON from stdout. Stderr lists each error code once. Find the failed turn in the `error` event and read `data.model_error`. For a direct `chat` call, use `from agent_eval.models import model_error_code` and call `model_error_code(exc)` on the caught exception.

`record` 返回 1 时仍会输出轨迹。标准错误按错误码去重，具体轮次见 `error` 事件的 `turn` 和 `data.model_error`。错误码只取 HTTP 状态或本地分类。重发前请核对已完成的试验和用量，避免重复计费。

| Code · 错误码 | What to check · 排查方向 |
| --- | --- |
| `http_401`, `http_403` | Key, region and model permissions · 密钥、地域和模型权限 |
| `http_404`, `http_405`, `http_3xx` | Final POST path and model ID. Redirects are disabled. · 核对完整路径和模型 ID，客户端不跟随重定向 |
| `http_429`, `http_5xx` | Rate limits or quota for 429, service health for 5xx · 429 查限流和额度，5xx 查服务状态 |
| `network`, `timeout` | Connectivity, TLS and server latency · 网络、证书与服务耗时 |
| `truncated`, `response_too_large` | Context and output token limits, or the 1 MiB response cap · 上下文、输出上限或 1 MiB 响应限制 |
| `invalid_response` | Check for complete, non-streaming text and valid usage · 核对非流式最终文本与用量格式 |
| `configuration`, `unknown`, other HTTP codes | Check request settings and consult the service operator · 核对请求配置，必要时联系服务维护方 |
