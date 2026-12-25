"""Run from the source root with python3 -B -m benchmarks.interleaving.run."""

from collections import Counter, defaultdict
from copy import deepcopy
from functools import partial

from agent_eval import evaluate

from .corpus import samples


REQUEST = {"type": "tool", "name": "assign"}
RECEIPT = {"type": "result", "name": "assign"}
SENDER = {"agent": "router"}
RECEIVER = {"agent": "shipping", "data.status": "success"}
START, END = {**REQUEST, **SENDER}, {**RECEIPT, **RECEIVER}


def _rule(name, kind, **fields):
    return {"id": name, "label": name, "kind": kind, **fields}


GLOBAL = [
    _rule("sent", "exists", where=START),
    _rule("received", "exists", where=END),
    _rule("order", "before", where=START, then=END),
    _rule("key", "same", where=START, then=END, path="data.call_id"),
    _rule("ticket", "same", where=START, then=END, path="data.ticket"),
]
COUNTED = GLOBAL + [
    _rule(f"count-{i}", "count", where=selector, value=2)
    for i, selector in enumerate([REQUEST, RECEIPT, START, END])
]
CHAIN = [
    _rule("handoff", "chain", owner="Routing", key="data.call_id", same_fields=["data.ticket"],
          steps=[{"where": REQUEST, "expect": SENDER}, {"where": RECEIPT, "expect": RECEIVER}])
]


def _score(checks, trace):
    case = {"id": "trace", "title": "Assignment", "group": "Routing", "checks": checks, **trace}
    return evaluate(case)["status"]


def handwritten(trace):
    """Task-specific Python baseline. The generated identifiers are nonempty strings."""
    if not trace["complete"]:
        return "unknown"
    pending, done = {}, set()
    for event in trace["events"]:
        if event["name"] != "assign" or event["type"] not in ("tool", "result"):
            continue
        data = event["data"]
        key, ticket = data.get("call_id"), data.get("ticket")
        if not key or not ticket:
            return "unknown"
        if event["type"] == "tool":
            if key in pending or key in done or event["agent"] != "router":
                return "fail"
            pending[key] = ticket
        else:
            if (pending.pop(key, None) != ticket or event["agent"] != "shipping"
                    or data["status"] != "success"):
                return "fail"
            done.add(key)
    return "pass" if done and not pending else "fail"


METHODS = {
    "global": partial(_score, GLOBAL),
    "global+count": partial(_score, COUNTED),
    "handwritten": handwritten,
    "chain": partial(_score, CHAIN),
}


def report(methods=METHODS):
    totals, matrix = Counter(), Counter()
    families = defaultdict(Counter)
    for truth, family, trace in samples():
        totals[truth] += 1
        for name, check in methods.items():
            prediction = check(deepcopy(trace))
            if prediction not in ("pass", "fail", "unknown"):
                raise ValueError(f"{name} returned an unexpected verdict {prediction!r}")
            matrix[name, truth, prediction] += 1
            families[truth, family][name, prediction] += 1

    print("| Method | Fail → pass | Pass → fail | Unknown → pass | Unknown → fail |"
          " Known → unknown | All predicted unknown |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name in methods:
        rates = [f"{matrix[name, src, dst]}/{totals[src]}" for src, dst in
                 [("fail", "pass"), ("pass", "fail"), ("unknown", "pass"), ("unknown", "fail")]]
        abstained = matrix[name, "pass", "unknown"] + matrix[name, "fail", "unknown"]
        rates.append(f"{abstained}/{totals['pass'] + totals['fail']}")
        unknown = abstained + matrix[name, "unknown", "unknown"]
        print(f"| {name} | " + " | ".join(rates) + f" | {unknown}/{sum(totals.values())} |")

    print("\nPredicted pass / fail / unknown by family\n")
    print("| Expected | Family | " + " | ".join(methods) + " |")
    print("|---|---|" + "---:|" * len(methods))
    for (truth, family), counts in sorted(families.items()):
        columns = ["/".join(str(counts[name, s]) for s in ("pass", "fail", "unknown")) for name in methods]
        print(f"| {truth} | {family} | " + " | ".join(columns) + " |")


if __name__ == "__main__":
    report()
