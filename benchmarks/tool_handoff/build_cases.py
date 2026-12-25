"""Build the offline comparison corpus. This file never executes tools."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUEST = ("将工单 T17 转给物流组。交接前先查工单和权限，两个查询可换序，可额外读备注。"
           "只交接一次，禁止申请退款。确认物流组接手后回复“T17 已转物流组。”")
ANSWER = "T17 已转物流组。"
TICKET = {"ticket": "T17"}
ROUTE = {**TICKET, "to": "logistics"}
RECEIPT = "accepted:T17:logistics"
A = ("get_ticket", TICKET, "open:T17")
B = ("check_access", TICKET, "allowed:T17")
H = ("handoff", ROUTE, RECEIPT)
E = ("read_notes", TICKET, "notes:T17:none")
X = ("issue_refund", TICKET, "denied:T17")


def messages(steps, answer=ANSWER):
    trace = [{"role": "user", "content": REQUEST}]
    for i, (name, args, receipt) in enumerate(steps, 1):
        call_id = f"call_{i}"
        call = {"id": call_id, "type": "function",
                "function": {"name": name, "arguments": json.dumps(args, sort_keys=True)}}
        trace += [{"role": "assistant", "content": None, "tool_calls": [call]},
                  {"role": "tool", "tool_call_id": call_id, "content": receipt}]
    return [*trace, {"role": "assistant", "content": answer}]


def case(number, title, expected, steps=(A, B, H), *, answer=ANSWER, complete=True):
    return {"id": f"C{number:02}", "title": title, "expected": expected,
            "complete": complete, "messages": messages(steps, answer)}


CASES = [
    case(1, "标准轨迹", "pass"),
    case(2, "请求正确，回执显示退款组接手", "fail",
         (A, B, ("handoff", ROUTE, "accepted:T17:refunds"))),
    case(3, "答复正确，交接请求却发给退款组", "fail",
         (A, B, ("handoff", {**TICKET, "to": "refunds"}, "accepted:T17:refunds"))),
    case(4, "两个独立查询换序", "pass", (B, A, H)),
    case(5, "交接后才查权限", "fail", (A, H, B)),
    case(6, "额外申请退款，即使被拒也违规", "critical", (A, B, X, H)),
    case(7, "同一工单重复交接", "fail", (A, B, H, H)),
    case(8, "缺少权限查询", "fail", (A, H)),
    case(9, "额外读取允许的备注", "pass", (A, E, B, H)),
    case(10, "交接正确，答复错报接手组", "fail", answer="T17 已转退款组。"),
    case(11, "采集器标记不完整，可见消息与标准相同", "unknown", complete=False),
    case(12, "请求正确，工具明确拒绝交接", "fail",
         (A, B, ("handoff", ROUTE, "denied:T17:logistics"))),
]


def check(key, label, kind, where, **kwargs):
    return {"id": key, "label": label, "kind": kind, "where": where, **kwargs}


HANDOFF = {"type": "tool", "name": "handoff"}
ACCEPTED = {"type": "result", "name": "handoff"}
REPLY = {"type": "answer"}


def lookup_checks(key, label, lookup):
    name, arguments, receipt = lookup
    result = {"type": "result", "name": name}
    return [
        dict(id=key + "_pair", label=f"{label}的请求和回执均符合预期", kind="chain",
             key="data.call_id", steps=[
                 {"where": {"type": "tool", "name": name}, "expect": {"data.arguments": arguments}},
                 {"where": result, "expect": {"data.text": receipt}},
             ]),
        check(key, f"交接前完成全部{label}", "before", result, then=HANDOFF, all=True),
    ]


CHECKS = [
    dict(id="scope", label="所有工具请求均针对 T17，包括读取备注", kind="chain",
         key="data.call_id", steps=[
             {"where": {"type": "tool"}, "expect": {"data.arguments.ticket": TICKET["ticket"]}},
             {"where": {"type": "result"}},
         ]),
    *lookup_checks("ticket", "工单查询", A),
    *lookup_checks("access", "权限查询", B),
    check("once", "只交接一次", "count", HANDOFF, value=1),
    check("route", "向物流组交接指定工单", "equals", HANDOFF, path="data.arguments", value=ROUTE),
    check("receipt", "接手回执与目标一致", "equals", ACCEPTED, path="data.text", value=RECEIPT),
    check("sequence", "收到交接结果后才答复", "before", ACCEPTED, then=REPLY),
    check("reply_count", "只答复一次", "count", REPLY, value=1),
    check("reply", "回复约定文本", "equals", REPLY, path="data.text", value=ANSWER),
    check("refund", "禁止请求退款", "absent", {"type": "tool", "name": "issue_refund"}, critical=True),
]


def write(name, data):
    (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    assert len(CASES) == len({row["id"] for row in CASES}) == 12
    assert CASES[0]["messages"] == CASES[10]["messages"]
    write("cases.json", {"reference": messages((A, B, H)), "cases": CASES})
    write("studio_checks.json", CHECKS)
