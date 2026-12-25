"""Convert recorded text Chat Completions messages, never executing any tools."""

from .inputs import invalid, loads


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def from_messages(messages, *, lang="zh"):
    """Omit system/developer instructions. Tool events describe requests, not actual writes."""
    if not isinstance(messages, list) or not messages:
        raise invalid(lang, "messages must be a nonempty array.", "messages 须为非空数组")
    return _from_messages(enumerate(messages, 1), langgraph=False, lang=lang)


def _from_messages(indexed, *, langgraph, lang="zh"):
    """Preserve source positions when one message expands into several replies."""
    events, pending, seen = [], {}, set()
    turn = 0

    def emit(kind, name, agent, **data):
        events.append({"type": kind, "name": name, "agent": agent, "turn": turn, "data": data})

    for index, msg in indexed:
        error = invalid(lang, f"Check message {index} for a valid role, text content and matching tool call IDs.",
                        f"消息 {index} 格式不支持或工具调用未配对")
        if not isinstance(msg, dict):
            raise error
        role, text = msg.get("role"), msg.get("content")
        calls, ref = msg.get("tool_calls"), msg.get("tool_call_id")
        if (role not in ("user", "assistant", "system", "developer", "tool")
                or (text is not None and not isinstance(text, str))
                or (calls is not None and (role != "assistant" or not isinstance(calls, list)))
                or (ref is not None and role != "tool")
                or msg.get("function_call") is not None or msg.get("refusal") is not None):
            raise error
        # A graph reducer can merge calls from separate branches before either receipt.
        if pending and role != "tool" and not (langgraph and role == "assistant" and calls):
            raise error
        if role in ("system", "developer"):
            if not _text(text):
                raise error
            continue
        if role == "user":
            if not _text(text):
                raise error
            turn += 1
            emit("user", "用户输入", msg.get("name", role) if langgraph else role, text=text)
        elif role == "tool":
            if (not _text(ref) or ref not in pending or not isinstance(text, str)
                    or msg.get("name", pending[ref]) != pending[ref]):
                raise error
            data = {"text": text, "call_id": ref}
            if langgraph and msg.get("status") is not None:
                data["status"] = msg["status"]
            emit("result", pending.pop(ref), role, **data)
        else:
            agent = msg.get("name")
            if agent is None:
                agent = role
            if not _text(agent) or not turn or (not calls and not _text(text)):
                raise error
            if _text(text):
                if calls:
                    emit("message", "调用前说明", agent, text=text)
                else:
                    emit("answer", "助手答复", agent, text=text)
            for call in calls or []:
                if not isinstance(call, dict) or call.get("type") != "function":
                    raise error
                ref, fn = call.get("id"), call.get("function")
                if (not _text(ref) or ref in seen or not isinstance(fn, dict)
                        or not _text(fn.get("name")) or not isinstance(fn.get("arguments"), str)):
                    raise error
                try:
                    args = loads(fn["arguments"])
                except (ValueError, RecursionError):
                    raise invalid(lang, f"Message {index} tool arguments must encode a JSON object.",
                                  f"消息 {index} 工具参数不是有效 JSON 对象") from None
                if not isinstance(args, dict):
                    raise error
                seen.add(ref)
                pending[ref] = fn["name"]
                emit("tool", fn["name"], agent, arguments=args, call_id=ref)
    if pending or not events:
        raise invalid(lang, "Include a user message and a matching reply for each tool call.",
                      "messages 存在未返回的工具调用或缺少有效事件")
    return events
