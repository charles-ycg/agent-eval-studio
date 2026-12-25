# Contributing · 参与贡献

[SDK and trace format](docs/format.en.md) · [Metrics](docs/metrics.en.md) · [CI](.github/workflows/test.yml) · [使用手册](项目总览.md)

English and Chinese are welcome. A reproducible report or review is useful even without a code change. Follow the [code of conduct](CODE_OF_CONDUCT.md).

中文指引：可从复现误判、补回归测试或完善示例开始。请提供最小合成数据、运行步骤、预期结论和证据编号。安全问题请[私下报告](SECURITY.md)。

## First contribution

Try a regression test for a mismatched **last** receipt in [the pickup tests](tests/test_handoff.py). Run from a source checkout with Python 3.10+. No API key, model or external framework is needed.

```sh
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m unittest tests.test_handoff -v
```

1. Start with the candidate for `HO-02` from `load_example("handoff", lang="en")`. Confirm it passes with receipts in reverse order.
2. In a fresh copy, set `case["events"][4]["data"]["order_id"]` to `"R-42"`. Keep the call ID unchanged. Run `report([case])`. The `binding` check should fail with evidence `[2, 5]`. Event numbers start at 1.
3. In another clean copy, remove that same field. Expect `unknown` with evidence `[5]`. Add both assertions to the test suite and rerun the commands above. Keep the built-in demo unchanged.

Check for overlapping work before starting. If that case is covered, pick another small task from the [roadmap](ROADMAP.md).

## Feedback and labels

When the repository issue tracker is available, search for an existing report, then use the matching template. If it is unavailable, include the same information with a proposed patch or share it through a public contact the [maintainer](MAINTAINERS.md) provides. Keep vulnerabilities and personal concerns private.

| Feedback | Suggested triage label |
| --- | --- |
| [Unexpected result](.github/ISSUE_TEMPLATE/bug_report.md) | `bug` |
| [New behavior or adapter](.github/ISSUE_TEMPLATE/feature_request.md) | `enhancement` |
| [Usage or interpretation question](.github/ISSUE_TEMPLATE/question.md) | `question` |
| Documentation correction | `documentation` |

Maintainers can use `good first issue` for a small task with a reproducible check and `help wanted` for work open to volunteers. Labels are optional. If they are unavailable, describe the topic in the title.

## Offline checks · 离线验证

Run the relevant checks from the repository root with Python 3.10+ and the standard library.

```sh
python3 -m unittest discover -s tests -v
python3 -m agent_eval score examples/messages.json --summary --gate
python3 -m agent_eval score --summary
python3 -m agent_eval compare agent_eval/swarm.json --summary
python3 -m agent_eval compare agent_eval/order.json --summary
python3 -m agent_eval score --example handoff --lang en --summary
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04 --lang en
python3 -m agent_eval score integrations/openai_agents/sample.json --summary --gate
python3 -B -m benchmarks.tool_handoff.run
python3 -B -m benchmarks.interleaving.run
```

| 样例 / Fixture | 预期结果 / Expected result |
| --- | --- |
| [messages.json](examples/messages.json) | 门禁通过，退出码 0 / Gate passes, exit code 0 |
| [demo.json](agent_eval/demo.json) | 两条退化、一条修复 / Two regressions and one fix. `QA-01` shows `environment (fail) #2` |
| [swarm.json](agent_eval/swarm.json) | 8 组配置，每组 8 题 / Eight configurations of eight tasks. `SWARM-08` passes 7/8 |
| [handoff](agent_eval/handoff.py) | `HO-01` 的 11 项检查只有 1 项失败，90.91 分 / One of 11 checks fails. Look for `binding (fail) #2 #4` in the per-case summary |
| [order](agent_eval/order.json) | `ORDER-03 → ORDER-04` 修复 4 题，退化 3 题 / Check `paired.fixed == 4` and `paired.regressed == 3` |
| [OpenAI Agents SDK](integrations/openai_agents/README.md) | 回放已存交接，全部通过 / Replay the saved handoff. All checks pass |

[工单交接](benchmarks/tool_handoff/README.md)重算 12 条样例的本项目评分，读取已存的外部评分。[并发回执](benchmarks/interleaving/README.md)用 648 条轨迹对照配对方式。两条命令均可离线运行。

The [tool handoff comparison](benchmarks/tool_handoff/README.en.md) rescores 12 fixtures locally and reads saved external results. The [interleaving benchmark](benchmarks/interleaving/README.md) checks 648 traces. Both commands run offline.

## Workbench · 工作台

```sh
node --test tests/workbench.test.cjs
python3 -m agent_eval serve --db :memory: --lang en
```

