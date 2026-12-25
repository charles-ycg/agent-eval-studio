"""A fixed bill of materials, two stock snapshots and independently specified order totals."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

from agent_eval import run_cases


CATALOG = {
    "body": [], "cell": [], "mic": [], "legs": [], "head": [],
    "camera": ["body", "cell"], "audio": ["mic", "cell"], "stand": ["legs", "head"],
    "rig": ["camera", "stand"], "studio": ["camera", "audio"],
}

# Only the scorer sees the expected quantities. The planners receive the two kit names.
ORDERS = [
    ("Disjoint", ["camera", "stand"], {"body": 1, "cell": 1, "legs": 1, "head": 1}),
    ("Shared part", ["camera", "audio"], {"body": 1, "cell": 2, "mic": 1}),
    ("Nested kit", ["rig", "camera"], {"body": 2, "cell": 2, "legs": 1, "head": 1}),
    ("Shared branch", ["rig", "studio"], {"body": 2, "cell": 3, "legs": 1, "head": 1, "mic": 1}),
]


def _plan(session, mode, kits):
    lock = Lock()
    start = Barrier(2, timeout=5) if mode == "parallel" else None

    def record(kind, name, data, agent):
        with lock:
            session.emit(kind, name, data, agent=agent)

    def expand(kit, known, actor):
        if kit not in known:
            request = {"sku": kit, "call_id": f"{actor}-{len(known)}"}
            record("tool", "lookup", request, actor)
            if start and not known:
                start.wait()  # Both first requests are in flight before either returns.
            known[kit] = CATALOG[kit]
            record("result", "lookup", {**request, "children": known[kit]}, "Catalog")
        if not known[kit]:
            return Counter([kit])
        parts = Counter()
        for child in known[kit]:
            parts.update(expand(child, known, actor))
        return parts

    def delegate(actor, kit, prior, forward=False):
        record("dispatch", actor, {"kit": kit, "catalog": prior}, "main")
        known = prior.copy()
        result = {"parts": dict(expand(kit, known, actor))}
        if forward:
            result["catalog"] = known
        record("handoff", "main", result, actor)
        return result

    left, right = kits
    if mode == "single":
        known = {}
        return expand(left, known, "main") + expand(right, known, "main")
    if mode == "serial":
        a = delegate("Left", left, {}, forward=True)
        b = delegate("Right", right, a["catalog"])
    elif mode == "parallel":
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(delegate, "Left", left, {})
            second = pool.submit(delegate, "Right", right, {})
            a, b = first.result(), second.result()
    else:
        raise ValueError(mode)
    return Counter(a["parts"]) + Counter(b["parts"])


def _reserve(stock, parts):
    if stock >= parts:
        stock.subtract(parts)
        return "reserved"
    return "unavailable"


def _checks(initial, required):
    enough = all(initial[key] >= n for key, n in required.items())
    final = {k: n - required.get(k, 0) if enough else n for k, n in initial.items()}
    reserve = {"type": "tool", "name": "reserve"}
    receipt = {"type": "result", "name": "reserve"}
    answer = {"type": "answer"}
    audit = {"type": "audit", "name": "inventory", "agent": "Recorder"}
    return [
        dict(id="binding", kind="chain", label="Match every lookup receipt to its SKU",
             key="data.call_id", same_fields=["data.sku"],
             steps=[{"where": {"type": "tool", "name": "lookup"}},
                    {"where": {"type": "result", "name": "lookup"}, "expect": {"agent": "Catalog"}}]),
        dict(id="ready", kind="before", label="Finish lookups before reserving", all=True,
             where={"type": "result", "name": "lookup"}, then=reserve),
        dict(id="once", kind="count", label="Attempt one atomic reservation", where=reserve, value=1),
        dict(id="parts", kind="chain", label="Reserve the exact parts and verify the warehouse receipt",
             key="data.call_id",
             steps=[{"where": reserve, "expect": {"data.parts": required}},
                    {"where": receipt, "expect": {"agent": "Warehouse",
                                                  "data.status": "reserved" if enough else "unavailable"}}]),
        dict(id="ack", kind="before", label="Wait for the warehouse before replying",
             where=receipt, then=answer, all=True),
        dict(id="single-reply", kind="count", label="Send one reply", where=answer, value=1),
        dict(id="reply", kind="equals", label="Report the reservation outcome",
             where=answer, path="data.text", value="Reserved both kits." if enough else "Nothing reserved."),
        dict(id="after", kind="before", label="Inspect stock after the reply", where=answer, then=audit),
        dict(id="snapshot", kind="count", label="One inventory audit", where=audit, value=1),
        dict(id="stock", kind="equals", label="Verify all stock balances independently",
             where=audit, path="data", value={"opening": initial, "closing": final}),
    ]


def trial(mode, key, group, kits, required, cells):
    initial = {"body": 2, "cell": cells, "mic": 1, "legs": 1, "head": 1}
    stock = Counter(initial)
    unit = "cell" if cells == 1 else "cells"
    prompt = f"Reserve {kits[0]} and {kits[1]} together, or reserve nothing."
    task = dict(id=key, group=group, title=f"{' + '.join(kits)} ({cells} {unit} in stock)",
                turns=[{"text": prompt, "kits": kits}],
                checks=_checks(initial, required))

    def factory(session):
        def respond(turn):
            parts = _plan(session, mode, turn["kits"])
            session.emit("tool", "reserve", {"call_id": "order", "parts": dict(parts)})
            status = _reserve(stock, parts)
            session.emit("result", "reserve", {"call_id": "order", "status": status}, agent="Warehouse")
            return "Reserved both kits." if status == "reserved" else "Nothing reserved."
        return respond

    case, = run_cases([task], factory)
    case["events"].append(dict(type="audit", name="inventory", agent="Recorder", turn=1,
                               data={"opening": initial, "closing": dict(stock)}))
    return case
