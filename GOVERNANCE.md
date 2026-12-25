# Project governance

Agent Eval Studio uses maintainer review. Anyone can propose a change, reproduce a failure, review a patch or challenge an evaluation result. See [Contributing](CONTRIBUTING.md) for the workflow and [Maintainers](MAINTAINERS.md) for responsibilities.

## How decisions are made

1. For a focused fix, show the behavior and its regression test in a pull request. For a new public API, dependency, trace format or scoring policy, start with a proposal and a small example.
2. Discuss the alternatives using the same traces. For a scoring change, show a valid run, a broken run and a run with missing evidence. State which old reports or integrations would be affected.
3. A maintainer reviews the evidence and records the decision and rationale on the issue or pull request. If a dispute remains, the repository owner makes the final project decision. A disagreement can be reopened with a counterexample or new compatibility evidence.

Keep core replay usable offline with the Python standard library. Isolate optional framework dependencies. Document changes to public behavior and migration steps in the [changelog](CHANGELOG.md). The [roadmap](ROADMAP.md) lists proposals under consideration.

Use the [conduct policy](CODE_OF_CONDUCT.md) for personal concerns and the [security policy](SECURITY.md) for vulnerabilities.

中文指引：小修复可以直接提 PR。改变评分、格式或依赖时，请先提供最小案例和兼容性说明。维护者记录决定，有新证据可以申请复议。
