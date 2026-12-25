"""Normalize completed LangGraph chat histories without importing LangGraph."""

from ..inputs import compact_json, validate_json
from ..messages import _from_messages


def _content(value):
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        raise ValueError("LangGraph 需要文本消息")
    parts = []
    for block in value:
        if isinstance(block, dict) and block.get("type") == "text":
            block = block.get("text")
        if not isinstance(block, str):
            raise ValueError("LangGraph 仅支持文本内容块")
        parts.append(block)
    return "".join(parts)


def from_langgraph(state):
    """Convert invoke() state or a list of message objects / model_dump() dicts.

    A transfer tool is a request. Only a later named message can show that
    another agent actually responded. Never infer dispatch from a tool name.
    """
    if isinstance(state, dict) and state.get("__interrupt__"):
        raise ValueError("LangGraph 运行暂停，不能作为完整轨迹")
    history = state.get("messages") if isinstance(state, dict) else state
    if not isinstance(history, list) or not history:
        raise ValueError("需要 LangGraph messages 列表")
    messages = []
    for i, raw in enumerate(history, 1):
        error = f"LangGraph 第 {i} 条消息格式无效"
        msg = raw.model_dump() if callable(getattr(raw, "model_dump", None)) else raw
        if not isinstance(msg, dict) or msg.get("type") not in ("human", "ai", "tool", "system"):
            raise ValueError(error)
        kind = msg["type"]
        if kind == "system":
            continue
        name = msg.get("name")
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError(error)
        role = {"human": "user", "ai": "assistant", "tool": "tool"}[kind]
        text = _content(msg.get("content"))
        item = {"role": role, "content": text}
        if name is not None:
            item["name"] = name
        calls = msg.get("tool_calls", [])
        extra = msg.get("additional_kwargs", {})
        if (not isinstance(calls, list) or not isinstance(extra, dict)
                or msg.get("invalid_tool_calls") or extra.get("function_call")
                or (extra.get("tool_calls") and not calls)
                or (calls and kind != "ai")):
            raise ValueError(error)
        if kind == "tool":
            item["tool_call_id"] = msg.get("tool_call_id")
            status = msg.get("status")
            if status not in (None, "success", "error"):
                raise ValueError(error)
            item["status"] = status
        for call in calls:
            if (not isinstance(call, dict) or call.get("type", "tool_call") != "tool_call"
                    or not isinstance(call.get("args"), dict)):
                raise ValueError(error)
            validate_json(call["args"])
            fn = {"name": call.get("name"), "arguments": compact_json(call["args"])}
            item.setdefault("tool_calls", []).append(
                {"id": call.get("id"), "type": "function", "function": fn})
        messages.append(item)

    return _from_messages(messages, langgraph=True)