前端回归测试使用 Node 24+ 内置测试工具，工作台本身无需 Node。无已完成任务时默认打开[并行取件](http://127.0.0.1:8765/?example=handoff)。点 **打开示例** 可选六组任务。用键盘和鼠标各走一遍改动流程，切换语言前先保存。

The frontend tests use the built-in Node 24+ test runner. The workbench itself runs without Node. Open [Parallel pickups](http://127.0.0.1:8765/?example=handoff&lang=en) or select one of six **Examples**. Test keyboard and pointer input. Switching languages reloads the page. Check English UI labels, pickup data and live local rule explanations. Imported text, other fixture content, saved reports and validation errors keep their original language.

| 操作 / Action | 预期结果 / Expected result |
| --- | --- |
| **并行取件 → 分组分析 → Dispatcher** | 定位角色检查项 / **Breakdown → Dispatcher** opens `HO-01` at `binding` |
| **协作示例 → QA-01 → 候选版 `#2`** | 焦点落在候选版的错误委派上 / Focus moves to the candidate’s incorrect handoff |
| **Swarm 回放 → SWARM-07 → SWARM-08** | `SW-06` 是唯一修复 / Only `SW-06` is fixed |
| **⇄ → 导出 JSON → 原报告（含完整轨迹）** | `SW-06` 显示退化。原始门禁、导出的报告不变 / `SW-06` regresses in the reverse view. The original gate and export stay unchanged |
| **路由退化回放 → ORDER-03 → ORDER-04** | 4 条修复，3 条退化 / Four fixes and three regressions |
| **退化 → 实验矩阵 → RT-03** | 显示 3 条退款用例，点击后回到逐例排查，100 → 40 分 / Three refund cases remain. Select one to inspect both answers |
| **当前组的证据 #2 → 双轨对照** | 第 2 步是物流交接，未命中预期退款工具 / The model chose shipping for a refund |
| **搜索 RT-16 → 清除筛选** | 空结果后恢复 16 题，配置不变 / Clearing the empty result restores all 16 cases in the same pair |
| **运行预约脚本 → RETRY-03** | 末组通过，原始门禁未通过 / The last configuration passes. Two candidates fail their gates |

## Packaging · 构建与安装

可选依赖用于 pytest 和打包。分发前在源码目录外验证安装后的命令行。

Use a virtual environment for pytest and packaging. Verify the installed CLI outside the source tree.

```sh
python3 -m venv .venv/dev
.venv/dev/bin/python -m pip install '.[test]'
.venv/dev/bin/python -m pytest examples/pytest_gate.py --junitxml=results.xml
.venv/dev/bin/python -m pip wheel . --no-deps -w dist
cli="$PWD/.venv/dev/bin/agent-eval"
(
  cd "${TMPDIR:-/tmp}" || exit 2
  "$cli" score --summary
  status=0
  "$cli" score --example handoff --lang en --summary --gate || status=$?
  test "$status" -eq 1
)
```

## Full verification · 完整验收

Use a fresh Python 3.13 environment at the source root with Node.js 24 or later. The runtime itself needs neither Node nor any of the following tools.

```sh
python -m pip install '.[test]' coverage==7.13.4 ruff==0.17.8
python scripts/quality.py
```

The [CI checks](.github/workflows/test.yml) run the Python and UI suites, Ruff checks, a pytest gate and smoke tests outside the checkout. See `reports/quality/` for branch coverage and JUnit results. [Build release files](docs/distribution.md) separately from a clean source tree.

The workflow also starts [Compose](docs/container.md) and runs [uv audit](https://docs.astral.sh/uv/reference/cli/#uv-audit) with uv 0.13.5 against the public Python package index. The audit covers dependencies declared by `pyproject.toml`, including the test extra. The separate framework examples and container image need their own review. Reproduce the audit in a disposable checkout since uv can write a lockfile.

## Pull requests · 提交改动

Fork the repository when available, create a branch from its default branch and keep the patch focused. Fill out the [pull request template](.github/PULL_REQUEST_TEMPLATE.md) with the commands you ran and any checks you skipped. For public API or scoring policy changes, see [how decisions are made](GOVERNANCE.md).

| 范围 / Area | 请提供 / Include |
| --- | --- |
| 评分 / Scoring | 通过、失败、证据不足的测试 / Tests for pass, fail and unknown |
| 适配器 / Adapters | 可离线重放的请求与回执 / Offline fixtures for requests and matching results |
| 数据格式 / Format | 旧输入的兼容性和迁移示例 / Compatibility notes and a migration example |
| 界面 / UI | 复现步骤及变化前后的结果 / Steps to reproduce and the expected change |

分享前检查输入、截图和报告。安全问题请[私下报告](SECURITY.md)。

Review fixtures, screenshots and reports for sensitive data. Report security issues [privately](SECURITY.md).
