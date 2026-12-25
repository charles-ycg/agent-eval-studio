# Security · 安全说明

## Private reports · 私下报告

If available, use **Security → Report a vulnerability** on the repository. Otherwise, use a private contact published by a maintainer. If neither is available, request a private reporting channel without disclosing the vulnerability. Include the version, impact and a minimal synthetic reproduction in the private report.

若仓库已开通私密报告，请使用 **Security → Report a vulnerability**。否则请通过维护者公开列出的私密联系方式报告。如无可用渠道，请先询问私密报告方式，避免在公开讨论中披露漏洞。私下提供版本、影响范围及最小合成复现用例。

## Trace data · 轨迹数据

Traces and reports may contain prompts, tool arguments, personal data and credentials. Keep them local, redact sensitive values before sharing and use synthetic data for public issues. Treat adapters as executable code and run only trusted ones.

The built-in rule checks run locally. Explicitly enabling the remote judge in the CLI can send the case title, rubric and all recorded events to the configured endpoint. Review the destination and data first. Custom adapters and judges control their own network access.

轨迹和报告可能包含提示词、工具参数、个人信息和凭证。请保存在本地，分享前脱敏，公开问题仅使用合成数据。适配器会执行代码，请只运行可信实现。

内置规则在本地执行。在命令行显式启用远程裁判后，相关用例的标题、评分标准和全部事件可能发送至配置的服务。请先核对目标地址和数据内容。自定义适配器和裁判的网络行为由各自实现决定。

## Local storage · 本地存储

Explicit saves write complete input snapshots and task reports to an unencrypted SQLite file, by default `~/.agent-eval-studio/studio.sqlite3`. Deleting a task leaves the dataset in place. Use `--db` to isolate runs. The local service has no user authentication. Keep the host endpoint on loopback. In Compose only, the process listens on container interfaces. Keep untrusted workloads off that network and do not publish the service beyond loopback.

导入前先脱敏。保存时会写入完整输入，包括评分未使用的原始字段。任务和历史报告保存在同一明文 SQLite 文件中。删除任务不会删除数据集。不同项目可使用 `--db` 指定独立文件。只做临时验证时可使用 `--db :memory:`，退出后不保留历史。默认仅监听本机，不提供用户认证。容器内监听容器网卡，宿主只绑定回环地址，请勿让不受信任的进程加入容器网络。可选框架示例使用公开依赖和合成数据，模型权重请按清单校验后再加载。
