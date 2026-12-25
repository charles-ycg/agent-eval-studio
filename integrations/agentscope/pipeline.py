"""Execute a real AgentScope 1.x pipeline with deterministic, local agents."""
import asyncio
import json

from agentscope.agent import AgentBase
from agentscope.message import Msg, ToolResultBlock, ToolUseBlock
from agentscope.pipeline import sequential_pipeline

from agent_eval.adapters.agentscope import from_agentscope


async def run(use_requested_build):
    messages = [Msg("QA", "查询 build-42", "user")]

    class Planner(AgentBase):
        async def reply(self, msg):
            build = msg.get_text_content().split()[-1] if use_requested_build else "latest"
            call = ToolUseBlock(type="tool_use", id="run-1", name="get_build", input={"build": build})
            request = Msg("Planner", [call], "assistant")
            messages.append(request)
            return request

    class BuildReader(AgentBase):
        async def reply(self, msg):
            call, = msg.get_content_blocks("tool_use")
            status = {"build-42": "通过", "latest": "失败"}[call["input"]["build"]]
            receipt = ToolResultBlock(type="tool_result", id=call["id"], name=call["name"], output=status)
            result = Msg("BuildReader", [receipt], "system")
            messages.append(result)
            return result

    class Reporter(AgentBase):
        async def reply(self, msg):
            receipt, = msg.get_content_blocks("tool_result")
            return Msg("Reporter", "构建结果为" + receipt["output"], "assistant")

    reply = await sequential_pipeline([Planner(), BuildReader(), Reporter()], messages[0])
    messages.append(reply)
    events = from_agentscope(messages)
    assert events == from_agentscope([m.to_dict() for m in messages])
    return [{
        "id": "AS-01", "group": "AgentScope", "title": "按用户指定构建号查询",
        "events": events, "checks": [
            {"id": "build", "kind": "equals", "label": "查询指定版本",
             "where": {"agent": "Planner", "type": "tool", "name": "get_build"},
             "path": "data.arguments.build", "value": "build-42"},
            {"id": "order", "kind": "before", "label": "取得回执后再总结",
             "where": {"agent": "BuildReader", "type": "result"},
             "then": {"agent": "Reporter", "type": "answer"}},
            {"id": "answer", "kind": "equals", "label": "正确报告构建状态",
             "where": {"agent": "Reporter", "type": "answer"},
             "path": "data.text", "value": "构建结果为通过"},
        ],
    }]


async def main():
    return {"baseline": await run(False), "candidate": await run(True)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2, ensure_ascii=False))
