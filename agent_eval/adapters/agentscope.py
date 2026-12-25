"""Translate completed AgentScope text messages without importing its SDK."""

from copy import deepcopy

from ..inputs import invalid, loads, validate_json


def _as_dict(msg, lang):
    if isinstance(msg, dict):
        return msg
    if callable(getattr(msg, "model_dump", None)):
        return msg.model_dump(mode="json")
    if callable(getattr(msg, "to_dict", None)):
        return msg.to_dict()
    raise invalid(lang, "Provide AgentScope Msg objects or dictionaries.", "仅支持 AgentScope Msg 或其字典表示")


def _output(content, lang):
    if isinstance(content, str):
        return content
    if isinstance(content, list) and all(
        isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
        for part in content
    ):
        return "\n".join(part["text"] for part in content)
    raise invalid(lang, "Use text or an array of text blocks for AgentScope content.",
                  "AgentScope 工具输出须为文本或文本块列表")


def from_agentscope(messages, *, lang="zh"):
    """Return ordered user/message/tool/result/answer events for a complete trace."""
    if not isinstance(messages, (list, tuple)) or not messages:
        raise invalid(lang, "Provide a nonempty array of AgentScope messages.", "AgentScope 消息须为非空数组")
    events, pending, seen = [], {}, set()
    turn = 0
    for index, item in enumerate(messages, 1):
        msg = _as_dict(item, lang)
        error = invalid(lang, f"Check AgentScope message {index} for valid content and matching tool call IDs.",
                        f"AgentScope 消息 {index} 内容无效或工具调用未配对")
        if not isinstance(msg, dict):
            raise error
        role, agent, blocks = msg.get("role"), msg.get("name"), msg.get("content")
        if role not in ("user", "assistant", "system") or not isinstance(agent, str) or not agent.strip():
            raise error
        if isinstance(blocks, str):
            blocks = [{"type": "text", "text": blocks}]
        if not isinstance(blocks, list) or not blocks or not all(isinstance(b, dict) for b in blocks):
            raise error
        if role == "user":
            text = _output(blocks, lang)
            if pending or not text.strip():
                raise error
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
                raise error
            if kind == "text":
                text = block.get("text")
                if not isinstance(text, str) or not text.strip():
                    raise error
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
                    raise error
                if kind in ("tool_use", "tool_call"):
                    if ref in seen or role != "assistant" or block.get("state", "finished") != "finished":
                        raise error
                    args = block.get("input")
                    try:
                        if isinstance(args, str):
                            args = loads(args)
                        else:
                            validate_json(args)
                    except (ValueError, TypeError, RecursionError):
                        raise invalid(lang, f"Provide valid JSON tool arguments in AgentScope message {index}.",
                                      f"AgentScope 消息 {index} 工具参数不是有效 JSON") from None
                    if not isinstance(args, dict):
                        raise error
                    pending[ref] = name
                    seen.add(ref)
                    event = "tool"
                    data = {"call_id": ref, "arguments": deepcopy(args)}
                elif kind == "tool_result":
                    if pending.pop(ref, None) != name or block.get("state") not in (
                        None, "success", "error", "interrupted", "denied"
                    ):
                        raise error
                    event = "result"
                    data = {"call_id": ref, "text": _output(block.get("output"), lang)}
                else:
                    raise error
                if "state" in block:
                    data["state"] = block["state"]
            events.append(dict(type=event, name=name, agent=agent, turn=turn, data=data))
    if pending or not turn:
        raise invalid(lang, "Include a user message and matching tool results in the AgentScope trace.",
                      "AgentScope 轨迹无用户输入或工具调用缺少回执")
    return events
