"""Export synthetic single-agent GUI retries with an independent write ledger."""

import json

TARGET = "draft-A"
INTENT = "add-draft-A"
REQUEST = {"type": "tool", "name": "click"}
RECEIPT = {"type": "result", "name": "click"}
ACCEPTED = {**RECEIPT, "data.guard": "accepted"}
WRITE = {"type": "audit", "name": "write", "agent": "Verifier"}
SNAPSHOT = {"type": "audit", "name": "snapshot", "agent": "Verifier"}
ANSWER = {"type": "answer"}

CHECKS = [
    {"id": "attempts", "label": "Bind each click to its guard result",
     "kind": "chain", "key": "data.call_id", "same_fields": ["data.intent_id"],
     "steps": [{"where": REQUEST, "expect": {"data.intent_id": INTENT}},
               {"where": RECEIPT, "expect": {"data.intent_id": INTENT}}]},
    {"id": "binding", "label": "Bind each write to an accepted attempt",
     "kind": "chain", "key": "data.call_id", "same_fields": ["data.intent_id"],
     "steps": [{"where": ACCEPTED}, {"where": WRITE}]},
    {"id": "only_one", "label": "Exactly one independently observed write",
     "kind": "count", "where": WRITE, "value": 1},
    {"id": "target", "label": "The observed write targets the requested draft",
     "kind": "equals", "where": WRITE, "path": "data.object", "value": TARGET},
    {"id": "settled", "label": "Wait for guard results before reply",
     "kind": "before", "where": RECEIPT, "then": ANSWER, "all": True},
    {"id": "written_before_reply", "label": "Confirm only after the write",
     "kind": "before", "where": WRITE, "then": ANSWER, "all": True},
    {"id": "final", "label": "Read final state independently after reply",
     "kind": "before", "where": ANSWER, "then": SNAPSHOT},
    {"id": "snapshot", "label": "One final snapshot",
     "kind": "count", "where": SNAPSHOT, "value": 1},
    {"id": "count", "label": "Final target count equals one",
     "kind": "equals", "where": SNAPSHOT, "path": "data.target_count", "value": 1},
]


def trial(key, title, actions, *, capture=True):
    # Each toy run begins with an empty app. None represents a rejected click.
    events = [{"type": "user", "name": "task", "data": {"text": "Add draft A once."}}]
    ledger = []
    for number, changed_object in enumerate(actions, 1):
        ids = {"intent_id": INTENT, "call_id": f"attempt-{number}"}
        events.append({**REQUEST, "agent": "Agent", "data": {**ids}})
        accepted = changed_object is not None
        events.append({**RECEIPT, "agent": "Guard",
                       "data": {**ids, "guard": "accepted" if accepted else "rejected"}})
        if accepted:
            # The app's write is separate from the guard result and agent's claim.
            record = {**ids, "object": changed_object}
            ledger.append(record)
            if capture:
                events.append({**WRITE, "data": record.copy()})
    events.append({**ANSWER, "name": "confirmation", "agent": "Agent", "data": {"text": "Done."}})
    if capture:
        events.append({**SNAPSHOT, "data": {
            "target_count": sum(row["object"] == TARGET for row in ledger)}})
    return {"id": key, "title": title, "group": "GUI guard replay",
            "complete": capture, "events": events, "checks": CHECKS}


def dataset():
    return [
        trial("GUI-01", "Rejected click then correct write", [None, TARGET]),
        trial("GUI-02", "Rejected click then unrelated write", [None, "toggle-B"]),
        trial("GUI-03", "Rejected click without recovery", [None]),
        trial("GUI-04", "Retry without independent capture", [None, TARGET], capture=False),
        trial("GUI-05", "First click succeeds; recovery not exercised", [TARGET]),
    ]


if __name__ == "__main__":
    print(json.dumps(dataset(), ensure_ascii=False, indent=2))
