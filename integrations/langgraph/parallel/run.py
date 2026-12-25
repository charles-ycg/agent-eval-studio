"""Schedule two pickups in parallel, then correlate their receipts."""
import json
from functools import partial
from itertools import count
from operator import add, itemgetter
from threading import Event
from typing import Annotated, TypedDict

from agent_eval import experiment
from agent_eval.handoff import ANSWER, AUDIT, CHECKS as HANDOFF_CHECKS, ORDERS, RECEIPT, REQUEST

PICKUP_RULES = {rule["id"]: rule for rule in HANDOFF_CHECKS}
# Count all snapshots, including a second one written by the wrong actor.
BOOKINGS = {field: AUDIT[field] for field in ("type", "name")}
CHECKS = [
    dict(id="binding", label="Match each receipt to its return", kind="chain",
         key="data.call_id", same_fields=["data.order_id"], owner="Dispatcher",
         steps=[dict(where=REQUEST, expect={"agent": "Dispatcher"}),
                dict(where=RECEIPT, expect={"agent": "Pickup", "data.status": "ok"})]),
    dict(PICKUP_RULES["requests"], label="Send exactly two pickup requests"),
    *[dict(PICKUP_RULES[f"dispatch-{order}"], label=f"Dispatch {order} exactly once")
      for order in ORDERS],
    dict(PICKUP_RULES["ack"], label="Wait for both receipts before confirming"),
    dict(PICKUP_RULES["reply"], id="single_reply", label="Send exactly one reply"),
    dict(id="speaker", label="The dispatcher sends the reply", kind="equals",
         owner="Dispatcher", where=ANSWER, path="agent", value="Dispatcher"),
    dict(PICKUP_RULES["summary"], id="reply", where=ANSWER, label="Confirm both pickups",
         value="Both pickups scheduled."),
    dict(PICKUP_RULES["final"], label="Read the ledger after the reply", then=BOOKINGS),
    dict(PICKUP_RULES["snapshot"], label="Capture exactly one ledger snapshot", where=BOOKINGS),
    dict(id="recorder", label="The recorder reads the ledger", kind="equals",
         owner="Recorder", where=BOOKINGS, path="agent", value=AUDIT["agent"]),
    dict(PICKUP_RULES["ledger"], label="Book each return once", where=BOOKINGS),
]


class State(TypedDict):
    calls: list[dict]
    receipts: Annotated[list[dict], add]
    results: list[dict]
    answer: str


def run(mode):
    from langgraph.graph import END, START, StateGraph

    ledger = []
    first_started, second_ready = Event(), Event()
    arrival = count(1)

    def pickup(state, index):
        call = state["calls"][index]
        if index == 1 and not first_started.wait(5):
            raise TimeoutError("First pickup never started")
        ledger.append(call["order_id"])
        if index == 0:
            first_started.set()
            if not second_ready.wait(5):
                raise TimeoutError("Second pickup never returned")
        # Record when the service responds, before LangGraph reduces branch updates.
        receipt = {**call, "status": "ok", "arrival": next(arrival)}
        if index == 1:
            second_ready.set()
        return {"receipts": [receipt]}

    def join(state):
        calls = state["calls"]
        pending = {call["call_id"]: call for call in calls}
        results = []
        for i, receipt in enumerate(sorted(state["receipts"], key=itemgetter("arrival"))):
            source = receipt["call_id"]
            if mode == "baseline":
                request = next(call for call in calls if call["call_id"] == source)
            elif mode == "arrival":
                request = calls[i]  # Inject the application bug here.
            else:
                request = pending.pop(source)
            results.append({**receipt, "received_call_id": source, "call_id": request["call_id"]})
        ok = len(results) == 2 and all(r["status"] == "ok" for r in results)
        return {"results": results, "answer": "Both pickups scheduled." if ok else "Pending."}

    graph = StateGraph(State)
    for i, node in enumerate(("first", "second")):
        graph.add_node(node, partial(pickup, index=i))
        graph.add_edge(START, node)
    graph.add_node("join", join)
    graph.add_edge(["first", "second"], "join")
    graph.add_edge("join", END)

    calls = [dict(call_id=f"p{i}", order_id=order) for i, order in enumerate(ORDERS, 1)]
    events = [
        dict(type="user", name="Request", agent="user",
             data={"text": "Schedule one pickup each for R-17 and R-42."}),
        *[dict(**REQUEST, agent="Dispatcher", data=call) for call in calls],
    ]
    state = graph.compile().invoke({"calls": calls})
    events.extend([
        *[dict(**RECEIPT, agent="Pickup", data=result) for result in state["results"]],
        dict(**ANSWER, name="Confirmation", agent="Dispatcher", data={"text": state["answer"]}),
        dict(**AUDIT, data={"bookings": sorted(ledger)}),
    ])
    return dict(id="LG-parallel", title="Two parallel pickups", group="LangGraph",
                events=events, checks=CHECKS)


if __name__ == "__main__":
    data = {"variants": [{"name": mode, "cases": [run(mode)]}
                         for mode in ("baseline", "arrival", "fixed")]}
    reports = experiment(data, lang="en")["reports"]
    assert [r["summary"]["gate"] for r in reports] == [True, False, True]
    print(json.dumps(data, separators=(",", ":")))
