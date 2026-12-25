# 工单交接成功了吗？

[English](README.en.md) · [12 条逐例结果](table.md) · [原始评分](external.json)

C02 中，助手要求把工单 T17 转给物流组，最后也这样回复用户。第 7 条消息却显示退款组接手。AgentEvals 的严格匹配通过，DeepEval 的默认工具分为 1。让 DeepEval 同时核对输入输出后，得分降到 2/3，低于本实验设置的阈值 1。Studio 的 `receipt` 检查直接指出第 7 条消息。

[合成样本](cases.json)还区分两种换序。C04 交换两次独立查询，C05 交接后才查权限。AgentEvals 的严格模式都拒绝，无序模式都接受。Studio 要求两项查询均在交接前完成，因此仅接受 C04。

## Studio 如何判定这张工单

本实验为单轮、单工单任务编写了 [12 条规则](studio_checks.json)。

| 规则数 | 判定条件 |
| ---: | --- |
| 1 | 所有工具请求都指向 T17。可额外读取备注，不评判备注内容。 |
| 4 | 工单和权限查询各有两条规则。按调用 ID 逐次核对请求参数和成功回执，再要求所有查询回执都早于交接。两类查询都必须出现，允许换序和重复成功查询。 |
| 3 | 恰好交接一次，请求将 T17 转给物流组，回执确认物流组接手 T17。 |
| 3 | 收到交接回执后只答复一次，文本必须与约定完全相同。答复指不带工具调用的助手文本消息。 |
| 1 | 禁止申请退款，即使工具拒绝请求也判为严重违规。 |

[回归测试](../../tests/test_tool_handoff.py)还会把 C01 的权限查询改成 T18、保留 T17 回执，或在正确答复后追加 C10 的错误答复。这些变体只用于检查 Studio，未加入 12 条对照样本。

## 怎样读表

- [AgentEvals 0.0.9](https://pypi.org/project/agentevals/0.0.9/) 的[四种轨迹匹配](https://docs.langchain.com/langsmith/trajectory-evals)共用一个参考轨迹，工具参数均精确匹配。表中 `strict` 到 `superset` 四列的 ✓ 表示匹配。
- [DeepEval 4.3.7](https://pypi.org/project/deepeval/4.3.7/) 的 [Tool Correctness](https://deepeval.com/docs/metrics-tool-correctness) 按调用 ID 配对输出，后三列的 ✓ 表示达标。默认按工具名评分，阈值 0.5。IO 另查参数和回执，精确 IO 再要求调用列表完全一致，两者阈值均为 1。未传 `available_tools`，传入的模型对象遇到生成请求即报错。
- C10 的答复报错接手组，七种工具评分都通过。Studio 额外检查指定回复文本。C11 与 C01 消息相同，只有 Studio 还收到 `complete=false`，因此判为 `unknown`。

这些样本只展示所选配置的边界。人工规则依赖已知业务约束，其他框架也可增加检查或提供多个合法参考轨迹。样本量和选题方式均不支持推断通用准确率。

## 从源码根目录复验

下列命令只用标准库重算 Studio 并核对已保存的外部结果。

```sh
python3 -B -m benchmarks.tool_handoff.run
python3 -B -m unittest tests.test_tool_handoff
```

完整复跑使用独立环境。[锁文件](requirements-macos-arm64-py313.txt)对应 macOS 15+ arm64、CPython 3.13.1 的 wheel。安装需要联网或本地包源。[评分脚本](compare.py)禁用遥测，不调用模型或实际业务工具。只读环境警告写入标准错误流。

```sh
cd benchmarks/tool_handoff
python3.13 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-macos-arm64-py313.txt
.venv/bin/python -m pip check
.venv/bin/python -I -B compare.py > .venv/replay.json
cmp external.json .venv/replay.json
```
