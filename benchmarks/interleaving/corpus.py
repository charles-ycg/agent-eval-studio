"""Synthetic trace labels come from the construction, independently of any checker."""

from copy import deepcopy
from itertools import combinations


# Capitals mark requests. Lowercase letters mark the corresponding receipts.
ORDERS = ("AaBb", "ABab", "ABba", "BbAa", "BAba", "BAab")
FAULTS = ("cross-ticket", "wrong-sender", "wrong-receiver", "failed-receipt",
          "repeat-request", "repeat-receipt", "reversed", "omit-request", "omit-receipt")
EVENTS = {
    "X": {"type": "tool", "name": "lookup", "agent": "router", "data": {"call_id": "q9"}},
    "Y": {"type": "result", "name": "lookup", "agent": "shipping",
          "data": {"call_id": "q9", "status": "success"}},
    "Z": {"type": "note", "name": "assign", "agent": "router"},
}
for mark, key, ticket in [("A", "c37", "T-403"), ("B", "c12", "T-815")]:
    EVENTS[mark] = {"type": "tool", "name": "assign", "agent": "router",
                    "data": {"call_id": key, "ticket": ticket}}
    EVENTS[mark.lower()] = {"type": "result", "name": "assign", "agent": "shipping",
                            "data": {"call_id": key, "ticket": ticket, "status": "success"}}


def _schedules(order):
    yield order
    for positions in combinations(range(7), 3):
        marks = list(order)
        for pos, mark in zip(positions, "XYZ"):
            marks.insert(pos, mark)
        yield "".join(marks)


def samples():
    """Yield (expected, family, trace). Only the trace goes to a checker."""
    for j, order in enumerate(ORDERS):
        for i, schedule in enumerate(_schedules(order)):
            clean = {"events": [deepcopy(EVENTS[m]) for m in schedule], "complete": True}
            yield "pass", "valid", clean

            # Two cycles per order. Rotation prevents duplicate traces after an omission.
            slot = (i - 5 * j) % 18
            target, other = ("AB", "BA")[slot % 2]
            request, receipt = schedule.index(target), schedule.index(target.lower())
            fault = FAULTS[slot // 2]
            bad = deepcopy(clean)
            events = bad["events"]
            if fault == "cross-ticket":
                events[receipt]["data"]["ticket"] = EVENTS[other]["data"]["ticket"]
            elif fault == "wrong-sender":
                events[request]["agent"] = "billing"
            elif fault == "wrong-receiver":
                events[receipt]["agent"] = "billing"
            elif fault == "failed-receipt":
                events[receipt]["data"]["status"] = "failed"
            elif fault == "reversed":
                events[request], events[receipt] = events[receipt], events[request]
            elif fault in ("repeat-request", "repeat-receipt"):
                pos = request if fault == "repeat-request" else receipt
                events.insert(pos, deepcopy(events[pos]))
            elif fault in ("omit-request", "omit-receipt"):
                del events[request if fault == "omit-request" else receipt]
            else:
                raise AssertionError(fault)
            yield "fail", fault, bad

            if slot < 12:
                field = "call_id" if slot < 6 else "ticket"
                gap = deepcopy(clean)
                del gap["events"][request if i < 18 else receipt]["data"][field]
                yield "unknown", "missing-" + field, gap
            else:
                # The same observed omission can mean a real failure or a recording gap.
                gap = deepcopy(bad if fault in ("omit-request", "omit-receipt") else clean)
                gap["complete"] = False
                yield "unknown", "partial", gap
