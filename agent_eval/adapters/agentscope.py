"""Translate completed AgentScope text messages without importing its SDK."""

from copy import deepcopy

from ..inputs import loads, validate_json


def _as_dict(msg):
    if isinstance(msg, dict):
        return msg
    if callable(getattr(msg, "model_dump", None)):
        return msg.model_dump(mode="json")
    if callable(getattr(msg, "to_dict", None)):
        return msg.to_dict()
    raise ValueError("仅支持 AgentScope Msg 或其字典表示")


def _output(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list) and all(
        isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
        for part in content
    ):
        return "\n".join(part["text"] for part in content)
    raise ValueError("AgentScope 工具输出须为文本或文本块列表")


def from_agentscope(messages):
    """Return ordered user/message/tool/result/answer events for a complete trace."""
    if not isinstance(messages, (list, tuple)) or not messages:
        raise ValueError("AgentScope 消息须为非空数组")
    events, pending, seen = [], {}, set()
    turn = 0
    for index, item in enumerate(messages, 1):
        msg = _as_dict(item)
        error = f"AgentScope 消息 {index} 内容无效或工具调用未配对"
        if not isinstance(msg, dict):
            raise ValueError(error)
        role, agent, blocks = msg.get("role"), msg.get("name"), msg.get("content")
        if role not in ("user", "assistant", "system") or not isinstance(agent, str) or not agent.strip():
            raise ValueError(error)
        if isinstance(blocks, str):
            blocks = [{"type": "text", "text": blocks}]
        if not isinstance(blocks, list) or not blocks or not all(isinstance(b, dict) for b in blocks):
            raise ValueError(error)
        if role == "user":
            text = _output(blocks)
            if pending or not text.strip():
                raise ValueError(error)
            turn += 1
            events.append(dict(type="user", name="用户输入", agent=agent, turn=turn,
                               data={"text": text}))
            continue

        blocks = [b for b in blocks if b.get("type") != "thinking"]
        parts = []
        last_call = max((i for i, b in enumerate(blocks)
                         if b.get("type") in ("tool_use", "tool_call")), default=-1)
        for offset, block in enumerate(blocks):
            kind = block.get("type")
            if role == "system" and kind == "text":
                continue
            if not turn:
                raise ValueError(error)
            if kind == "text":
                text = block.get("text")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError(error)
                parts.append(text)
                if offset + 1 < len(blocks) and blocks[offset + 1].get("type") == "text":
                    continue
                intermediate = pending or offset < last_call
                event = "message" if intermediate else "answer"
                name = "助手说明" if intermediate else "助手答复"
                data = {"text": "\n".join(parts)}
                parts.clear()
            else:
                ref, name = block.get("id"), block.get("name")
                if not all(isinstance(v, str) and v.strip() for v in (ref, name)):
                    raise ValueError(error)
                if kind in ("tool_use", "tool_call"):
                    if ref in seen or role != "assistant" or block.get("state", "finished") != "finished":
                        raise ValueError(error)
                    args = block.get("input")
                    try:
                        if isinstance(args, str):
                            args = loads(args)
                        else:
                            validate_json(args)
                    except (ValueError, TypeError, RecursionError):
                        raise ValueError(f"AgentScope 消息 {index} 工具参数不是有效 JSON") from None
                    if not isinstance(args, dict):
                        raise ValueError(error)
                    pending[ref] = name
                    seen.add(ref)
                    event = "tool"
                    data = {"call_id": ref, "arguments": deepcopy(args)}
                elif kind == "tool_result":
                    if pending.pop(ref, None) != name or block.get("state") not in (
                        None, "success", "error", "interrupted", "denied"
                    ):
                        raise ValueError(error)
                    event = "result"
                    data = {"call_id": ref, "text": _output(block.get("output"))}
                else:
                    raise ValueError(error)
                if "state" in block:
                    data["state"] = block["state"]
            events.append(dict(type=event, name=name, agent=agent, turn=turn, data=data))
    if pending or not turn:
        raise ValueError("AgentScope 轨迹无用户输入或工具调用缺少回执")
    return events
