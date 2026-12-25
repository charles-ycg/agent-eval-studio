"""Read the text-only projections produced by integrations/spring-ai."""

from ..messages import from_messages


def from_spring_ai(messages):
    """Convert SpringAiTrace.export output, linking each response to its call ID."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("Spring AI 轨迹须为非空消息数组")
    normalized = []
    for idx, msg in enumerate(messages, 1):
        error = f"第 {idx} 条消息不符合 SpringAiTrace 导出格式"
        if not isinstance(msg, dict):
            raise ValueError(error)
        kind = msg.get("messageType")
        if kind == "USER" and msg.keys() == {"messageType", "text"}:
            normalized.append({"role": "user", "content": msg["text"]})
        elif kind == "ASSISTANT" and msg.keys() == {"messageType", "text", "toolCalls"}:
            calls = msg["toolCalls"]
            if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
                raise ValueError(error)
            normalized.append({
                "role": "assistant",
                "content": msg["text"],
                "tool_calls": [
                    {"id": c.get("id"), "type": c.get("type"),
                     "function": {"name": c.get("name"), "arguments": c.get("arguments")}}
                    for c in calls
                ],
            })
        elif kind == "TOOL" and msg.keys() == {"messageType", "responses"}:
            replies = msg["responses"]
            if not isinstance(replies, list) or not replies:
                raise ValueError(error)
            for reply in replies:
                if not isinstance(reply, dict):
                    raise ValueError(error)
                normalized.append({"role": "tool", "tool_call_id": reply.get("id"),
                                   "name": reply.get("name"), "content": reply.get("responseData")})
        else:
            raise ValueError(error)
    return from_messages(normalized)
