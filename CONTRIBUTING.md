# Contributing · 参与贡献

[Issues](https://github.com/charles-ycg/agent-eval-studio/issues) · [Discussions](https://github.com/charles-ycg/agent-eval-studio/discussions) · [SDK and traces](docs/format.en.md) · [Metrics](docs/metrics.en.md) · [使用手册](项目总览.md) · [Maintainer](MAINTAINERS.md)

English and Chinese are welcome. A reproducible counterexample, a documentation correction or a review helps even without code. Use synthetic data and follow the [code of conduct](CODE_OF_CONDUCT.md). Keep vulnerability details out of shared threads and follow the [security policy](SECURITY.md).

欢迎用中文或英文参与。初次贡献可先运行下方已完成的乱序回执测试，再挑选当前开放的任务。报告误判时请附最小合成输入、运行步骤、预期结论和证据编号。安全问题请先[确认私密渠道](SECURITY.md)。

## First contribution

Start with the [open good first issues](https://github.com/charles-ycg/agent-eval-studio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or propose a focused change based on the [roadmap](ROADMAP.md).

**Completed example:** [Issue #1](https://github.com/charles-ycg/agent-eval-studio/issues/1) asked what happens when the **last** pickup receipt carries the wrong return ID. [PR #12](https://github.com/charles-ycg/agent-eval-studio/pull/12) added the regression test and is merged. You can still reproduce the exercise offline from the source root with Python 3.10+ and the standard library.

```sh
python3 -B -m agent_eval score --example handoff --lang en --summary
python3 -B -m unittest tests.test_handoff -v
```

Look for `binding (fail) #2 #4` on `HO-01`. In `HO-02`, the two receipts arrive in reverse order but both match. Start from that passing case.

```python
from agent_eval import load_example, report

cases = load_example("handoff", lang="en")["candidate"]
case = next(c for c in cases if c["id"] == "HO-02")
receipt = case["events"][4]["data"]
# Make one change here, then rerun from a fresh load for each row.
run = report([case])["rows"][0]["candidate"]
check = next(c for c in run["checks"] if c["id"] == "binding")
print(run["status"], check["evidence"])
```

| Change to event #5 / 最后一张回执 | Case status / 用例结论 | `binding` evidence / 证据 |
| --- | --- | --- |
| Keep the original / 保持原样 | `pass` | `[2, 3, 4, 5]` |
| `receipt["order_id"] = "R-42"` | `fail` | `[2, 5]` |
| `del receipt["order_id"]` | `unknown` | `[5]` |

Read the merged regression test in [tests/test_handoff.py](tests/test_handoff.py) for a worked example. Do not resubmit it. Choose an open issue or propose a focused counterexample with independent expected results.

在源码根目录运行上面的命令。每次重新加载 `HO-02`，只修改第 5 个事件的退货单号。请求和回执仍能按调用编号关联，但错单应判失败，缺字段应判证据不足。该测试已合并，无需重复提交；请从[开放的新手任务](https://github.com/charles-ycg/agent-eval-studio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)选择贡献方向。

## Feedback and labels

Search Issues first. For usage help, try Discussions. If working from a source archive, use the linked templates to prepare a local report.

| Topic | What to include | Suggested label |
| --- | --- | --- |
| [Unexpected result](.github/ISSUE_TEMPLATE/bug_report.md) | Expected and actual verdicts, configuration pair, case, check and event numbers | `bug` |
| [New check or adapter](.github/ISSUE_TEMPLATE/feature_request.md) | A small example and the compatibility impact | `enhancement` |
| [Usage question](.github/ISSUE_TEMPLATE/question.md) | A command or workbench action and what you tried | `question` |
| Documentation correction | Page, section and the command you verified | `documentation` |

## Offline checks · 离线验证

Pick the checks that match your change. These commands use local fixtures, mock responses and loopback servers. No model or API key is required.

```sh
python3 -B -m unittest tests.test_lineage tests.test_value tests.test_models tests.test_record tests.test_judge -v
python3 -B -m agent_eval score examples/messages.json --summary --gate
python3 -B -m agent_eval analyze --example team --baseline single --candidate parallel --lang en
python3 -B -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04 --lang en
python3 -B -m agent_eval score integrations/autogen/sample.json --lang en --summary
python3 -B -m agent_eval score integrations/crewai/sample.json --lang en --summary
```

| Fixture / 样例 | Expected result / 预期结果 |
| --- | --- |
| [Messages](examples/messages.json) | `CHAT-01` passes, exit 0 / 门禁通过 |
| [Team](docs/value.md) | Both pass 2/12. Parallel gains one and loses one / 单体和并行各通过 2 题，修复和退化各 1 题 |
| [Order](integrations/swarm/order.md) | Four fixes and three regressions / 修复 4 题，退化 3 题 |
| [AutoGen](integrations/autogen/README.md) | `AG-01` shows `cohort (fail) #4` / 交接给了错误组别 |
| [CrewAI](integrations/crewai/README.md) | `CR-01` shows `handoff (fail) #2 #4` / 交接的研究记录有误 |

For `score` or `compare`, adding `--gate` returns 1 on a blocked gate. Invalid inputs return 2. To rerun the [interleaving](benchmarks/interleaving/README.md) and [tool handoff](benchmarks/tool_handoff/README.en.md) comparisons offline, use `python3 -B -m benchmarks.interleaving.run` and `python3 -B -m benchmarks.tool_handoff.run`. The latter reads saved external scores.

以上命令只回放样本或使用模拟响应和本机服务。测试新模型协议时沿用[本机测试](tests/test_models.py)，避免调用付费接口。使用 `score` 或 `compare` 时，加 `--gate` 后门禁拦截返回 1，输入错误返回 2。

## Workbench · 工作台

The UI tests need Node.js 24+. The workbench itself runs with Python.

```sh
node --test tests/workbench.test.cjs tests/replay.test.cjs
python3 -B -m agent_eval serve --db :memory: --lang en
```

Open [Evaluations](http://127.0.0.1:8765/?view=evaluations&lang=en) or select a [built-in replay](docs/workbench.md) under **Examples**. Try keyboard and pointer input in both languages. Switching languages reloads the page. Save edits first. Temporary history disappears on exit.

| Action / 操作 | Expected result / 预期结果 |
| --- | --- |
| **Single vs. team** → `single` → `parallel` | `CODE-2` fixed, `NOTE-1` regressed / 修复和退化各一题 |
| **Parallel pickups** → `HO-01` → **Collaboration replay** | Follow #2 → #4 and inspect the return IDs / 跟随关联核对两张不同退货单 |
| **Parallel pickups** → `HO-03` | Receipt #5 has no call ID / 第 5 个事件缺调用编号，不能按邻近顺序补连 |
| **Swarm replay** → `SWARM-07` → `SWARM-08` → **⇄** | `SW-06` changes from fixed to regressed. The original export stays unchanged / 互换后修复变退化，原报告不变 |
| **Routing regression** → `ORDER-03` → `ORDER-04` → **Matrix** | Four fixes and three refund regressions / 4 题修复，3 题退款用例退化 |

前端测试需要 Node.js 24+。工作台启动后可从[评测中心](http://127.0.0.1:8765/?view=evaluations)选择评测对象，或在「打开示例」中选择[内置实验](docs/workbench.md)。请用键盘和鼠标分别复测改动，中英文切换前先保存，内存数据库退出后清空。

## Full verification · 完整验收

From the source root, use a fresh Python 3.13 environment and Node.js 24+. These POSIX shell commands install the project, test tools and [documentation dependencies](docs/site.md). Reinstall the project after source changes so the installed CLI matches the checkout.

```sh
python3 -m venv .venv/dev
. .venv/dev/bin/activate
python -m pip install '.[test]' coverage==7.13.4 ruff==0.17.8
python -m pip install -r docs/requirements-site.txt
python -m ruff format --check scripts
python scripts/quality.py
```

Review the [tests](tests/) and inspect the output for skips. Some [hook tests](tests/test_pre_push.py) require Git and Gitleaks. [Quality checks](scripts/quality.py) exercise the Python suite, UI, pytest gate and installed CLI outside the checkout. See `reports/quality/` for coverage and JUnit results. The [workflow](.github/workflows/test.yml) also defines [Compose](docs/container.md), dependency audit and [package verification](docs/distribution.md) jobs. Optional frameworks and local model weights have separate setup instructions.

完整验收请使用独立环境，修改源码后重新安装本地包。文档依赖用于检查生成页面和站内链接。核对跳过项和 `reports/quality/` 中的覆盖率及 JUnit 结果。容器、依赖审计与构建验证另行运行。

## Pull requests · 提交改动

Start a focused branch from `main` in a permitted fork or checkout. Fill out the [pull request template](.github/PULL_REQUEST_TEMPLATE.md) with the commands you ran, observed results and skipped checks. See [governance](GOVERNANCE.md) for proposals that change public behavior.

- **Scoring and traces** — Show passing, failing and incomplete evidence. Distinguish [recorded links](docs/lineage.md) from claims about the cause of a failure.
- **Adapters and model calls** — Supply synthetic replay inputs, verify what leaves the process and keep optional SDKs separate.
- **UI and docs** — Give steps in both languages where relevant. Check the affected links and keyboard interaction.

Check fixtures, tool arguments, results, logs and screenshots for private data. The [optional local pre-push check](docs/prepush.md) can help find secrets. It runs only where installed. Review the patch yourself before sharing it.

请在有权限的分支或派生仓库中提交小范围改动。说明对照方向、实测步骤和未运行的检查，并复核截图、工具入参、回执与日志中是否含有敏感信息。
