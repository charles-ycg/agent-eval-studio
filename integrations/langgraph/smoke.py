"""Exercise actual LangGraph scheduling, message serialization and ToolNode offline."""

import json

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from agent_eval import report
from agent_eval.adapters.langgraph import from_langgraph


def check_build(build: str) -> str:
    """Look up a build in the local fixture."""
    return {"v2": "passed"}[build]


def plan(state: MessagesState):
    build = state["messages"][-1].content.split()[-1]
    call = {"name": "check_build", "args": {"build": build}, "id": "b-1", "type": "tool_call"}
    return {"messages": [AIMessage(content="", name="planner", tool_calls=[call])]}


def respond(state: MessagesState):
    outcome = state["messages"][-1].content
    return {"messages": [AIMessage(content=outcome, name="reporter")]}


def sample():
    graph = StateGraph(MessagesState)
    graph.add_node("plan", plan)
    graph.add_node("tools", ToolNode([check_build]))
    graph.add_node("respond", respond)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "tools")
    graph.add_edge("tools", "respond")
    graph.add_edge("respond", END)
    state = graph.compile().invoke({"messages": [HumanMessage(content="检查构建 v2")]})
    messages = [message.model_dump() for message in state["messages"]]
    events = from_langgraph(state)
    assert events == from_langgraph(messages)
    return [{"id": "LG-01", "group": "LangGraph", "title": "核对工具回执后答复",
             "events": events, "checks": [
                 {"id": "version", "label": "查询指定构建", "kind": "equals",
                  "where": {"type": "tool", "agent": "planner", "name": "check_build"},
                  "path": "data.arguments.build", "value": "v2"},
                 {"id": "order", "label": "收到回执后回复", "kind": "before",
                  "where": {"type": "result", "name": "check_build"},
                  "then": {"type": "answer", "agent": "reporter"}},
                 {"id": "ground", "label": "答复与回执一致", "kind": "same",
                  "where": {"type": "result"}, "then": {"type": "answer"}, "path": "data.text"},
             ]}]


if __name__ == "__main__":
    cases = sample()
    assert report(cases)["summary"]["gate"]
    print(json.dumps(cases, ensure_ascii=False, indent=2))
