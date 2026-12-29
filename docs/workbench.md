# The local workbench · 评测工作台

Use Python 3.10+ in the [source directory](start.md). This walkthrough needs no key, downloads, or model server.

在[源码根目录](start.md)用 Python 3.10+ 运行。以下流程离线完成，无需密钥或模型服务。

```sh
python3 -m agent_eval serve --db :memory:
```

[Open in English](http://127.0.0.1:8765/?example=handoff&view=overview&lang=en) · [打开中文示例](http://127.0.0.1:8765/?example=handoff&view=overview)

In the sidebar, expand **More tools** for **Models**, **Annotation**, **Prompts**, **Playground** and **Settings**. On small screens, tap **Open navigation** first.

在侧栏展开「更多工具」，就能看到「基模评测」「人工标注」「提示词管理」「在线调试」和「系统设置」。手机上先点左上角的菜单按钮。

## Pick a layer · 选择评测层

[Evaluations](http://127.0.0.1:8765/?view=evaluations&lang=en) · [评测中心](http://127.0.0.1:8765/?view=evaluations) · [Architecture and CLI examples · 架构与命令行示例](architecture.md)

| Start here · 从这里开始 | Inspect · 看什么 |
| --- | --- |
| Model evaluation · 基模评测 | Open Models and check the answer format on `m12`. 打开基模评测，看看 `m12` 为什么选对了选项却没通过格式检查。 |
| Agent evaluation · 单智能体评测 | Replay tool calls. Check permissions on `CS-01`, step order on `WH-01` and recovery on `WH-02`. 看 `CS-01` 有没有越权操作，`WH-01` 有没有先查再订，`WH-02` 超时后有没有先查订单。 |
| Multi-agent evaluation · 多智能体评测 | Compare the parallel team with a single agent on `NOTE-1`. 打开 `NOTE-1`，比较单个 Agent 和团队给出的答案，再看编辑的选择跟两位读者的建议是否一致。 |
| Production evaluation · 生产评测 | Open the simulated `HO-04` and look for `R-42` twice at step 7. 点「查看模拟示例」，打开 `HO-04`，看第 7 步为什么有两条 `R-42` 的预约记录。 |

The [tool replay](http://127.0.0.1:8765/?example=tools&lang=en) selects five synthetic tasks in Chinese from `demo`. Both versions use the original events and checks. [Qwen3 answers](http://127.0.0.1:8765/?example=single&lang=en) opens the recorded single-agent baseline from `team`.

[回放工具调用](http://127.0.0.1:8765/?example=tools)展示 5 个模拟任务。你可以对照两个版本，看看 Agent 怎么做、哪一步没通过。点[查看单个 Agent 的回答](http://127.0.0.1:8765/?example=single)，还可以单独看团队实验中 Qwen3 独自答题的记录。

To replay real tasks, redact the traces **before** importing [Studio JSON](format.en.md). A full report opens read-only. To save failed cases or change the checks, import raw input. [Production workflow](architecture.md#production-evaluation)

要看自己的线上任务，先在本地去掉敏感信息，按[文件格式](format.md)整理好，再点「导入已脱敏的记录」。如果手里只有报告，可以查看结果。要单独保存几道题或修改评分规则，还需要导入生成这份报告的原始测试记录。[操作示例](architecture.md#生产评测)

## Save one case for later · 单独保存一道没通过的题

1. **Overview** shows the current experiment. In the pickup example, the reference passes four of five cases and the candidate passes two. Click **Regressed** for the two cases that lost a pass.
2. **Experiments** opens the matching rows. Select `HO-01`. The final answers match. Open **Traces** to see why the check failed. Call `p1` requested a pickup for `R-17` at step 2, but the receipt at step 4 says `R-42`. [Read the evidence](review.md).
3. Open **Datasets → Not passed**. Click **Clear selection**, check `HO-01` and click **Save as dataset**. Confirm the name and click **Save**. Studio keeps that case from every variant. Reusing a name creates a new version.
4. In **My datasets**, start a run. Open its report in **Run history**. The reference passes 1/1 and the candidate 0/1. This rescores the original events. To test a code fix, capture and import fresh events under the same IDs and checks.
5. To compare two saved runs, select **Compare runs** in **Run history**. Match case IDs and checks, then choose a variant on each side. This compares recorded decisions without rerunning the agents.

1. 打开**总览看板**。取件示例里，旧版通过了 5 题中的 4 题，新版通过了 2 题。点「退化」，就能看到原来通过、这次没通过的两题。
2. 在**对比实验**里选 `HO-01`。两个版本的最终回答一模一样。打开**链路追踪**，看编号为 `p1` 的调用。第 2 步为 `R-17` 预约取件，第 4 步收到的回执却写着 `R-42`。[查看详情](review.md)
3. 打开**数据集 → 未通过的用例**，点「取消全选」，只勾选 `HO-01`，再点「保存为数据集」。确认名称后点「保存」。旧版和新版的这道题都会保存。下次用同一个名字保存，原来的版本也会保留。
4. 在「自定义」里点「发起任务 → 开始评测」，从**任务历史**打开报告。旧版通过 1/1，新版通过 0/1。这里给已有记录重新打分。要验证代码是否修好，先用新版 Agent 再跑一次，再导入新记录。请沿用相同的用例编号和评分规则。
5. 两次任务完成后，在**任务历史**点「任务对比」，选择用例和规则一致的两次记录及各自配置。这里只比较保存的判定，不会重新调用 Agent。

## Check a handoff even when the task passes · 最终答对了，中间有没有说错？

Open the [recorded two-agent run](../benchmarks/field/README.md#try-it-offline). In **Experiments → Inspect**, open **All cases** next to the search box and select **Passed, check handoff**. Studio opens the step that failed an optional handoff check. The filter appears only if the current run has a matching case. Compare the draft to the final answer to see what the reviewer corrected.

打开[两个智能体的实测记录](../benchmarks/field/README.md#中文)。在「对比实验 → 逐例排查」里，点搜索框旁的「全部用例」，选择「已通过，交接待核对」。页面会直接跳到交接内容没对上的那一步。比如第一位漏数了一个文件，第二位又把它补上了。只有当前组有这类记录时才会出现这个选项。

## Choose an input · 选择输入

| Input · 输入 | Where to go · 操作 |
| --- | --- |
| Agent events · 智能体事件 | **Evaluations** opens [single and team replays](value.md). Import [raw JSON](format.en.md) to inspect checks. **评测中心**可打开单体或团队回放，也可[导入轨迹](format.md)。 |
| Saved report · 完整报告 | A report with events opens read-only. Saving a subset requires raw input. 报告只能查看。要单独保存几道题，请先导入原始测试记录。 |
| Model runs · 模型回答 | In [Models](model-evaluation.md), import one or more raw runs. To bring a question set and separate replies, choose **Datasets & scoring**. 在**基模评测**里导入原始运行文件，或通过「数据集与接入」配对题目和回答。 |
| Question banks · 题库 | [Public benchmarks](model-benchmarks.md) provide pinned sources and preparation commands. [Developer tasks and creative prompts](../examples/datasets/README.md) are bundled. 公开题集按需准备，开发题支持规则判分，创意题附人工评审标准。 |
| Prompts · 提示词 | [Prompts](prompt-library.md) saves browser-local versions. [Playground](playground.md) previews drafts offline. **Settings** shows the server's model configuration. 提示词版本保存在当前浏览器。调试默认仅预览，可在**系统设置**查看接入方式。 |
| Human verdicts · 人工判断 | [Annotation](annotation.md) covers all cases in the current variant. Export labels before switching experiments. **人工标注**覆盖当前组全部用例，切换实验前先导出。 |

## What persists · 哪些内容会保留

`--db :memory:` discards saved datasets and task history when the server exits. Omit it for SQLite storage under `$HOME/.agent-eval-studio/studio.sqlite3`. Review drafts and model previews live only in the page. Export them before leaving. Saved prompts use this browser's local storage, including the port. Remove sensitive data before saving or [sharing](sharing.md).

`--db :memory:` 会在服务退出时清空数据集和任务。去掉该参数可使用本地 SQLite。标注草稿与基模预览只保留在页面里，离开前请导出。提示词版本单独保存在当前浏览器，与访问端口有关。保存或[分享](sharing.md)前先移除敏感数据。
