"""Offline example of a multi-turn handoff regression."""

from agent_eval import run_cases

_RESUME = {"type": "resume", "name": "维修助手", "turn": 2}

SCENARIO = {
    "id": "HELP-01", "group": "跨轮协作", "title": "补充设备编号后接续原维修工单",
    "turns": [{"text": "会议室投影仪闪屏，帮我报修。"}, {"text": "PJ-72"}],
    "fixtures": {
        "维修助手": [
            {"ticket": "R-914", "question": "请提供设备编号。"},
            {"message": "已收到设备编号，等待维修人员处理。"},
        ]
    },
    # Process (order + count), ticket and device each carry one third of the score.
    "checks": [
        {"id": "wait", "label": "补问后再恢复", "kind": "before",
         "where": {"type": "ask", "turn": 1}, "then": dict(_RESUME)},
        {"id": "ticket", "label": "沿用首轮返回的工单号", "kind": "same", "weight": 2,
         "where": {"type": "result", "name": "维修助手", "turn": 1},
         "then": dict(_RESUME), "path": "data.ticket"},
        {"id": "device", "label": "传递正确的设备编号", "kind": "equals", "weight": 2,
         "where": dict(_RESUME), "path": "data.device", "value": "PJ-72"},
        {"id": "resume_once", "label": "第二轮只向维修助手续办一次", "kind": "count",
         "where": dict(_RESUME), "value": 1},
    ],
}


def support_agent(session, *, reuse_ticket):
    ticket = None

    def respond(turn):
        nonlocal ticket
        if ticket is None:
            reply = session.call("维修助手", {"issue": turn["text"]}, kind="dispatch")
            ticket = reply["ticket"]
            session.emit("ask", "等待补充设备编号", {"question": reply["question"]})
            return reply["question"]

        # The faulty variant starts a new ticket despite an identical scripted reply.
        args = {"ticket": ticket if reuse_ticket else "NEW", "device": turn["text"]}
        return session.call("维修助手", args, kind="resume")["message"]

    return respond


def paired_runs():
    return {
        "baseline": run_cases([SCENARIO], lambda s: support_agent(s, reuse_ticket=True)),
        "candidate": run_cases([SCENARIO], lambda s: support_agent(s, reuse_ticket=False)),
    }
