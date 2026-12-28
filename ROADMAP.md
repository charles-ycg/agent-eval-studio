# Roadmap · 路线图

**0.5.1** includes [seven offline examples](docs/demo.md), [single-agent and team comparisons](docs/value.md), [event links](docs/lineage.md) and opt-in [model capture](docs/models.md). See the [changelog](CHANGELOG.md) for changes by version.

## Work to pick up

Check [open good first issues](https://github.com/charles-ycg/agent-eval-studio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) for current status before starting. The two proposed tasks below are available for discussion; check for existing work before claiming one.

| Task | How to verify it |
| --- | --- |
| Extend the [interleaving experiment](benchmarks/interleaving/README.md) to three calls | Issue all three requests first. Accept all six receipt orders. Swap two ticket IDs and check the mismatched event numbers. Remove an ID in a separate run and verify the missing evidence. |
| Extend the [OpenTelemetry recipe](integrations/opentelemetry/README.md) to saved spans | Provide a small synthetic export and conversion. Preserve call IDs, show how an incomplete capture is handled and reproduce one end-to-end verdict offline. |

To suggest a different priority, describe the decision you cannot make today and include a small example in a [feature proposal](.github/ISSUE_TEMPLATE/feature_request.md).

新贡献者可先运行[已完成的乱序回执练习](CONTRIBUTING.md#first-contribution)，再从开放的任务挑选贡献方向。请先核对已有 Issues，再用合成数据给出可离线复核的预期结果。

## Completed · 已完成

- [Issue #1](https://github.com/charles-ycg/agent-eval-studio/issues/1) — final out-of-order pickup receipt regression, merged in [PR #12](https://github.com/charles-ycg/agent-eval-studio/pull/12). 乱序取件回执回归测试已合并。
