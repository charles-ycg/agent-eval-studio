"""Trace explicit links within one scored run. No inference from adjacency."""

from collections import defaultdict

from .selectors import text


def _pair_issue(first, last):
    a, b = first["type"], last["type"]
    if a == b:
        return "duplicate_call_id"
    if first.get("turn", 1) != last.get("turn", 1):
        return "cross_turn"
    if first["name"] != last["name"]:
        return "name_mismatch"
    if a in ("tool", "dispatch") and b == "result":
        return None
    # The OpenAI Agents SDK exporter records a completed transfer as dispatch.
    if a == "tool" and b == "dispatch":
        data = last["data"]
        if (text(data.get("target_agent")) and text(data.get("source_agent"))
                and first.get("agent") == last.get("agent") == data["source_agent"]):
            return None
    return "invalid_pair"


def _calls(events):
    groups = defaultdict(list)
    calls, gaps = {}, {}
    for n, event in enumerate(events, 1):
        if (not isinstance(event, dict) or not text(event.get("type")) or not text(event.get("name"))
                or ("agent" in event and not text(event["agent"]))
                or not isinstance(event.get("data", {}), dict)
                or type(event.get("turn", 1)) is not int or event.get("turn", 1) < 0):
            raise ValueError("Expected normalized events")
        if event["type"] not in ("tool", "dispatch", "result"):
            continue
        data = event.get("data", {})
        key = data.get("call_id")
        if text(key) or type(key) is int:
            groups[key].append(n)
        else:
            gaps[n] = "invalid_call_id" if "call_id" in data else "missing_call_id"

    # A duplicate at the end invalidates even an apparently complete earlier pair.
    for refs in groups.values():
        if len(refs) == 2:
            source, target = refs
            reason = _pair_issue(events[source - 1], events[target - 1])
            if not reason:
                calls[target] = source
                continue
        else:
            reason = "unpaired_call" if len(refs) == 1 else "duplicate_call_id"
        for n in refs:
            gaps[n] = reason
    return calls, gaps


def _failures(checks, count):
    refs = set()
    for check in checks:
        if (not isinstance(check, dict) or check.get("status") not in ("pass", "fail", "unknown")
                or not isinstance(check.get("evidence"), list)
                or any(type(n) is not int or not 1 <= n <= count for n in check["evidence"])):
            raise ValueError("Expected scored checks with valid event numbers")
        if check["status"] == "fail":
            refs.update(check["evidence"])
    return refs


def lineage(run):
    """Return one-based links and review scope, without copying trace payloads."""
    if not isinstance(run, dict) or any(not isinstance(run.get(k), list) for k in ("events", "checks")):
        raise ValueError("Expected one scored run with events and checks")
    events = run["events"]
    failed = _failures(run["checks"], len(events))
    calls, gaps = _calls(events)
    errors, recovered = set(), set()
    edges, issues, downstream, propagated = [], [], [], []
    reachable = failed.copy()

    def earlier(ref, target):
        return (type(ref) is int and 1 <= ref < target
                and events[ref - 1].get("turn", 1) == events[target - 1].get("turn", 1))

    for n, event in enumerate(events, 1):
        if n in gaps:
            issues.append({"event": n, "code": gaps[n]})
        data = event.get("data", {})
        states = [data[k] for k in ("status", "state") if k in data]
        if event["type"] == "error" or (event["type"] == "result" and states
                and all(s in ("error", "fail", "failed", "timeout") for s in states)):
            errors.add(n)
            reachable.add(n)

        parents = event.get("parents", [])
        if (not isinstance(parents, list) or not all(earlier(p, n) for p in parents)
                or len(set(parents)) != len(parents)):
            issues.append({"event": n, "code": "invalid_parents"})
            parents = []
        incoming = dict.fromkeys(parents, "parent")
        if n in calls:
            incoming[calls[n]] = "call"
        if "propagated_from" in event:
            source = event["propagated_from"]
            if earlier(source, n) and source in errors and n in errors and "recovered_from" not in event:
                incoming[source] = "propagation"
                propagated.append(n)
            else:
                issues.append({"event": n, "code": "invalid_propagation"})
        if "recovered_from" in event:
            source = event["recovered_from"]
            if (earlier(source, n) and source in errors and "propagated_from" not in event
                    and event["type"] in ("recovery", "audit", "result")
                    and states and all(s in ("ok", "success") for s in states)):
                incoming[source] = "recovery"
                recovered.add(source)
            else:
                issues.append({"event": n, "code": "invalid_recovery"})

        # Every edge moves forward. One pass suffices even for long fork/join traces.
        for source, kind in incoming.items():
            edges.append({"source": source, "target": n, "kind": kind})
            if kind != "recovery" and source in reachable and n not in reachable:
                downstream.append(n)
                reachable.add(n)

    return {"edges": edges, "first_failure": min(failed, default=None),
            "failure_evidence": sorted(failed), "errors": sorted(errors),
            "downstream": downstream, "propagated": propagated,
            "recovered": sorted(recovered), "issues": issues}
