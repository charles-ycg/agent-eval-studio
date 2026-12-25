"""Exercise AgentScope 2.x native content blocks without calling an LLM."""
import json

from agentscope.message import (
    AssistantMsg, TextBlock, ToolCallBlock, ToolCallState, ToolResultBlock,
    ToolResultState, UserMsg,
)

from agent_eval.adapters.agentscope import from_agentscope


def run():
    messages = [
        UserMsg("QA", "查询 build-42"),
        AssistantMsg("BuildReader", [
            ToolCallBlock(id="run-1", name="get_build", input='{"build":"build-42"}',
                          state=ToolCallState.FINISHED),
            ToolResultBlock(id="run-1", name="get_build", output="通过",
                            state=ToolResultState.SUCCESS),
            TextBlock(text="构建结果为通过"),
        ]),
    ]
    events = from_agentscope(messages)
    assert events == from_agentscope([m.model_dump(mode="json") for m in messages])
    return [{"id": "AS-02", "group": "AgentScope", "title": "核对查询回执与结果",
             "events": events, "checks": [
                 {"id": "id", "kind": "same", "label": "调用与回执匹配",
                  "where": {"type": "tool"}, "then": {"type": "result"}, "path": "data.call_id"},
                 {"id": "state", "kind": "equals", "label": "工具执行成功",
                  "where": {"type": "result"}, "path": "data.state", "value": "success"},
                 {"id": "summary", "kind": "contains", "label": "报告构建结果",
                  "where": {"type": "answer"}, "path": "data.text", "value": "通过"}]}]


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
