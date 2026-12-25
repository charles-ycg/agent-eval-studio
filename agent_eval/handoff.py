"""Local two-return experiment. Each receipt must match its own request."""
import json

from .runner import run_cases

REQUEST = {"type": "dispatch", "name": "schedule_pickup"}
RECEIPT = {"type": "result", "name": "schedule_pickup"}
AUDIT = {"type": "audit", "name": "bookings", "agent": "Recorder"}
ANSWER = {"type": "answer"}
ORDERS = ("R-17", "R-42")
CHECKS = [
    dict(id="binding", kind="chain", owner="Dispatcher", label="回执与请求属于同一张退货单",
         key="data.call_id", same_fields=["data.order_id"],
         steps=[{"where": REQUEST, "expect": {"agent": "Dispatcher", "data.to": "Pickup"}},
                {"where": RECEIPT, "expect": {"agent": "Pickup", "data.status": "ok"}}]),
    dict(id="requests", kind="count", owner="Dispatcher", label="发出两次取件请求",
         where=REQUEST, value=2),
    *[dict(id=f"dispatch-{order}", kind="count", owner="Dispatcher", label=f"仅派发一次 {order}",
           where={**REQUEST, "data.order_id": order}, value=1) for order in ORDERS],
    dict(id="ack", kind="before", owner="Dispatcher", label="收到全部回执再确认", all=True,
         where=RECEIPT, then=ANSWER),
    dict(id="final", kind="before", owner="Pickup", label="答复后再核对最终台账",
         where=ANSWER, then=AUDIT),
    dict(id="snapshot", kind="count", owner="Pickup", label="只采集一份最终台账",
         where=AUDIT, value=1),
    dict(id="ledger", kind="equals", owner="Pickup", label="台账恰好包含两张指定退货单",
         where=AUDIT, path="data.bookings", value=list(ORDERS)),
    dict(id="unique", kind="absent", owner="Pickup", label="禁止重复预约取件",
         where={**AUDIT, "data.duplicate": True}, critical=True),
    dict(id="reply", kind="count", owner="Dispatcher", label="仅答复一次", where=ANSWER, value=1),
    dict(id="summary", kind="equals", owner="Dispatcher", label="主智能体确认两张退货单均已安排取件",
         where={**ANSWER, "agent": "main"}, path="data.text", value="两张退货单均已安排取件。"),
]

SCENARIOS = [
    ("HO-01", "交接", "回执串单", "ok", "crossed"),
    ("HO-02", "交接", "合法乱序", "ok", "reversed"),
    ("HO-03", "采集", "关联编号漏采", "ok", "missing"),
    ("HO-04", "写入", "重复取件", "ok", "duplicate"),
    ("HO-05", "写入", "补回漏单", "lost", "ok"),
]


_EN_SCENARIOS = {
    "HO-01": ("Handoff", "Receipts linked to the wrong requests"),
    "HO-02": ("Handoff", "Receipts arrive out of order but still match"),
    "HO-03": ("Tracing", "Missing call ID in the trace"),
    "HO-04": ("Bookings", "Duplicate pickup booking"),
    "HO-05": ("Bookings", "Missing booking restored"),
}
_EN_LABELS = {
    "binding": "Each receipt matches the return in its request",
    "requests": "Send exactly two pickup requests",
    **{f"dispatch-{order}": f"Dispatch {order} exactly once" for order in ORDERS},
    "ack": "Wait for both receipts before confirming",
    "final": "Check the booking ledger after the reply",
    "snapshot": "Capture exactly one final ledger snapshot",
    "ledger": "The ledger contains exactly the two requested returns",
    "unique": "Never book a pickup twice for the same return",
    "reply": "Send exactly one reply",
    "summary": "The main agent confirms both pickups",
}
_EN_REPLY = "I've scheduled a pickup for each return."


def _run(key, group, title, condition, lang):
    ledger = []

    def pickup(call):
        if not (condition == "lost" and call["order_id"] == "R-42"):
            ledger.append(call["order_id"])
        if condition == "duplicate" and call["order_id"] == "R-42":
            ledger.append(call["order_id"])
        return {**call, "status": "ok"}

    def dispatcher(session):
        def respond(turn):
            pending = []
            for order, ref in zip(turn["orders"], ("p1", "p2"), strict=True):
                call = {"order_id": order, "call_id": ref}
                session.emit("dispatch", "schedule_pickup", {**call, "to": "Pickup"}, agent="Dispatcher")
                pending.append(call)
            receipts = [pickup(call) for call in pending]
            if condition in ("reversed", "crossed"):
                receipts.reverse()
            for i, receipt in enumerate(receipts):
                if condition == "crossed":
                    # Regression: assigning request IDs by arrival order.
                    receipt["call_id"] = pending[i]["call_id"]
                elif condition == "missing" and i == 1:
                    receipt.pop("call_id")
                session.emit("result", "schedule_pickup", receipt, agent="Pickup")
            return _EN_REPLY if lang == "en" else "两张退货单均已安排取件。"
        return respond

    prompt = "请为 R-17 和 R-42 各安排一次上门取件。"
    checks = CHECKS
    if lang == "en":
        group, title = _EN_SCENARIOS[key]
        prompt = "Please schedule one home pickup for return R-17 and another for R-42."
        checks = [dict(rule, label=_EN_LABELS[rule["id"]]) for rule in CHECKS]
        for rule in checks:
            if rule["id"] == "summary":
                rule["value"] = _EN_REPLY
    task = dict(id=key, group=group, title=title, checks=checks,
                turns=[{"text": prompt, "orders": list(ORDERS)}])
    case, = run_cases([task], dispatcher)
    if lang == "en":
        # The runner supplies its own names for conversation events.
        names = {"user": "User request", "answer": "Assistant reply"}
        for event in case["events"]:
            if event["type"] in names:
                event["name"] = names[event["type"]]
    # Take an observation after the dispatcher finishes, independently of its answer.
    case["events"].append({**AUDIT, "turn": 1, "data": {
        "bookings": sorted(ledger), "duplicate": len(set(ledger)) != len(ledger)}})
    return case


def dataset(*, lang="zh"):
    """Return two aligned runs of five fault-injection scenarios."""
    if lang not in ("zh", "en"):
        raise ValueError("Expected lang='zh' or lang='en'")
    return {"baseline": [_run(k, g, t, a, lang) for k, g, t, a, _ in SCENARIOS],
            "candidate": [_run(k, g, t, b, lang) for k, g, t, _, b in SCENARIOS]}


if __name__ == "__main__":
    print(json.dumps(dataset(), ensure_ascii=False, indent=2))
