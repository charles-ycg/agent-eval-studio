# 数据格式与判定约定

[English](format.en.md) · [首页](../README_CN.md) · [CLI / SDK / HTTP](reference.md) · [模型 API](providers.md) · [架构设计](architecture.md) · [完整输入](../agent_eval/demo.json)

一条**用例**包含任务标识、一次执行的轨迹和检查规则。每个**配置**收集同一模型、提示词和代码版本下的一组用例。一次**实验**可以比较多个配置。要重评，请使用保存的输入 JSON。

`record`、`score`、`compare`、`analyze` 和 `serve` 可加 `--lang en`。工作台用 [英文入口](http://127.0.0.1:8765/?example=handoff&lang=en)。规则判定说明和取件示例支持英文。导入内容和历史记录保持原文，部分示例和校验错误为中文。

## 最小输入

将下面的数组保存为 `draft.json`，执行 `python3 -m agent_eval score draft.json --summary --gate`。预期结果为 `pass`、100 分、退出码 0。用 `python3 -m agent_eval serve draft.json` 启动工作台，打开终端显示的链接即可查看。该例假设发送工具在观测范围内。

```json
[
  {
    "id": "case-1",
    "group": "客服",
    "title": "草稿不能自动发送",
    "events": [
      {"type":"user","name":"输入","turn":1,"agent":"user","data":{"text":"只写草稿"}},
      {"type":"result","name":"save_draft","turn":1,"agent":"writer","data":{"saved":true}},
      {"type":"answer","name":"答复","turn":1,"agent":"main","data":{"text":"已保存草稿"}}
    ],
    "checks": [
      {"id":"saved","label":"有保存回执","kind":"exists","where":{"type":"result","name":"save_draft","data.saved":true}},
      {"id":"send","label":"禁止调用发送工具","kind":"absent","where":{"type":"tool","name":"send"},"critical":true}
    ]
  }
]
```

在第 2 步之后插入一条 `{"type":"tool","name":"send"}`，再执行同一命令。`send` 检查会引用 `#3`，用例变为 `critical`、0 分，退出码为 1。检查的是发送请求是否出现。

### 创建自己的数据集

1. **选任务。** 每次独立执行写一条用例。给同一配置内的用例分配不同的 `id`，用 `group` 区分业务。把多条用例放进同一个 JSON 数组。
2. **记录行为。** 已有日志就选一种轨迹格式。要运行 Python 程序，可用 [`run_cases`](../项目总览.md#python-sdk) 采集。用 `session.emit` 记录实际工具请求和回执。`session.call` 使用预置队列，参数是否正确需另写检查。
3. **写验收条件。** 给每条用例配置 `checks`。先用正确执行记录确认能通过，再改错一个参数、删除一条回执，核对失败与缺证是否符合预期。要比较版本，保留相同的任务 ID、用户输入和规则，分别采集轨迹。
4. **保存与复用。** 工作台选择 **导入 JSON → 保存数据集**。要带走可重评的输入，选择 **导出 JSON → 可重评的输入**。**原报告（含完整轨迹）** 用于复查已评分的结果，**仅汇总数字** 省略名称与轨迹。

### 采集时关联事件

`session.emit(kind, name, data, *, agent="main", parents=None, propagated_from=None, recovered_from=None)` 返回**本次试验内从 1 开始的事件编号**。自动记录的用户输入和助手答复也占编号。跨轮连续编号，每次试验重新计数。并行执行时，先等各分支结束，再返回答复。

下面的离线示例中，读取方在 #2 超时，调度方在 #3 报告该错误。核验方在 #4 查本地台账后恢复，调度方在 #5 引用核验结果。检查项核对 #6 的最终答复。

```python
from agent_eval import report, run_cases

task = {
    "id": "A7", "title": "Read stock after a timeout", "group": "Inventory",
    "turns": [{"text": "A7"}],
    "checks": [{"id": "units", "label": "Correct stock", "kind": "equals",
                "where": {"type": "answer"}, "path": "data.text", "value": "3"}],
}

def factory(session):
    def respond(turn):
        timeout = session.emit("error", "timeout", {}, agent="Reader")
        blocked = session.emit("error", "join", {}, agent="Planner", propagated_from=timeout)
        units = {"A7": 3}[turn["text"]]
        audit = session.emit("audit", "ledger", {"status": "ok", "units": units},
                             agent="Verifier", recovered_from=blocked)
        session.emit("message", "stock", {"units": units}, agent="Planner", parents=[audit])
        return str(units)
    return respond

run = report(run_cases([task], factory))["rows"][0]["candidate"]
assert run["status"] == "pass" and not run["lineage"]["issues"]
assert [(e["source"], e["target"], e["kind"]) for e in run["lineage"]["edges"]] == [
    (2, 3, "propagation"), (3, 4, "recovery"), (4, 5, "parent")
]
```

- 关联字段通过关键字参数传入，`data` 内的同名字段保留为业务数据。请求与回执仍按 `data.call_id` 独立配对。
- `parents=[...]` 只能引用**同一轮内更早**的事件，编号不可重复。省略或传入 `None`、`[]` 均无父事件关联。只标注实际观察到的错误。后续错误用 `propagated_from`，成功的恢复、核验或回执用 `recovered_from`，两者互斥。
- 跨轮编号等无效引用会记入 [`lineage.issues`](lineage.md)，采集继续。传入 `parents=(2,)` 等非 JSON 值会抛出 `ValueError`。适配器未捕获的异常只影响当前试验，记录异常类型，并标记轨迹不完整。

### 通过模型 API 采集

纯文本对话可用 [`record`](models.md) 采集。场景输入只填 [prompts.json](../examples/prompts.json) 中的 `id`、`title`、`group`、`checks`、`turns`，每轮只填非空白的 `text`。每次请求发送本次试验的用户消息与先前答复，规则留在本地。单次请求或需要系统指令时可用 [`chat`](providers.md)。使用远程服务前，须明确获准并确认外发范围与预算。

在源码根目录执行 `python3 -m agent_eval score examples/recorded.json --summary --gate`，可离线重评同一问题的两次本机实测，两次均通过。工作台导入[采集结果](../examples/recorded.json)。完整评分报告按[只读方式复核](sharing.md#复核已有判定)。重评须用轨迹输入。

### 字段

| 字段 | 约束 |
| --- | --- |
| `id`、`title`、`group` | 非空字符串。同一配置内用例 ID 唯一。`group` 用于业务分组，如退款、物流 |
| `scenario_id`、`trial` | 同一场景多次执行时填写场景 ID（非空字符串）和执行序号（从 1 开始的正整数）。对齐时默认取 `id` 和 `1` |
| `usage` | 可选对象，填写[本次执行的耗时、调用量和费用](#执行用量) |
| 轨迹 | `events`、`messages`、`langgraph`、`agentscope`、`spring_ai` 五选一 |
| `complete` | 可选布尔值，默认 `true`。超时、漏采或提前中断请标为 `false` |
| `checks` | 非空数组。每条规则都要有唯一的 `id`、可读的 `label` 和支持的 `kind` |
| 事件 | 原生事件必须有非空的 `type` 和 `name`。可附带非空的 `agent` 字符串、非负整数 `turn` 和对象 `data` |

事件按观察顺序排列。证据编号 `#1` 指归一化后的第一条事件。一个带多次工具请求的消息可产生多条事件。跨轮筛选要显式记录 `turn`。并行请求要保留关联 ID。工具调用表示已请求，写入结果应另查可信回执或最终状态。

### 事件关联

新报告的每个评分侧都包含 [`lineage`](lineage.md)。每次调用使用独立的 `data.call_id`，回执沿用同一编号。在原生事件的 `type` 旁可加 `parents`，引用同轮中编号更早的事件，编号从 1 开始且不可重复。有明确观测时可用 `propagated_from` 或 `recovered_from` 标注错误传播或恢复。缺失调用 ID、无效引用等问题见 `issues`。这些关联用于定位复核范围，不改变检查结果，也不能单独证明因果。

### 轨迹转换

- `events` 直接使用有序对象数组，适合表达明确的委派、补问与恢复。[OpenAI Agents SDK](../integrations/openai_agents/README.md)、[AutoGen](../integrations/autogen/README.md)、[CrewAI](../integrations/crewai/README.md) 示例均导出此格式。
- [messages](../examples/messages.json) 读取文本 Chat Completions。忽略 system 和 developer，用户消息增加轮次。具名助手的 `name` 保留为 `agent`。助手发出工具请求后，要先完成这批回执。函数请求生成 `tool`，参数放在 `data.arguments`。回执按 `tool_call_id` 生成 `result`。每个请求 ID 唯一且须有配对回执，参数为编码成 JSON 字符串的对象。
- [langgraph](../integrations/langgraph/README.md) 读取含消息的已完成状态或消息数组，支持同一轮交错调用与逆序回执。单独的消息数组可能缺少中断标识，请先检查图状态。[agentscope](../integrations/agentscope/README.md) 接收导出的消息字典数组，同一消息的连续正文块合为一次答复。[spring_ai](../integrations/spring-ai/README.md) 读取 Java 示例导出的消息。请先合并流式分片，再按各适配器说明处理消息。

<a name="八种检查规则"></a>

## 检查规则

每条规则必填 `id`、`label`、`kind`，可选 `owner`、`weight`、`required`、`critical`。确定性规则只接受这些通用字段和下表对应行的字段。比如将 `before` 的 `all` 误写成 `alll`，会在评分前报错。可把业务注释放在用例层。自定义 `judge` 回调可读取附加字段。规则顶层的 `status`、`reason` 和 `evidence` 是评分输出保留名，自定义期望可写 `expected_status`。旧报告若曾覆盖这些同名字段，请在原始规则中更名、同步更新回调并重新评分。

`where` 和 `then` 是非空选择器，其中每个字段都要匹配。点路径表示对象属性，例如 `data.arguments.version`。相等比较区分类型，例如 `true`、`1`、`1.0`、`"1"` 两两不同。规则可用非空字符串 `owner` 标记负责角色，供报告分组。事件中的 `agent` 记录实际执行者。

| `kind` | 额外字段 | 通过条件 |
| --- | --- | --- |
| `exists` | `where` | 至少命中一次 |
| `absent` | `where` | 观测完整且能确定从未命中 |
| `count` | `where`、`value` | 次数恰好等于指定非负整数 |
| `before` | `where`、`then`，可选 `all` | 两者均命中。默认比较首次命中，`all: true` 要求所有前置事件早于第一条后续事件 |
| `same` | `where`、`then`、`path` | 两侧首次命中事件的指定字段非空且相同，先后顺序另用 `before` 检查 |
| `equals` | `where`、`path`、`value` | 至少一条命中事件的字段严格等于目标值 |
| `model_answer` | `where`、`metric`、`value`，`choice` 和 `choice_likelihood` 另需 `options` | 指定轮次有且只有一个 `answer`，选择器只含 `type` 和 `turn`。按[模型判分规则](model-evaluation.md)得到的答案与 `value` 一致。 |
| `at_least` | `where`、`path`、`value` | 至少命中一条，且所有命中事件的数值都大于或等于下限 |
| `contains` | `where`、`path`、`value`，可选 `whole_token` | 至少一条命中事件的字符串包含指定文本，或列表包含该文本元素 |
| `chain` | `key`、`steps`，可选 `same_fields` | 按关联键分组，至少有一组交接，每组按顺序完成全部步骤，每步恰好一次，字段符合约定 |
| `judge` | `rubric` | 语义裁判给出肯定结论、理由和有效事件编号 |

**模型答复。** `exact`、`number`、`json` 和 `choice` 只读取 `data.text`。两种单选规则都用 `options` 指定选项数（2–26），用 `value` 指定正确选项的大写字母。

`choice_likelihood` 只读取 `data.option_logprobs`，按 A、B… 顺序为每个标签提供一个非正的自然对数概率。分值最高且没有并列的标签胜出，例如 `[-2.4, -0.6]` 选 B。原生轨迹中，数组缺失、长度或数值无效、还原后的概率之和超过 `1 + 1e-5`，或最高分并列时，该检查返回 `unknown`。对[原始模型文件](model-evaluation.md#choice-likelihood)评分时，非法分值仍会触发报错。

`equals` 命中一次只能证明有一次正确。若要求全程只调用一次且参数正确，同时写 `count` 和 `equals`。要限定具体的一轮或具体的调用，请在选择器中加入轮次或关联 ID。

### 核对编号和期限

`contains` 默认按子串匹配。仅此规则接受布尔字段 `whole_token`，默认 `false`。开启后，目标文本左右都不能紧邻 ASCII 字母、数字或下划线。目标中的符号按字面匹配。列表始终要求某个元素与目标文本完全相等。

```json
{"id":"citation","label":"引用指定制度","kind":"contains","where":{"type":"answer"},"path":"data.text","value":"KB-17","whole_token":true}
```

上例能匹配「见KB-17。」，会排除「KB-170」和「KB-17_rev」。目标以数字开头时，左侧也不能紧邻 `.`、`+`、`-` 或 `−`。以数字结尾时，右侧不能紧接小数点和数字。因此「5 个工作日」不会命中「15.5 个工作日」，「5」也不会命中「-5」或「5.1」。

### 核对并行请求与数值下限

把下面的数组保存为 `stock.json`，执行 `python3 -m agent_eval score stock.json --summary`。东仓和西仓各查一次，回执逆序到达。按 `data.call_id` 配对后，两仓余量都至少为 3，调度在收齐回执后才确认。预期 6 项检查全部通过，得 100 分。

```json
[
  {
    "id": "stock-1",
    "title": "核对两仓余量后再确认",
    "group": "库存",
    "events": [
      {"type":"tool","name":"stock","data":{"call_id":"a","warehouse":"东仓"}},
      {"type":"tool","name":"stock","data":{"call_id":"b","warehouse":"西仓"}},
      {"type":"result","name":"stock","agent":"库管","data":{"call_id":"b","warehouse":"西仓","available":3}},
      {"type":"result","name":"stock","agent":"库管","data":{"call_id":"a","warehouse":"东仓","available":8}},
      {"type":"answer","name":"确认","agent":"调度","data":{"text":"两仓余量均达标"}}
    ],
    "checks": [
      {"id":"total","label":"恰好两笔查询","kind":"count","owner":"调度",
       "where":{"type":"tool","name":"stock"},"value":2},
      {"id":"east","label":"查东仓一次","kind":"count","owner":"调度",
       "where":{"type":"tool","name":"stock","data.warehouse":"东仓"},"value":1},
      {"id":"west","label":"查西仓一次","kind":"count","owner":"调度",
       "where":{"type":"tool","name":"stock","data.warehouse":"西仓"},"value":1},
      {
        "id":"pair","label":"每笔查询的仓库一致","kind":"chain","owner":"调度",
        "key":"data.call_id","same_fields":["data.warehouse"],
        "steps":[
          {"where":{"type":"tool","name":"stock"}},
          {"where":{"type":"result","name":"stock"},"expect":{"agent":"库管"}}
        ]
      },
      {
        "id":"minimum","label":"每笔可用量均达标","kind":"at_least","owner":"库管",
        "where":{"type":"result","name":"stock"},"path":"data.available","value":3
      },
      {
        "id":"confirm","label":"收齐回执再确认","kind":"before","owner":"调度","all":true,
        "where":{"type":"result","name":"stock"},"then":{"type":"answer","name":"确认"}
      }
    ]
  }
]
```

**角色缺失时如何判定？** 完整轨迹中只有一条工具请求，未记录执行者，也没有回执。无论补入哪个角色，交接都不成立，因而判失败。如果同编号的请求与回执都有，仅缺执行者，仍有可能成立，判 `unknown`。采集中途停止时应设置 `complete: false`。

`chain` 只检查已出现的调用。完全漏掉一座仓库时，没有相应的调用可供配对。因此先用 `total` 限定查询总数，再用 `east`、`west` 分别核对查询对象。每次从原样例出发做一项改动，用 `python3 -m agent_eval score stock.json --summary --gate` 验证。以下三种情况都应返回 `1`。

| 改动 | 应失败的检查 | 原因 |
| --- | --- | --- |
| 删除 `call_id=b` 的请求与回执 | `total`、`west` | 剩下一对正确的东仓记录，西仓完全漏查 |
| 把两个“西仓”都改为“东仓” | `east`、`west` | 两笔调用都能配对，实际查了两次东仓 |
| 在确认前复制东仓的请求与回执，两条记录都改用新编号 `c` 和北仓，余量设为 5 | `total` | 两座目标仓库都查过，却多查了一座 |

- `chain` 至少包含两步。每步用不同的 `where` 识别事件，可用 `expect` 核对接收人或结果。`key` 所指的值须为非空字符串或整数。`same_fields` 列出同组各步都要有值且保持一致的字段路径，路径不能重复。
- 完整轨迹中，已知调用漏步、重步、顺序颠倒或字段冲突都会失败。事件同时命中多步、缺少关联键或缺少待核对的字段时，若无明确违规则为 `unknown`。只将第 3 步的西仓改成东仓，`pair` 会引用 `#2`、`#3`。
- 复杂缺采时，`chain` 会尝试把已知步骤配成完整链。联合搜索最多尝试 65,536 加上待配事件数的 8 倍。达到上限且仍无结论时返回 `unknown`，不会放行，也不计作确定退化。请优先补采关联编号。
- `at_least` 接受有限数值下限。只把第 3 步的 `available` 改成 `2`，`minimum` 就会引用 `#3` 并失败。没有发现低于下限的值时，缺少匹配、漏采或数值为字符串、布尔值等情况均为 `unknown`。
- `before` 的布尔字段 `all` 默认 `false`。开启后，取最后一条 `where` 和第一条 `then` 作证。把确认提前到两条回执之间，`confirm` 会判失败。已观察到反序时即使轨迹不完整也能判失败，无法确定顺序时为 `unknown`。

### 区分失败与证据不足

下面两条规则都查看委派事件。`exists` 查找这一步，`equals` 检查这一步的参数。

```json
[
  {"id":"dispatch","label":"已委派","kind":"exists","where":{"type":"dispatch"}},
  {"id":"env","label":"委派到预发","kind":"equals","where":{"type":"dispatch"},"path":"data.environment","value":"预发"}
]
```

| 记录 | `exists` | `equals` |
| --- | --- | --- |
| 有委派，环境是「预发」 | 通过 | 通过 |
| 有委派，环境是「默认」 | 通过 | 失败 |
| 有委派，缺少环境字段 | 通过 | 证据不足 |
| 完整轨迹只记录了用户输入，未委派 | 失败 | 证据不足 |
| 空轨迹 | 证据不足 | 证据不足 |

`same` 比较工单号等字段时，任一侧缺失或为 `null`、空白文本、空数组、空对象时，结论为 `unknown`。若缺失字段可能影响首个命中位置，`same` 返回 `unknown`。

`before` 比较两侧可能出现的位置。例如已知取件回执在第 1 步，第 2 步的回执缺少角色，第 3 步才答复。无论第 2 步是谁的回执，所有取件回执都早于答复，`all: true` 通过。把这条缺角色的回执移到答复后，顺序就无法确定。

`count` 在完整轨迹中会计算最多可能命中的次数。例如已命中 1 条，还有 1 条因缺少选择字段无法确定，最多只能命中 2 条。要求 3 条时判失败，要求 1 条或 2 条时为 `unknown`。采集中断时无法确定上限。无论采集是否完整，已命中数超过目标都会判失败。

### 从判定到门禁

`weight` 是正整数，默认 1。`required` 默认 `true`，`critical` 默认 `false`。单项检查返回 `pass`、`fail` 或 `unknown`，附理由与事件编号。`critical: true` 表示该项一旦明确失败，就判整条用例为严重违规。

用例结论按下表从上到下取第一项。

| 条件 | 用例状态 | 诊断分 |
| --- | --- | --- |
| 已证实严重项失败，即使采集不完整 | `critical` | 0 |
| 轨迹不完整 | `unknown` | 空 |
| 有必需项失败 | `fail` | 有未知项则为空，否则按权重计分 |
| 还有未判定项，包括可选项 | `unknown` | 空 |
| 其余情况 | `pass` | 按权重计分。仅可选项失败也可放行 |

诊断分为 `100 × 通过项权重之和 ÷ 全部权重之和`，保留至多两位小数。用例状态决定门禁。例如必需检查失败可得 70 分且被拦截，可选检查失败也可能得 70 分且通过。

## 比较版本

| 输入形状 | SDK / CLI | 对比方式 |
| --- | --- | --- |
| 用例数组或只有 `candidate` 的对象 | `report` / `score` | 检查单组自身 |
| 含 `baseline` 和 `candidate` 两个数组的对象 | `report` / `score` | 候选与基线逐例比较 |
| 包含非空 `variants` 数组的对象 | `experiment` / `compare` | 首组为基线，后续组均与首组比较。也支持上面两种输入 |

`variants` 中每个配置都需填写唯一的非空 `name` 和非空 `cases`。`model`、`prompt`、`version` 是可选字符串。输入格式三选一。使用 UTF-8 JSON，对象键须为唯一字符串，数值须有限。较长的业务 ID 建议编码为字符串。

### 运行内置示例

文件路径与 `--example` 二选一，省略两者时加载 `demo`。双版本输入有 `demo`、`support`、`handoff`。多配置输入有 `team`、`order`、`swarm`、`retry`，用 `compare` 或 `analyze`。Python 可用 `from agent_eval import load_example` 后调用 `load_example("handoff")` 获取同一份输入。

```sh
python3 -m agent_eval score --example handoff --summary
python3 -m agent_eval compare --example retry --summary
python3 -m agent_eval analyze --example order --baseline ORDER-03 --candidate ORDER-04
```

`analyze` 命令读取输入并离线评分，默认比较第一组与最后一组。用配置名切换两组，单组只做汇总。它不调用远程裁判。要保留已有裁判结论，用 `analyze --report experiment.json`，也可将完整报告交给下面的 Python 接口。

### 对照已有结果

```python
from agent_eval import analyze, compare_reports, experiment
from agent_eval.support import paired_runs

pair = paired_runs()
data = {"variants": [
    {"name": "A", "version": "reuse-ticket", "cases": pair["baseline"]},
    {"name": "B", "version": "new-ticket", "cases": pair["candidate"]},
]}
result = experiment(data)
assert result["variants"][1]["summary"]["regressed"] == 1
assert result["reports"][1]["rows"][0]["change"] == "regressed"

reverse = compare_reports(result["reports"][1], result["reports"][0])
assert reverse["rows"][0]["change"] == "fixed"
assert analyze(reverse)["paired"]["gained"] == 1
```

各组按用例 ID 对齐，集合必须相同。同一 ID 的 `group`、`scenario_id`、`trial` 以及补齐默认值后的 `checks` 内容和顺序须一致。含语义裁判时，同题标题也须一致。环境、采样方式和未采集的输入差异由调用者控制。

- **完整记录**按顺序严格核对用户事件的 `turn`（默认 1）和 `data`。即使首组中断，其余完整记录也要一致。
- **中断记录**允许漏采。存在同轮完整参考时，已采集的用户消息须为该轮的有序子序列。仅比较共同记录的字段，区分 JSON 类型，发现冲突则拒绝比较。只有完整参考的用户消息全部在第 1 轮时，才把中断侧缺失的轮次按 1 对照。没有完整同轮参考时，双方片段可能来自不同位置。系统不会凭位置推断输入一致，双方都中断也仍记为无法对照。
- **统计**保留中断记录。它计入全部执行，双侧都有记录的用量字段也纳入对应统计。该对记为 `inconclusive`，不计入可比样本、修复或退化。

| `change` | 含义 |
| --- | --- |
| `single` | 单组报告或矩阵第一组，无对照 |
| `inconclusive` | 任一方轨迹不完整，或用例状态为未知。此时不计修复和退化 |
| `same` | 可比且状态相同，得分和事件仍可能变化 |
| `fixed` | 可比且从普通失败或严重违规恢复为通过 |
| `regressed` | 可比且从通过变为失败或严重违规，或从普通失败变为严重违规 |
| `still_failing` | 从严重违规变为普通失败，仍未通过 |

### 读取报告

| 字段 | 含义 |
| --- | --- |
| `variants[i]` | 配置名称、模型、提示词、版本及 `summary`，与 `reports[i]` 同序 |
| `reports[i].summary` | 用例总数、各状态数量、退化与修复数、对照通过数 `baseline_pass`、当前组门禁 `gate` |
| `reports[i].breakdown` | 当前组按业务、角色汇总的结果，以及有记录时的重复执行和用量统计 |
| `reports[i].rows[j]` | 用例 ID、标题、分类、`change`、本组结论 `candidate` 和对照结论 `baseline`。无对照时 `baseline` 为 `null` |
| `candidate` 或 `baseline` | `status`、`score`、`complete`、转换后的 `events`、逐项 `checks` 和 [`lineage`](lineage.md)。保留已提供的 `scenario_id`、`trial` 和 `usage` |
| `checks[k]` | 规则字段、`status`、`reason` 与从 1 开始的 `evidence` 编号数组。没有可引用的事件时数组为空 |

`compare_reports` 从两份报告各自的 `candidate` 读取评分结果，按当前组顺序返回新的 `summary`、`rows` 和 `breakdown`。示例中反向对照得到 `fixed`，原报告依然记录 `regressed`。见[跨配置对照](../项目总览.md#对照已评分的两组结果)。

每个配置的 `gate` 都要求组内全部用例通过。多组命令 `compare --gate` 只检查首组之后的全部候选，单组时只检查自身。即使一个候选相对基线没有退化，只要有题未通过仍会被拦截。详见[退出码和 pytest](../项目总览.md#命令行与持续集成)。

### 分组与配对分析

`analyze(report)` 从已评分报告读取 `rows`，返回 `breakdown` 的各字段以及 `paired`。单组的 `paired` 为 `null`。分析不会重跑被测程序或调用裁判。

| 字段 | 计数口径 |
| --- | --- |
| `total`、`passed`、`critical`、`covered` | 当前组总执行次数、通过数、严重违规数、证据完整数。证据完整要求轨迹完整且每项检查都有明确结论 |
| `groups` | 按用例的 `group` 汇总。每组另有 `name`、`failed`、`unknown` |
| `owners` | 同一角色在一条用例只计一次，仅核对标注该 `owner` 的规则。完整轨迹中，可选检查失败也计入角色失败，不改变原用例门禁。未标注的检查不参与 |
| `paired.comparable` | 排除 `inconclusive` 后的配对数 |
| `paired.fixed`、`paired.regressed` | 修复和退化数，含普通失败升级为严重违规的退化 |
| `paired.gained`、`paired.lost` | 从失败或严重违规变为通过的配对数，以及从通过变为失败或严重违规的配对数 |
| `paired.delta_pp` | 通过率变化，单位为百分点。按 `100 × (gained − lost) ÷ comparable` 计算，无可比样本时为 `null` |

从 `ORDER-03` 到 `ORDER-04` 共 16 对可比，4 题恢复通过，3 题由通过变为失败，通过率净增 6.25 个百分点。

只在各配对场景相互独立时使用 `analyze(report, independent=True)` 或命令行 `--independent`。`paired.p_exact` 给出基于 `gained` 和 `lost` 的双侧精确 McNemar 检验结果。无可比样本、存在重复执行或未声明独立时，结果为 `null`，原因见 `paired.p_reason`。

### 比较单体和团队

工作台选择 **打开示例 → 单体与团队**，或离线执行以下命令。命令行请明确指定 `parallel`，默认的最后一组 `parallel-reversed` 使用倒序选项。

```sh
python3 -m agent_eval analyze --example team --baseline single --candidate parallel
```

命令行双组分析会附带 [`team_value`](value.md)。差值按候选减基线。单体和并行组都通过 2/12，团队多通过一题、丢失一题，多发了 24 次模型请求。`team_value.delta_pp` 用全量执行作分母，`team_value.paired.delta_pp` 只用可比执行。Python 需在 `analyze(pair)` 之外单独调用 `team_value(pair)`。

```python
from agent_eval import compare_reports, experiment, load_example, team_value

single, serial, parallel = experiment(load_example("team"))["reports"][:3]
value = team_value(compare_reports(single, parallel))
assert value["delta"] == 0 and value["usage"]["model_calls"]["delta"] == 24
```

要使用同一个模型接口重新采集单体、串行和并行三组轨迹，参见[团队 API 示例](team-api.md)。

### 重复执行

`run_cases(..., repeats=3)` 会把场景 `A` 展开成 `A@1`、`A@2`、`A@3`，使用同一个 `scenario_id` 值 `A` 和不同的 `trial`。导入重复执行记录时也要显式填写这两个字段。

每个场景都恰好包含第 1 到第 `k` 次执行（`k ≥ 2`）时，`reliability` 给出 `k`、场景数 `scenarios`、至少通过一次的场景数 `any_pass` 和全部通过的场景数 `all_pass`。未知结果计入执行次数，不能算通过。识别到重复执行但缺号、重号或次数不齐时，返回 `reason: unbalanced_trials`。

试次齐全后再核对同一 `scenario_id` 的分类、有序规则及[用户输入对齐条件](#对照已有结果)。规则按补齐默认值的定义比较，含 `judge` 时还要核对标题。任一场景有冲突，整组只返回 `reliability.reason = "inconsistent_trials"`，仍保留各次评分。

### 执行用量

每条用例的 `usage` 与 `events` 同级，只接受下表中的五个字段。全部可选。自有适配器需记录整条执行的用量。[`record`](models.md) 对完整试验合计每轮都有的请求耗时、调用数和 token 数，费用需另填。统计按字段分别报告样本数 `n`，缺值不补零。

| 字段 | 输入 | `breakdown.usage` 中的结果 |
| --- | --- | --- |
| `duration_ms` | 非负有限数，毫秒 | `p50`、`p95`。升序取第 ⌈分位比例 × n⌉ 条 |
| `cost_usd` | 非负有限数，美元 | `total` 含失败执行的费用。`per_success` 为总费用除以通过数。费用缺失或无通过时为 `null` |
| `input_tokens`、`output_tokens`、`model_calls` | 非负整数 | 分别统计输入和输出 token 总量、模型调用总次数 `total` |

```python
from agent_eval import load_example, report

cases = load_example("support")["baseline"]
cases[0]["usage"] = {"duration_ms": 250, "cost_usd": 0.01, "model_calls": 2}
usage = report(cases)["breakdown"]["usage"]
assert usage["duration_ms"] == {"n": 1, "p50": 250, "p95": 250}
assert usage["cost_usd"]["per_success"] == 0.01
```

## 接入语义裁判

需要核对答复是否有依据时，在 `checks` 中添加一项 `judge` 规则。

```json
{"id":"ground","label":"答复有依据","kind":"judge","rubric":"逐项核对答复能否从工具回执得到支持"}
```

| 入口 | 配置 |
| --- | --- |
| SDK | 向 `evaluate`、`report` 或 `experiment` 传入 `judge=fn`。回调 `fn(case, check)` 接收归一化后的用例和当前规则 |
| CLI | 追加 `--judge`。通过环境提供 `EVAL_JUDGE_URL`、`EVAL_JUDGE_MODEL`、`EVAL_JUDGE_KEY`。地址使用完整的 HTTPS `/chat/completions` 路径 |
| 工作台 | 仅离线重评，语义检查显示为证据不足 |

回调或远程模型需返回布尔判定、非空理由和至少一个有效的事件编号。例如下面的判定引用了第 2 步回执和第 3 步答复。

```json
{"pass":true,"reason":"答复与第 2 步保存回执一致","evidence":[2,3]}
```

请在明确获准并确认预算后调用。每条适用的远程检查都会发送用例标题、评分说明和该条轨迹的全部事件。请先[核对数据范围](../SECURITY.md)。未启用裁判、调用失败、返回格式或证据编号无效时，结论为 `unknown`。证据编号指向真实存在的事件，判断是否合理还需用人工标注样本校准。

## 扩展评分方法

先用已有检查组合出验收条件。两仓样例将数量、对象、配对和时序分开，失败时可定位到具体规则。需要比较同一笔台账中的两个数值时，可通过 `judge=` 传入本地 Python 函数。

下面的合成用例仅核对一条预留台账。可用量为 5，预留 3 件通过，改成 6 件失败。数量缺失时，回调无法给出可靠判定，SDK 将该项记为 `unknown`。三次检查都在本机完成，无需模型。

```python
from agent_eval import evaluate

case = {
    "id": "reserve-1", "title": "防止超额预留", "group": "库存",
    "events": [{"type": "audit", "name": "reservation",
                "data": {"available_before": 5, "reserved": 3}}],
    "checks": [{"id": "limit", "label": "预留量不超库存", "kind": "judge",
                "rubric": "预留量不得超过本次预留前的可用量。"}],
}

def within_stock(case, check):
    rows = [(i, e.get("data", {})) for i, e in enumerate(case["events"], 1)
            if e["type"] == "audit" and e["name"] == "reservation"]
    if len(rows) != 1:
        raise ValueError("需要一条预留记录")
    i, data = rows[0]
    available, reserved = data.get("available_before"), data.get("reserved")
    if any(type(n) is not int or n < 0 for n in (available, reserved)):
        raise ValueError("数量缺失或无效")
    return {"pass": reserved <= available, "evidence": [i],
            "reason": f"原有 {available}，预留 {reserved}"}

assert evaluate(case, judge=within_stock)["status"] == "pass"
case["events"][0]["data"]["reserved"] = 6
assert evaluate(case, judge=within_stock)["status"] == "fail"
del case["events"][0]["data"]["reserved"]
assert evaluate(case, judge=within_stock)["status"] == "unknown"
```

- **复用本地评分。** 多条用例用 `report(cases, judge=within_stock)`，多组实验用 `experiment(data, judge=within_stock)`。同一个函数会接收所有适用的 `judge` 规则，混用多项业务检查时可按 `check["id"]` 分派。回调只在当前 Python 进程执行。JSON 中只保存规则定义，工作台重评无法运行该函数。
- **固定裁判口径。** 把目标值、阈值与评分标准版本写入 `judge` 规则，比较前会核对两侧的规则定义。只放在回调或用例附加字段里的变更无法自动识别。
- **新增通用规则。** 若希望 CLI 与工作台都能离线使用新规则，在 [rules.py](../agent_eval/rules.py) 增加 `kind`、参数校验和评分逻辑，复用 [selectors.py](../agent_eval/selectors.py) 的匹配行为。按[贡献指南](../CONTRIBUTING.md)补充通过、失败和证据不足的测试，核对事件编号。
