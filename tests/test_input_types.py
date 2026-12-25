"""SDK values and their JSON replay must produce the same verdict."""

import unittest
from collections import OrderedDict
from enum import Enum

from agent_eval import report, run_cases
from agent_eval.inputs import compact_json, loads


class Kind(str, Enum):
    TOOL = "tool"
    RESULT = "result"


class InputTypeTests(unittest.TestCase):
    def check_replay(self, case, status, evidence):
        for source in (case, loads(compact_json(case))):
            result = report([source])
            self.assertEqual(result["summary"]["gate"], status == "pass")
            run = result["rows"][0]["candidate"]
            self.assertEqual(run["status"], status)
            self.assertEqual(run["checks"][0]["evidence"], evidence)

    def test_enum_tool_cannot_bypass_forbidden_action(self):
        def factory(session):
            def respond(turn):
                session.emit(Kind.TOOL, "send", {})
                return "done"
            return respond

        rule = dict(id="deny", label="No send", kind="absent", critical=True,
                    where={"type": "tool", "name": "send"})
        scene = dict(id="a", title="Draft", group="mail", checks=[rule], turns=[{"text": "draft"}])
        case, = run_cases([scene], factory)
        self.check_replay(case, "critical", [2])

    def test_enum_steps_cannot_hide_a_second_broken_chain(self):
        rule = dict(id="route", label="Route", kind="chain", key="data.ref",
                    same_fields=["data.ticket"],
                    steps=[{"where": {"type": "tool"}}, {"where": {"type": "result"}}])
        events = [dict(type=kind, name="route", data={"ref": ref, "ticket": ticket})
                  for kind, ref, ticket in [("tool", 1, "A"), ("result", 1, "A"),
                                            (Kind.TOOL, 2, "B"), (Kind.RESULT, 2, "A")]]
        self.check_replay(dict(id="c", title="Route", group="tickets", events=events, checks=[rule]),
                          "fail", [3, 4])

    def test_nested_values_keep_json_types_and_array_order(self):
        rule = dict(id="check", label="Payload", kind="equals", where={"type": Kind.RESULT},
                    path="data.value", value={"steps": ["tool", {"n": 1}], "fee": 0.0})
        event = dict(type="result", name="read", data={})
        case = dict(id="b", title="Read", group="api", checks=[rule], events=[event])
        for n, expected in [(1, "pass"), (True, "fail"), (1.0, "fail"), ("1", "fail")]:
            with self.subTest(n=n):
                event["data"]["value"] = OrderedDict(fee=-0.0, steps=[Kind.TOOL, {"n": n}])
                self.check_replay(case, expected, [1])
        event["data"]["value"] = {"steps": [{"n": 1}, "tool"], "fee": 0.0}
        self.check_replay(case, "fail", [1])

    def test_prompt_alignment_preserves_nested_numeric_types(self):
        rule = dict(id="input", label="Input", kind="exists", where={"type": "user"})

        def case(value):
            event = dict(type="user", name="input", data={"flags": [value]})
            return dict(id="u", title="Task", group="api", checks=[rule], events=[event])

        with self.assertRaisesRegex(ValueError, "用户输入不一致"):
            report({"baseline": [case(1)], "candidate": [case(True)]})
