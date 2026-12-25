# LangGraph 消息接入

本页演示从 `messages` 提取事件。要验证多个分支在汇合时有没有串单，运行[双分支实验](parallel/README.md)。

从完整的一次图调用中读取事件，支持 `StateGraph.invoke()` 返回的状态、消息对象列表，以及 `[m.model_dump() for m in state["messages"]]`。适配器本身只依赖 Python 标准库。已经导出的消息可在没有 LangGraph 的机器上重评。

```python
from agent_eval import evaluate
from agent_eval.adapters.langgraph import from_langgraph

# app 是已编译的图，inputs 是业务输入
state = app.invoke(inputs)
case = {
    "id": "LG-02", "title": "客服助手回复", "group": "示例",
    "events": from_langgraph(state),
    "checks": [{"id": "owner", "label": "由客服答复", "kind": "exists",
                "where": {"type": "answer", "agent": "support"}}],
}
print(evaluate(case))
```

## 离线验证

在项目根目录的独立 Python 环境执行。首条命令安装公开框架，后续步骤无需模型密钥。示例通过真实 StateGraph 调度规划节点、ToolNode 和答复节点，规划与答复采用确定性 Python 函数，工具查询本地样本。

```sh
python -m pip install 'langgraph>=1,<2' 'langchain-core>=1,<2'
mkdir -p runs
python -m integrations.langgraph.smoke > runs/langgraph.json
python -m agent_eval score runs/langgraph.json --gate
```

## 并行分支与消息顺序

[MessagesState](https://docs.langchain.com/oss/python/langgraph/graph-api#working-with-messages-in-graph-state) 会合并多个节点写入的消息。实测 LangGraph 1.3.6 的两个并行节点分别产生带调用的 AIMessage，各自由 ToolNode 执行。以下顺序可直接导入，工具回执按 [tool_call_id](https://docs.langchain.com/oss/python/langchain/messages) 关联。

```text
Human → AI(a) → AI(b) → Tool(b) → Tool(a) → AI(答复)
```

- 同轮还有待回执的调用时，允许继续记录带工具调用的 AIMessage。纯文本答复和下一轮用户输入须等所有回执到齐。缺少回执、重复调用 ID、回执名称不符都会拒绝导入。
- 事件顺序沿用导出的消息列表。需要测服务实际完成顺序时，在服务端采集序号或时间，再导入有序 `events`。
- 以上并发规则仅用于用例的 `langgraph` 字段。文本 Chat Completions 的 `messages` 字段仍要求同一条助手消息发起的调用全部返回后才能继续对话。两种格式都把具名助手的 `name` 写入说明、请求和答复事件的 `agent`，未命名时使用 `assistant`。

## 证据边界

优先传入完整状态。导出消息数组前，先确认图已结束且没有待处理的 `__interrupt__`。仅凭消息数组无法识别已被丢弃的中断信息。

- HumanMessage 开启新轮次。AIMessage 的 name 作为发起方，没有名称时使用 assistant。工具请求记录在 tool 事件中，name 为函数名，参数在 data.arguments。
- ToolMessage 按 tool_call_id 关联请求，保留回执出现顺序和可用的 data.status。只看 result 事件存在无法证明业务成功，请按需检查成功状态和业务字段。
- 明确指定 name 并启用完整消息历史。对于 Swarm 和 Supervisor，`transfer_to_*` 是工具请求；验证接手方时还应断言其后续同轮发言或工具调用。若框架只导出汇总消息，缺少的内部事件无法还原。
- 文本消息及纯文本内容块可用。适配器忽略系统消息，不导出模型内部元数据。遇到中断、未配对调用、同一历史中的重复调用 ID、非文本内容块或流式分片会拒绝转换。多个独立会话应分开评测。对确认存在截断的日志请标记 `complete: false`，避免在缺少观测时将“未发现”判为通过。

参考 [LangChain 消息类型](https://docs.langchain.com/oss/python/langchain/messages)、[LangGraph Swarm](https://github.com/langchain-ai/langgraph-swarm-py) 和 [LangGraph Supervisor](https://github.com/langchain-ai/langgraph-supervisor-py)。
