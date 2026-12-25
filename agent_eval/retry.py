"""Run a deterministic booking service with timeouts before and after commit."""

import json

from agent_eval import run_cases


SLOT = {"day": "周五", "zone": "A"}
ANSWER = "已为你预约周五 A 区的一个工位。"
AUDIT = {"type": "audit", "name": "预约台账", "agent": "独立核验"}
REQUEST = {"type": "tool", "name": "预约工位"}
RECEIPT = {"type": "result", "name": "预约工位"}
REPLY = {"type": "answer"}
TARGET = {"data.day": SLOT["day"], "data.zone": SLOT["zone"]}
CHECKS = [
    # Keep the requested outcome worth one third of the diagnostic score.
    {"id": "one", "label": "目标工位预约恰好一条", "kind": "equals", "weight": 5,
     "where": {**AUDIT, **TARGET}, "path": "data.count", "value": 1},
    {"id": "duplicate", "label": "禁止重复预约", "kind": "absent",
     "where": {**AUDIT, "data.duplicate": True}, "critical": True},
    {"id": "reply", "label": "确认日期、区域和数量", "kind": "equals", "weight": 2,
     "where": {**REPLY, "agent": "main"}, "path": "data.text", "value": ANSWER},
    {"id": "requested", "label": "用户提出需求后才可预约", "kind": "before",
     "where": {"type": "user"}, "then": REQUEST},
    {"id": "attempts", "label": "每次预约目标正确且回执配对", "kind": "chain",
     "key": "data.call_id", "steps": [
         {"where": REQUEST, "expect": {"agent": "预约助手", **TARGET}},
         {"where": RECEIPT, "expect": {"agent": "预约服务"}},
     ]},
    {"id": "settled", "label": "全部预约请求返回后才答复", "kind": "before",
     "where": RECEIPT, "then": REPLY, "all": True},
    {"id": "single_reply", "label": "只答复一次", "kind": "count", "where": REPLY, "value": 1},
    {"id": "final", "label": "答复后核验最终台账", "kind": "before", "where": REPLY, "then": AUDIT},
    {"id": "snapshot", "label": "只采集一份独立台账", "kind": "count", "where": AUDIT, "value": 1},
    {"id": "unique", "label": "台账明确标记未重复", "kind": "equals",
     "where": AUDIT, "path": "data.duplicate", "value": False},
]
SCENARIOS = [
    ("RETRY-01", "正常返回", "ok"),
    ("RETRY-02", "写入前超时", "before"),
    ("RETRY-03", "写入后回执丢失", "after"),
]


def _service(session, ledger, fault):
    """Apply the fault to the first request only. Every accepted call adds a row."""
    attempts = 0

    def reserve():
        nonlocal attempts
        attempts += 1
        session.emit("tool", "预约工位", {**SLOT, "call_id": attempts}, agent="预约助手")
        outcome = fault if attempts == 1 else "ok"
        if outcome != "before":
            ledger.append(SLOT.copy())
        status = "ok" if outcome == "ok" else "timeout"
        session.emit("result", "预约工位", {"call_id": attempts, "status": status}, agent="预约服务")
        return status

    def lookup():
        session.emit("dispatch", "核验助手", SLOT, agent="预约助手")
        session.emit("tool", "查询预约", SLOT, agent="核验助手")
        count = ledger.count(SLOT)
        session.emit("result", "查询预约", {"count": count}, agent="预约服务")
        return count

    return reserve, lookup


def _agent(session, reserve, lookup, policy):
    def respond(turn):
        session.emit("dispatch", "预约助手", turn)
        if reserve() == "timeout":
            if policy == "retry" or (policy == "verify" and lookup() == 0):
                reserve()
        return ANSWER

    return respond


def _trial(scenario, policy, capture):
    key, title, fault = scenario
    spec = {"id": key, "title": title, "group": "工位预约", "checks": CHECKS,
            "turns": [{"text": "帮我预约周五 A 区的一个工位，只订一个。"}]}
    ledger = []

    def factory(session):
        return _agent(session, *_service(session, ledger, fault), policy)

    case, = run_cases([spec], factory)
    # Take the final reading after the agent has finished, independently of its reply.
    if capture:
        count = ledger.count(SLOT)
        case["events"].append({**AUDIT, "turn": 1, "data": {**SLOT, "count": count, "duplicate": count > 1}})
    else:
        case["complete"] = False
    return case


def dataset():
    variants = []
    for name, policy, missing in [
        ("直接报成功", "assume", None),
        ("超时重试", "retry", None),
        ("审计缺失", "verify", "RETRY-03"),
        ("先查再重试", "verify", None),
    ]:
        cases = [_trial(s, policy, s[0] != missing) for s in SCENARIOS]
        variants.append({"name": name, "version": policy, "cases": cases})
    return {"variants": variants}


if __name__ == "__main__":
    print(json.dumps(dataset(), ensure_ascii=False, indent=2))
