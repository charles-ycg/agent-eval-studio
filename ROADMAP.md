# Roadmap · 路线图

[Download 0.6.0](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) · [Changelog](CHANGELOG.md)

## Help us reproduce the results

- Try [120 tasks with LangGraph and CrewAI](benchmarks/field/README.md). Can you reproduce the counts? Include the revision, command, runtime versions and the first unexpected case ID. A clear installation failure is useful too.
- [Share your results or questions in #23](https://github.com/charles-ycg/agent-eval-studio/issues/23). Say whether you used the saved replies or ran the agents again.

[Open issues](https://github.com/charles-ycg/agent-eval-studio/issues) · [Suggest a feature](.github/ISSUE_TEMPLATE/feature_request.md) · [Your first contribution](CONTRIBUTING.md#first-contribution)

欢迎[复核真实实验](benchmarks/field/README.md#中文)。如果某一步跑不通，或者你算出的结果不同，请附上版本、命令和第一个有差异的题号。请去掉密钥、私人路径和真实用户数据。

## Completed · 已完成

- [#14](https://github.com/charles-ycg/agent-eval-studio/issues/14) · [PR #24](https://github.com/charles-ycg/agent-eval-studio/pull/24). [Replay saved OpenTelemetry votes](integrations/opentelemetry/README.md#replay-saved-synthetic-spans). 用保存的示例检查每一票是否记对了人。
- [#13](https://github.com/charles-ycg/agent-eval-studio/issues/13) · [PR #17](https://github.com/charles-ycg/agent-eval-studio/pull/17). All six receipt orders for three concurrent requests. 三个请求的回执有六种返回顺序，每种都检查了正常、单号错配和编号缺失。
- [#1](https://github.com/charles-ycg/agent-eval-studio/issues/1) · [PR #12](https://github.com/charles-ycg/agent-eval-studio/pull/12). A check for the last receipt to arrive. 最后一张回执写错单号和缺少单号，分别判为失败和证据不足。
