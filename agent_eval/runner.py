"""Isolated multi-turn trials and deterministic downstream fixtures."""

from copy import deepcopy
from threading import Lock

from .inputs import validate_json
from .reporting import report as report  # Backwards-compatible public import.
from .rules import index_cases
from .selectors import text


class _Session:
    def __init__(self, fixtures):
        self.turn = 0
        self.events = []
        self._event_lock = Lock()
        self.fixtures = deepcopy(fixtures)

    def emit(self, kind, name, data, *, agent="main", parents=None,
             propagated_from=None, recovered_from=None) -> int:
        """Record an observation and return its one-based position in this trial.

        Record observed facts, never model scratchpads. Cite earlier events in this
        turn. The report flags invalid links in lineage.issues.
        """
        if not (text(kind) and text(name) and text(agent) and isinstance(data, dict)):
            raise ValueError("事件的 type、name 和 agent 须为非空字符串，data 须为对象")
        if type(self.turn) is not int or self.turn < 0:
            raise ValueError("事件的 turn 须为非负整数")
        event = dict(type=kind, name=name, data=data, agent=agent, turn=self.turn)
        if parents is not None:
            event["parents"] = parents
        if propagated_from is not None:
            event["propagated_from"] = propagated_from
        if recovered_from is not None:
            event["recovered_from"] = recovered_from
        validate_json(event)
        snapshot = deepcopy(event)
        # Parallel workers must get the number of their own event.
        with self._event_lock:
            self.events.append(snapshot)
            return len(self.events)

    def call(self, name, arguments, *, agent="main", kind="tool"):
        """Invoke a scripted downstream tool or subagent, consuming one reply."""
        self.emit(kind, name, arguments, agent=agent)
        queue = self.fixtures.get(name)
        if not isinstance(queue, list) or not queue:
            raise ValueError(f"没有可用的模拟回执 {name}")
        reply = queue.pop(0)
        self.emit("result", name, reply, agent=name)
        return reply


def run_cases(scenarios, factory, *, repeats=1):
    """Create factory(session) -> respond(turn) afresh for every case and trial.

    Returns raw observations for report() or later re-scoring. The adapter never
    receives the grading criteria. Keep external side effects isolated in tests.
    """
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats 必须为正整数")
    cases = []
    scenarios = list(scenarios)
    if any(not isinstance(s, dict) for s in scenarios):
        raise ValueError("场景须为对象")
    index_cases([{**s, "events": []} for s in scenarios])
    for spec in scenarios:
        turns = spec.get("turns")
        if not isinstance(turns, list) or not turns or not all(
            isinstance(t, dict) and isinstance(t.get("text"), str) and t["text"].strip()
            for t in turns
        ):
            raise ValueError("turns 需要非空用户输入")
        fixtures = spec.get("fixtures", {})
        if not isinstance(fixtures, dict) or not all(
            isinstance(queue, list) and all(isinstance(r, dict) for r in queue)
            for queue in fixtures.values()
        ):
            raise ValueError("fixtures 的每个值须为回执对象数组")

    for spec in scenarios:
        turns = spec["turns"]
        for trial in range(1, repeats + 1):
            session = _Session(spec.get("fixtures", {}))
            row = {k: deepcopy(spec[k]) for k in ("id", "title", "group", "checks")}
            row["trial"] = trial
            if repeats > 1:
                row["scenario_id"] = spec["id"]
                row["id"] += f"@{trial}"
            turn_number = 0
            try:
                respond = factory(session)
                for turn_number, turn in enumerate(turns, 1):
                    session.turn = turn_number
                    session.emit("user", "用户输入", turn, agent="user")
                    answer = respond(deepcopy(turn))
                    if not isinstance(answer, str):
                        raise TypeError("适配器应返回文本")
                    session.emit("answer", "助手答复", {"text": answer})
            except Exception as exc:
                # Store the type only. Provider exceptions often contain secrets.
                session.turn = turn_number
                session.emit("error", "适配器执行异常", {"type": type(exc).__name__})
                row["complete"] = False
            # emit() already copies each event. Detach the list from late callbacks.
            row["events"] = session.events.copy()
            cases.append(row)
    return cases
