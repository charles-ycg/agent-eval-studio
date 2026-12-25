# Roadmap · 路线图

**0.5.0** includes [seven offline examples](docs/demo.md), [single-agent and team comparisons](docs/value.md), [event links](docs/lineage.md) and opt-in [model capture](docs/models.md). See the [changelog](CHANGELOG.md) for changes by version.

## Work to pick up

Check [Issues](https://github.com/charles-ycg/agent-eval-studio/issues) for current status before starting. Only the first item below has a linked task. The other ideas are proposals for discussion.

| Task | How to verify it |
| --- | --- |
| [#1 · Test the last out-of-order pickup receipt](https://github.com/charles-ycg/agent-eval-studio/issues/1) | Change only the final receipt’s return ID in a copy of `HO-02`. Check the original, wrong and missing values. The [first contribution guide](CONTRIBUTING.md#first-contribution) lists the three outcomes. |
| Extend the [interleaving experiment](benchmarks/interleaving/README.md) to three calls | Issue all three requests first. Accept all six receipt orders. Swap two ticket IDs and check the mismatched event numbers. Remove an ID in a separate run and verify the missing evidence. |
| Extend the [OpenTelemetry recipe](integrations/opentelemetry/README.md) to saved spans | Provide a small synthetic export and conversion. Preserve call IDs, show how an incomplete capture is handled and reproduce one end-to-end verdict offline. |

To suggest a different priority, describe the decision you cannot make today and include a small example in a [feature proposal](.github/ISSUE_TEMPLATE/feature_request.md).

新贡献者可从 #1 的乱序回执测试开始。三路并发和 Span 文件导入均为讨论方向，尚未排期。请先核对已有 Issues，再用合成数据给出可离线复核的预期结果。
