# Install and run · 安装与排错

[English](../README.md) · [中文](../README_CN.md) · [CLI / SDK / HTTP](reference.md) · [Containers](container.md)

## First case · 运行首例

For [direct model evaluation](model-evaluation.md), use a checkout containing `agent_eval/model_cli.py` or a wheel built from that checkout. The published v0.5.0 wheel supports the agent examples below.

使用[基模评测](model-evaluation.md)请确认源码包含 `agent_eval/model_cli.py`，或从这份源码构建安装包。下方 Agent 示例也适用于已发布的 v0.5.0。

Clone the [repository](https://github.com/charles-ycg/agent-eval-studio) or unpack its source archive. Enter the directory containing `pyproject.toml`. Python 3.10+ is sufficient. On Windows replace `python3` with `py -3`. The tests below work offline.

克隆[仓库](https://github.com/charles-ycg/agent-eval-studio)或解压源码包，进入包含 `pyproject.toml` 的源码根目录。第一条命令验证能通过的任务，第二条验证能定位错误的任务。Windows 可用 `py -3` 代替 `python3`。

```sh
python3 -m agent_eval score examples/messages.json --summary --gate
python3 -m agent_eval score --example handoff --summary --lang en
python3 -m agent_eval serve --db :memory: --lang en
```

Expect `CHAT-01` to pass. For `HO-01` the command prints `binding (fail) #2 #4`. Find [the same case](http://127.0.0.1:8765/?example=handoff&lang=en), inspect the request and receipt, then compare `HO-02`. Its requests also finish out of order, with the right identifiers. Stop the server with Ctrl+C.

中文界面可省去 `--lang en`。进入[取件实验](http://127.0.0.1:8765/?example=handoff)，选择 `HO-01` 的第 4 步，对比两组退货单号。`HO-02` 也逆序返回，但请求和回执关联正确。按 Ctrl+C 停止。

## Install the CLI · 安装命令行

For the SDK and CLI outside the source tree, install from your local checkout. Building from source may download build tools. The wheel has no runtime dependencies.

**Install source:** The PyPI name `agent-eval-studio` currently points to a different distribution. To install this project, use this checkout or a wheel from the [v0.5.0 GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.5.0). Do not use the unqualified `pip install agent-eval-studio` command.

**安装来源：** PyPI 同名包目前为另一个项目。请从本仓库源码安装，或下载上述 GitHub v0.5.0 Release 的 wheel，不要直接执行 `pip install agent-eval-studio`。

要在任意目录使用 SDK 与命令行，选用当前源码或已取得的本地 wheel。示例使用 macOS 与 Linux 路径，Windows 对应 `.venv\Scripts\python.exe`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m agent_eval score --example handoff --summary
```

For an offline install, place the wheel under `dist/` and run these commands from the project root instead of installing from source.

离线安装时把 wheel 放入项目的 `dist/` 目录，在项目根目录运行以下命令。启动中文工作台时可省去 `--lang en`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./dist/agent_eval_studio-0.5.0-py3-none-any.whl
.venv/bin/agent-eval serve --port 8765 --lang en
```

## Save a run · 保存一次评测

1. Open **Examples** and choose **Parallel pickups**. Use **Import JSON** for your own [input](format.en.md).
2. Choose **Save dataset** and give this revision a name. Start a task from **Datasets**.
3. Open the finished report in **History**. A completed task can still fail its checks. Inspect **Breakdown**, the matrix and the events behind each failed rule.
4. [Export counts only](sharing.md#share-counts-only) for a compact summary. A full report contains raw traces. To rerun, choose **Export JSON → Replay input**, then **Import JSON**.

从「打开示例」选择「并行取件」，也可导入[自己的记录](format.md)。保存数据集后从「数据集」发起任务，在「任务历史」查看结果。完成表示任务已执行，是否达标看门禁。重评时选择「导出 JSON → 可重评的输入」，再选择「导入 JSON」。分享统计可选「仅汇总数字」。`--db :memory:` 关闭即清空，需保留记录时省去此参数。

## Compare two saved runs · 跨任务对比

Save two revisions of the same evaluation and finish a run for each. In **History → Compare runs**, pick one variant per run. Start with the earlier **Reference**. The workbench compares the saved decisions without a model call or a new history entry. Check **Regressed** and **Fixed**, even if the pass rate stayed flat.

同一套题的两版输入分别保存并评测后，打开 **任务历史 → 任务对比**。把旧版设为对照组，新版设为当前组，各选一个配置。工作台沿用原判定，不请求模型、不新增记录。即使通过率没变，也要分别检查「退化」和「修复」。

[Matching rules and HTTP request](reference.md#compare-saved-runs) · [可比条件和接口示例](reference.md#compare-saved-runs)

## FAQ · 常见问题

| Symptom · 现象 | Next step · 处理 |
| --- | --- |
| `No module named agent_eval` | Run from the source root or install with that interpreter. 回到源码根目录，核对 Python 环境。 |
| Port busy or database locked · 端口或数据库占用 | Use `python3 -m agent_eval serve --port 0 --db :memory:` and open the printed URL. Use a separate file per persistent process. |
| `404` on a local URL · 本地链接打不开 | Use the printed `127.0.0.1` URL, including its port. Do not substitute a hostname or forward the port. 使用输出的原始地址。 |
| Exit code `1` · 门禁未通过 | Inspect failed or unknown checks. The pickup example deliberately includes broken cases. 逐项查看失败或缺证。 |
| Exit code `2` · 参数或输入无效 | Use the input JSON, choose `compare` for a matrix, and check [the format](format.en.md). 检查输入结构与命令。 |
| Input over 2 MiB · 记录过大 | Use `score` or `compare` on the command line. For online judging see [model data handling](models.md). |
| Can't compare · 无法切换对照 | Match IDs, user turns and rules. For earlier reports rescore the saved inputs. 用相同规则重评两版。 |

[Develop and test](../CONTRIBUTING.md) · [Data handling](../SECURITY.md) · [Release notes](../CHANGELOG.md)
