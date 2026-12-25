# Project governance · 项目治理

Anyone can propose a change, reproduce a failure, review a patch or challenge a verdict. [@charles-ycg](MAINTAINERS.md) is responsible for merge, release and access decisions. [Contributing](CONTRIBUTING.md) explains how to reproduce results and submit changes.

## How decisions are made

1. For a focused fix, open a pull request with a regression test. For a public API, dependency, network call, trace format or scoring change, start with a [proposal](.github/ISSUE_TEMPLATE/feature_request.md) in [Issues](https://github.com/charles-ycg/agent-eval-studio/issues). Use [Discussions](https://github.com/charles-ycg/agent-eval-studio/discussions) to explore open questions.
2. Compare alternatives on the same synthetic traces. For scoring, show a correct run, a broken run and one with missing evidence. Include the verdict, evidence numbers and gate outcome before and after the change. Identify affected integrations, saved reports and migration steps.
3. The maintainer records the decision and rationale on the issue or pull request. The owner resolves remaining disagreements. Reopen a decision with a counterexample or new compatibility evidence.

Keep replay offline with the Python standard library. Isolate optional dependencies. Explain what leaves the machine and how users opt in before adding a service call. Document public behavior and migration steps in the [changelog](CHANGELOG.md). [Roadmap](ROADMAP.md) proposals carry no delivery date. A successful build produces [artifacts](docs/distribution.md). Publishing them requires a separate release decision.

For sensitive concerns, follow the [code of conduct](CODE_OF_CONDUCT.md) or [security policy](SECURITY.md).

小修复可以带回归测试直接提 PR。评分、接口、格式、依赖或网络行为变更请先提议。用同一组合成轨迹对比改动前后的结论、证据和门禁，说明兼容性、外发数据及迁移方法。维护者记录决策，仓库所有者处理分歧，有新证据可以复议。构建成功后仍需单独决定是否发布。
