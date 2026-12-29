# Playground · 在线调试

Plain `serve` stays offline, even when model variables exist. Use `--playground` on a trusted host to try one prompt. The [model workbench](model-evaluation.md) continues to replay saved runs offline.

默认 `serve` 不读取模型环境变量，也不会调用模型。仅在可信的宿主机上加 `--playground` 试发单条提示词。[基模评测](model-evaluation.md) 仍离线回放已有结果。

## Try a local model · 连接本机模型

Start a trusted OpenAI-compatible server separately. This example assumes Ollama is running on port 11434 with `llama3.2:1b` installed. Stop the old workbench and run the following command from the source root. It clears any inherited key for this command.

先单独启动可信的 OpenAI 兼容服务。此例假设本机 11434 端口运行着已安装 `llama3.2:1b` 的 Ollama。停止旧工作台后，在源码根目录运行以下命令。本次命令会清空可能继承的密钥。

```sh
EVAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions \
EVAL_MODEL_NAME=llama3.2:1b EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY='' \
python3 -m agent_eval serve --playground --db :memory:
```

Open [More tools → Playground](http://127.0.0.1:8765/?view=playground&lang=en). Check the model, protocol and host, enter `Reply with just the number 7.`, then confirm and send. The reply shows measured duration and token counts when supplied. A missing count stays unknown.

打开[更多工具 → 在线调试](http://127.0.0.1:8765/?view=playground)，核对模型、协议和主机，输入「只回复数字 7」，确认后发送。结果显示实测耗时，仅展示服务返回的输入、输出 token 数。缺失用量保持未知。

Visiting Settings and returning keeps the current reply in memory. It does not send the prompt again. Editing the request, changing the connection, or reloading the page clears the reply.

查看设置后返回，当前回复仍留在页面内存中，不会重发。修改请求、更换连接或刷新整个页面会清除回复。

For a [different provider](providers.md), inject the full POST URL and public model ID at startup. Choose `openai` (default), `responses`, `anthropic` or `gemini`. Inject `EVAL_MODEL_KEY` through a trusted process environment if needed. Use HTTPS outside loopback. Studio does not load `.env`. Restart to change the destination and refresh any old tabs.

接入[其他服务](providers.md)时，启动前设置完整 POST 地址与可公开的模型 ID。协议可选 `openai`（默认）、`responses`、`anthropic` 或 `gemini`，按需从可信进程环境注入 `EVAL_MODEL_KEY`。非回环地址须用 HTTPS，程序不会读取 `.env`。更改目标后重启服务并刷新旧页面。

## Request limits · 发送限制

One request at a time per workbench, no redirects or automatic retries. Maximum 4096 prompt characters, 2048 optional system characters and 1–512 output tokens (default 256). Optional `temperature` ranges from 0 to 2 and `top_p` from above 0 to 1. Anthropic accepts only one of these, with `temperature` at most 1.

每个工作台同一时间只允许一次请求，不跟随重定向，不自动重试。用户提示词最多 4096 字符，系统提示词最多 2048 字符。输出上限 1–512 token，默认 256。可选 `temperature` 取 0–2，`top_p` 大于 0 且不超过 1。Anthropic 只能二选一，且温度最高为 1。

**Check permissions and budget before sending.** Only the current system text, user prompt and model settings go to the selected service. Studio keeps no Playground history. A provider can retain or forward requests and charge for timeouts. Check usage before resending. The local server has no user authentication. Keep it on loopback, outside container mode.

**发送前确认数据授权和预算。** 所选服务只接收本次系统提示词、用户提示词和模型请求配置。工作台不保存调试历史，模型服务可能留存、转发请求，超时也可能收费。重发前先核对用量。工作台无用户认证，仅限本机回环地址，容器模式不开放在线调试。

## Browser API · 浏览器接口

| `/api/playground` | Contract · 约定 |
| --- | --- |
| GET | `{enabled, model, protocol, host}`. When enabled, `X-Playground-Session` identifies this server start. 启用时，响应头标识本次启动。 |
| POST | Same-origin `application/json` with the session header and `{"prompt":"2 + 3","confirm":true}`. Optional fields are `system`, `max_tokens`, `temperature`, `top_p`. 同源请求须带回会话头并显式确认，不能指定模型、密钥或地址。 |
| Response · 响应 | `{text, usage}` on success or `{error}` on failure. Append `?lang=en` for English diagnostics. 成功返回文本与实测用量，错误提示默认中文。 |
