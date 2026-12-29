# Install and run · 安装与排错

[English](../README.md) · [中文](../README_CN.md) · [CLI / SDK / HTTP](reference.md) · [Containers](container.md)

## First case · 运行首例

Use the current source for [model evaluation](model-evaluation.md) and the [workbench](workbench.md). The [GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) includes the source ZIP for examples and a wheel for offline installation. See [builds and checksums](distribution.md).

要试用[基模评测](model-evaluation.md)和[工作台](workbench.md)，直接运行当前源码即可。这版的 Python 包名是 `agent-eval-workbench`，版本为 0.6.0。去 [GitHub 下载页](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.6.0) 选文件。要跑完整示例就下载源码 ZIP，要离线安装就下载以 `.whl` 结尾的文件。[查看文件说明和校验方法](distribution.md)。

Clone the [repository](https://github.com/charles-ycg/agent-eval-studio) or unpack its source archive. Enter the directory containing `pyproject.toml`. Python 3.10+ is sufficient. On Windows replace `python3` with `py -3`. The tests below work offline.

克隆[仓库](https://github.com/charles-ycg/agent-eval-studio)或解压源码包，进入包含 `pyproject.toml` 的源码根目录。第一条命令验证能通过的任务，第二条验证能定位错误的任务。Windows 可用 `py -3` 代替 `python3`。

```sh
python3 -m agent_eval score examples/messages.json --summary --gate
python3 -m agent_eval score --example handoff --summary --lang en
python3 -m agent_eval serve --db :memory: --lang en
```

Expect `CHAT-01` to pass. For `HO-01` the command prints `binding (fail) #2 #4`. Find [the same case](http://127.0.0.1:8765/?example=handoff&lang=en), inspect the request and receipt, then compare `HO-02`. Its requests also finish out of order, with the right identifiers. Stop the server with Ctrl+C.

中文界面可省去 `--lang en`。进入[取件实验](http://127.0.0.1:8765/?example=handoff)，选择 `HO-01` 的第 4 步，对比两组退货单号。`HO-02` 也逆序返回，但请求和回执关联正确。按 Ctrl+C 停止。

**Try a model.** Open **More tools → Models** to check saved answers offline. For a new response, [try one question](model-evaluation.md#one-request) or enable [Playground](playground.md) on your own machine. Check the destination and price before sending.

**试用模型**　打开「更多工具 → 基模评测」，就能给示例里的回答重新打分。想让模型当场答题，可以在终端[输入密钥试一题](model-evaluation.md#one-request)，也可以在自己的电脑上开启[在线调试](playground.md)。发送前先核对服务地址和费用。

## Install the CLI · 安装命令行

**Use a fresh virtual environment.** A different project on PyPI named `agent-eval-studio` provides the same `agent-eval` command and `agent_eval` import. Keep it out of this environment. Our [v0.5.0 GitHub release](https://github.com/charles-ycg/agent-eval-studio/releases/tag/v0.5.0) uses the old package name and interface and predates model evaluation.

**请新建虚拟环境。** PyPI 上的 `agent-eval-studio` 是另一个项目。两个项目都用 `agent-eval` 命令和 `agent_eval` 模块，装在一起会相互覆盖。上面的 GitHub v0.5.0 下载页提供旧包，使用旧界面，不含基模评测。

Install from the checkout to use the SDK and CLI anywhere. Building from source may download build tools. The wheel needs only Python 3.10+ at runtime.

从源码安装后就能在其他目录使用 SDK 和命令行。安装时可能需要下载构建工具。Windows 上可用 `.venv\Scripts\python.exe` 和 `.venv\Scripts\agent-eval.exe`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/agent-eval score --example handoff --summary
```

For an offline install, place the wheel under `dist/` and run these commands from the project root instead of installing from source.

离线安装时把 wheel 放入项目的 `dist/` 目录，在项目根目录运行以下命令。启动中文工作台时可省去 `--lang en`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./dist/agent_eval_workbench-0.6.0-py3-none-any.whl
.venv/bin/agent-eval serve --port 8765 --lang en
```

## Save a run · 保存一次评测

1. In **Experiments**, open **Examples** and choose **Parallel pickups**. Use **Import JSON** for your own [input](format.en.md).
2. Choose **Save dataset** and give this revision a name. In **Datasets → My datasets**, choose **Start run**.
3. Open the finished report in **Run history**. A completed task can still fail its checks. Inspect **Breakdown**, the matrix and the events behind each failed rule.
4. [Export counts only](sharing.md#share-counts-only) for a compact summary. A full report contains raw traces. To rerun, choose **Export JSON → Replay input**, then **Import JSON**.

在「对比实验 → 打开示例」选择「并行取件」，也可以导入[自己的测试记录](format.md)。点「保存数据集」，再到「数据集 → 自定义」点「发起任务」。在「任务历史」打开报告，查看哪些用例通过了。要把记录留到下次，选「导出 JSON → 可重评的输入」，以后用「导入 JSON」打开。如果只想分享统计数字，选「仅汇总数字」。用 `--db :memory:` 启动时，服务一关，任务和数据集就会清空。要长期保存，请省略这个参数。

To save a smaller set, open **Datasets → Not passed**, choose **Clear selection**, check the cases you want and click **Save as dataset**. Confirm the name and click **Save**. Studio keeps the records for those cases from every version you compared. [Prompt versions](prompt-library.md) stay in this browser even with `--db :memory:`. Export [review labels](annotation.md) before reloading.

只想保存几道题？打开「数据集 → 未通过的用例」，点「取消全选」，勾选需要的题，点「保存为数据集」，确认名称后点「保存」。你比较过的每个版本都会保留这几道题的记录。[提示词](prompt-library.md)保存在当前浏览器里，用 `--db :memory:` 启动也会保留。刷新页面前请先导出[人工标注](annotation.md)。

## Compare two saved runs · 跨任务对比

Save two revisions of the same evaluation and finish a run for each. In **Run history → Compare runs**, pick one variant per run. Start with the earlier **Reference**. The workbench compares the saved decisions without a model call or a new history entry. Check **Regressed** and **Fixed**, even if the pass rate stayed flat.

同一套题的两版输入分别保存并评测后，打开 **任务历史 → 任务对比**。把旧版设为对照组，新版设为当前组，各选一个配置。工作台沿用原判定，不请求模型、不新增记录。即使通过率没变，也要分别检查「退化」和「修复」。

[Matching rules and HTTP request](reference.md#compare-saved-runs) · [可比条件和接口示例](reference.md#compare-saved-runs)

## FAQ · 常见问题

| Symptom · 现象 | Next step · 处理 |
| --- | --- |
| `No module named agent_eval` | Run from the source root or install with that interpreter. 回到源码根目录，核对 Python 环境。 |
| Port busy or database locked · 端口或数据库占用 | Use `python3 -m agent_eval serve --port 0 --db :memory:` and open the printed URL. Use a separate file per persistent process. |
| `404` on a local URL · 本地链接打不开 | Use the printed `127.0.0.1` URL, including its port. Do not substitute a hostname or forward the port. 使用输出的原始地址。 |
| Playground disabled · 无法发送 | Check **More tools → Settings**, confirm the service address and restart with [`serve --playground`](playground.md). 打开「更多工具 → 系统设置」，核对地址，按左侧命令重新启动后刷新页面。
| Exit code `1` · 门禁拦截或采集未完成 | Inspect failed checks or request errors before retrying. 逐项查看失败、缺证或采集错误。 |
| Exit code `2` · 参数或输入无效 | Use the input JSON, choose `compare` for a matrix, and check [the format](format.en.md). 检查输入结构与命令。 |
| Input over 2 MiB · 记录过大 | Use `score` or `compare` on the command line. For online judging see [model data handling](models.md). |
| Can't compare · 无法切换对照 | Match IDs, user turns and rules. For earlier reports rescore the saved inputs. 用相同规则重评两版。 |

[Develop and test](../CONTRIBUTING.md) · [Data handling](../SECURITY.md) · [Release notes](../CHANGELOG.md)
