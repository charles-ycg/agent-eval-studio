"""Read the text-only projections produced by integrations/spring-ai."""

from ..inputs import invalid
from ..messages import _from_messages


def from_spring_ai(messages, *, lang="zh"):
    """Convert SpringAiTrace.export output, linking each response to its call ID."""
    if not isinstance(messages, list) or not messages:
        raise invalid(lang, "Provide a nonempty array of Spring AI messages.", "Spring AI 轨迹须为非空消息数组")
    return _from_messages(_indexed(messages, lang), langgraph=False, lang=lang)


def _indexed(messages, lang):
    for idx, msg in enumerate(messages, 1):
        error = invalid(lang, f"Message {idx} must match the SpringAiTrace export format.",
                        f"第 {idx} 条消息不符合 SpringAiTrace 导出格式")
        if not isinstance(msg, dict):
            raise error
        kind = msg.get("messageType")
        if kind == "USER" and msg.keys() == {"messageType", "text"}:
            yield idx, {"role": "user", "content": msg["text"]}
        elif kind == "ASSISTANT" and msg.keys() == {"messageType", "text", "toolCalls"}:
            calls = msg["toolCalls"]
            if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
                raise error
            yield idx, {
                "role": "assistant",
                "content": msg["text"],
                "tool_calls": [
                    {"id": c.get("id"), "type": c.get("type"),
                     "function": {"name": c.get("name"), "arguments": c.get("arguments")}}
                    for c in calls
                ],
            }
        elif kind == "TOOL" and msg.keys() == {"messageType", "responses"}:
            replies = msg["responses"]
            if not isinstance(replies, list) or not replies:
                raise error
            for reply in replies:
                if not isinstance(reply, dict):
                    raise error
                yield idx, {"role": "tool", "tool_call_id": reply.get("id"),
                            "name": reply.get("name"), "content": reply.get("responseData")}
        else:
            raise error
