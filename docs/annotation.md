# Human review · 人工标注

Compare your judgments with automatic verdicts for one agent configuration. Run the workbench from the source root, then open the [five pickup cases](http://127.0.0.1:8765/?example=handoff&lang=en).

在同一组轨迹上比较人工判断和自动判定。从源码根目录启动工作台，打开[并行取件的 5 条用例](http://127.0.0.1:8765/?example=handoff)。

```sh
python3 -m agent_eval serve --db :memory:
```

## Review all cases · 逐条判断

In **Experiments**, choose the configuration to review under **Current**. In the sidebar, open **More tools → Annotation**. You'll see every case for that configuration, including those hidden by filters. Read each exchange and open **Raw events** to check receipts and final state. The review panel hides automatic verdicts, scores and check explanations. Names, IDs and raw events remain visible. Anonymize these and agree on criteria before independent review.

在「对比实验」的「当前组」里选好要审核的结果，再从侧栏打开「更多工具 → 人工标注」。这里会列出这组的全部用例，包括刚才筛选时隐藏的用例。逐条阅读问题和回答，展开「原始事件」查看工具返回了什么、任务最后有没有完成。页面隐藏自动判定、分数和检查理由。配置名、用例 ID 和原始事件仍然可见，独立盲审前请先脱敏并统一判定标准。

Choose **Pass**, **Fail** or **Insufficient evidence** (`unknown`). Add a reason if useful. **Next unreviewed** skips completed cases. Once all cases have labels, use **Export human labels** and **Export auto labels** for the same variant.

逐条选择**通过**、**失败**或**证据不足**（`unknown`），理由可选。点击**下一条未标注**可跳过已审用例。全部标完后，在同一配置下分别点击**导出人工标签**和**导出自动标签**。

## Compare decisions · 比较两份标签

Both JSON arrays contain only `id` and `status`. Run [agreement](../examples/agreement.md) from the source root with the two download paths. A pair containing `unknown` counts toward the total but stays out of binary agreement. Automatic `critical` counts as `fail`.

两份 JSON 数组都只含 `id` 和 `status`。从源码根目录运行[一致性分析](../examples/agreement.md)，按实际下载路径替换文件名。任一侧为 `unknown` 的用例保留在总数中，计算二分类一致率时剔除。自动判定的 `critical` 按 `fail` 计算。

```sh
python3 -m examples.agreement human-labels.json auto-labels.json
```

**Storage.** Drafts stay in page memory, separately for each variant. Labels and notes never go to the server, SQLite or browser storage. Export before replacing the experiment, switching languages or reloading. **Export draft with notes** saves a separate `review-draft.json` with reasons and `null` for unreviewed cases. Keep this file private. It is for reference only and cannot be reimported or scored.

**存储边界。** 各配置的草稿独立保存在当前页面内存里。标注和理由不会上传，也不会写入 SQLite 或浏览器存储。更换实验、切换语言、刷新或关闭页面前请先导出。**另存含理由的草稿**可单独下载 `review-draft.json`，未标注项为 `null`。请妥善保管其中的理由，草稿仅供查阅，不能重新导入或用于一致性计算。
