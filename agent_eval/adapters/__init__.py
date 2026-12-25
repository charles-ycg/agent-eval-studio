"""Convert a single, explicit trace format. Decoders use only the standard library."""

from ..messages import from_messages
from .agentscope import from_agentscope
from .langgraph import from_langgraph
from .spring_ai import from_spring_ai

_DECODERS = {
    "messages": from_messages,
    "langgraph": from_langgraph,
    "agentscope": from_agentscope,
    "spring_ai": from_spring_ai,
}


def convert(framework, messages):
    if not isinstance(framework, str) or framework not in _DECODERS:
        raise ValueError("不支持的轨迹类型")
    return _DECODERS[framework](messages)


def normalize_case(case):
    if not isinstance(case, dict):
        raise ValueError("用例须为对象")
    formats = ["events", *_DECODERS]
    present = [key for key in formats if key in case]
    if len(present) != 1:
        raise ValueError("请仅提供一种轨迹格式，支持 " + " / ".join(formats))
    key = present[0]
    if key == "events":
        return case
    normalized = case.copy()
    normalized["events"] = convert(key, normalized.pop(key))
    return normalized
