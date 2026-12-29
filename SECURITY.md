# Security · 安全说明

## Private reports · 私下报告

**Keep vulnerability details out of Issues, Discussions, pull requests and CI logs.** Other people with repository access can read them.

1. In the repository’s **Security** tab, use **Report a vulnerability** if available. See [GitHub’s private reporting guide](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).
2. If the button is unavailable, contact [@charles-ycg](MAINTAINERS.md) through a verified private channel. If you need one, ask only “@charles-ycg, which private channel should I use for a security report?” in [Issues](https://github.com/charles-ycg/agent-eval-studio/issues). Keep the details, attachments and contact information private.
3. Send the affected version or revision, impact, setup and a minimal synthetic reproduction privately. Omit secrets and real traces.

在仓库的 **Security** 页面优先选 **Report a vulnerability**。看不到入口时，请通过已核实的私密渠道联系维护者。若需先确认渠道，在工单中只询问“@charles-ycg，请问安全问题应通过哪个私密渠道报告？”

请私下发送受影响版本、影响范围和最小合成复现，去掉密钥和真实轨迹。不要在工单、讨论、PR 或 CI 日志中披露细节。

## What leaves your machine · 数据外发

| Action | Data sent |
| --- | --- |
| Replay saved traces, run the built-in examples or inspect [event links](docs/lineage.md) | The built-in checks run locally. The browser sends imported inputs to the local workbench server. |
| Run [`model prepare --download`](docs/model-benchmarks.md) | Request the full pinned public file before taking a sample. Use `--source FILE` to read an existing local copy. |
| Run [`model run`](docs/model-evaluation.md#one-request) | The configured provider receives each rendered question and optional system instruction. Repeats and retries can cost extra. Raw output includes the selected dataset with answers, system text and predictions. |
| Send a [Playground request](docs/playground.md) | `serve --playground` enables single requests to the model configured at startup. Confirming sends the current system and user messages with the chosen settings. A timeout or closing the tab may still incur charges. |
| [Compare CLI models](docs/cli-compare.md) | Preview stays offline. `--execute` starts an external CLI with its own sign-in. Check the executable, permissions and data policy first. The cap counts CLI turns. A turn can involve several provider requests. |
| Call the SDK’s [`chat`](docs/providers.md) | The configured model endpoint receives the supplied text messages, including any system instruction and history. |
| Run [`record`](docs/models.md) in the CLI or SDK | Each turn sends the conversation so far, including previous replies, to the selected model. Each repeat starts a new conversation. The CLI writes replay data to standard output. |
| Run the [team API example](docs/team-api.md) | Each role sends a prompt with task text. The editor may receive the readers’ labels. All three configurations together can make up to six requests per task. Playing the built-in `team` example makes none. |
| Add `--judge` to `score` or `compare` | Each eligible judge check sends the title, rubric and **all normalized events** for that run to the configured HTTPS judge endpoint. This includes tool arguments and results. Baselines can also be judged. |

Verify the endpoint, data policy and budget first. Hosted calls may cost money. Model HTTP is allowed only on loopback, and a local server can still forward requests. Use a trusted process environment or secret manager for keys. Keep keys out of URLs, source files, traces and logs. Studio does not load `.env` files. [The example](.env.example) lists the variable names. Only run trusted adapters and callbacks. Their code controls its own network and tool access.

浏览内置题库和预览 CLI 对比计划无需联网。`model prepare --download` 会先下载完整的公开文件再抽样。用 `--source FILE` 可从本机读取。`model run` 发送按题目生成的输入和可选系统指令，原始输出含所选题集、答案和模型回复。可用 `--ask-key` 在终端隐藏输入密钥。CLI 对比加 `--execute` 才会启用外部程序，沿用其登录配置。调用上限按 CLI 轮次计算，实际请求可能更多。

仅在可信宿主机上用 `serve --playground` 启用逐次确认的在线调试。发送时会把本次系统指令、用户输入和参数交给已配置的模型。超时、关闭页面或停止等待后，服务仍可能计费。

内置 `team` 示例离线回放。另行运行团队 API 采集时，题目和读者建议会发送给模型，每题三组共计最多 6 次请求。`chat` 发送传入的消息，`record` 逐轮发送对话历史，命令行会将采集结果输出到终端或重定向文件。`--judge` 会另行发送标题、评分标准和该次运行的全部规范化事件，可能包括基线、工具入参和回执。本机服务也可能转发请求。调用前核对地址、费用和数据授权，密钥通过进程环境或密钥管理器注入。

## Trace data · 轨迹数据

[Build a synthetic trace](examples/safe-trace.md) that keeps call IDs consistent across requests, receipts and checks. The example uses invented data. Before sharing, inspect the fields and replay the copy to verify it still catches mistakes.

[用合成轨迹复现串单](examples/safe-trace.md)。样例演示如何替换原始编号、舍弃自由文本并保留关联。分享前逐字段检查，再回放副本确认原问题仍能复现。

Use synthetic examples in shared threads. Before importing data, inspect nested tool arguments, free-text results, URLs, prompts, checks and metadata. The [message converter](agent_eval/messages.py) omits system and developer messages but retains tool arguments and results. Replace each distinct private ID consistently across requests, receipts and expectations. Replacing every ID with one placeholder can hide a mismatched receipt. Replay the edited copy to verify the evidence.

The full report, input JSON, screenshots and `--summary` output can expose private information. For totals, use **Export JSON → Counts only** or pipe a scored JSON report to the [aggregate exporter](docs/sharing.md). Small counts can reveal individual outcomes.

```sh
python3 -B -m agent_eval score --example handoff | python3 -B -m agent_eval.sharing
```

请在导入前清理工具入参、回执、提示词、链接、检查项和元数据。同一编号在请求、回执和预期值中要一致替换，不同编号要保持可区分，避免掩盖串单。复跑后再核对证据。完整报告、截图和 `--summary` 均可能包含敏感信息。只需统计时选「导出 JSON → 仅汇总数字」，小样本仍可能暴露单条结论。

## Local storage · 本地存储

The workbench has no user authentication. The Playground session header distinguishes server restarts. Any local client with access to the service can read it and initiate model calls when enabled. Stop the server after use. Keep it on a trusted host and use the printed loopback URL. An input opened by `serve` stays available to local clients while the server runs. Full saves persist the entire input, including fields unused by scoring. A subset retains the selected cases from every configuration. Task reports and datasets share an unencrypted SQLite file at `~/.agent-eval-studio/studio.sqlite3` by default. Deleting a task leaves its dataset intact.

Use `--db` to separate projects or `--db :memory:` for temporary history. This leaves input files and downloaded exports untouched. [Compose](docs/container.md) publishes on host loopback and retains a volume. Keep untrusted containers off its network. Leave `AGENT_EVAL_CONTAINER` unset on the host.

工作台无用户认证，仅限可信本机。在线调试的会话头用于区分服务重启。能访问本地服务的客户端均能获取该值，启用调试后可发起模型请求。使用后请及时停止服务。`serve` 打开的文件在服务运行期间可供本机客户端读取。完整保存会把所有输入字段写入明文数据库。单独保存勾选的用例时，会保留这些用例在每个版本里的测试记录。任务报告同样明文存储。删除任务仍保留数据集。`--db :memory:` 退出后不保留历史，源文件和下载的导出文件仍在。容器请使用独立可信网络，宿主只绑定回环地址。

[Prompt versions](docs/prompt-library.md) are plain text in browser storage for this origin, including the port. Reusing the same host and port can expose them to the next service. Clear them separately from SQLite, even with `--db :memory:`. [Review drafts](docs/annotation.md) live in the page until exported. Keep exported labels, notes, model outputs and clipboard contents private. Inspect generated SVG or code as untrusted text.

[提示词版本](docs/prompt-library.md)明文保存在当前来源的浏览器存储中，后续复用相同协议、主机和端口的服务也可能读取。即使用 `--db :memory:` 也要单独清理。[人工标注](docs/annotation.md)草稿保存在当前页面内存，刷新前请导出。妥善保管导出的标签、备注、模型回复和剪贴板内容。模型生成的 SVG 或代码请先按不可信文本检查。
