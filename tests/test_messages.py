import json
import unittest
from pathlib import Path

from agent_eval.messages import from_messages
from agent_eval.rules import evaluate


USER = {"role": "user", "content": "查库存"}
RESULT = {"role": "tool", "tool_call_id": "a", "content": "10"}
ANSWER = {"role": "assistant", "content": "有 10 件"}


def call(ref="a", args='{"quantity": 10}'):
    return {"id": ref, "type": "function", "function": {"name": "stock_" + ref, "arguments": args}}


def ask(*calls):
    return {"role": "assistant", "content": None, "tool_calls": list(calls)}


class MessagesTests(unittest.TestCase):
    def test_parallel_and_turns(self):
        events = from_messages([{"role": "system", "content": "只读"},
                                {"role": "developer", "content": "保密"}, USER,
                                ask(call(), call("b")), {**RESULT, "tool_call_id": "b"},
                                RESULT, ANSWER, USER, ANSWER])
        self.assertEqual([e["type"] for e in events],
                         ["user", "tool", "tool", "result", "result", "answer", "user", "answer"])
        self.assertEqual([e["turn"] for e in events], [1]*6 + [2]*2)
        self.assertEqual(events[1]["data"], {"call_id": "a", "arguments": {"quantity": 10}})
        self.assertEqual(events[3]["name"], "stock_b")
        self.assertEqual(events[4]["name"], "stock_a")
        self.assertEqual(events[4]["data"], {"call_id": "a", "text": "10"})

    def test_named_assistant_is_visible_to_role_checks(self):
        messages = [USER, {**ask(call()), "name": "planner", "content": "查询中"},
                    RESULT, {**ANSWER, "name": "planner"}, USER, {**ANSWER, "name": "writer"}]
        events = from_messages(messages)
        self.assertEqual([e["agent"] for e in events],
                         ["user", "planner", "planner", "tool", "planner", "user", "writer"])
        self.assertEqual(events[2]["name"], "stock_a")
        checks = [dict(id=kind, label=kind, kind=kind, where={"type": "answer", "agent": "writer"})
                  for kind in ("exists", "absent")]
        case = dict(id="chat", title="库存答复", group="chat", messages=messages, checks=checks)
        self.assertEqual([c["status"] for c in evaluate(case)["checks"]], ["pass", "fail"])
        for name in (" ", False, []):
            with self.subTest(name=name), self.assertRaises(ValueError):
                from_messages([USER, {**ANSWER, "name": name}])

    def test_chat_requires_tool_replies_before_the_next_assistant(self):
        with self.assertRaises(ValueError):
            from_messages([USER, ask(call()), ask(call("b")),
                           {**RESULT, "tool_call_id": "b"}, RESULT, ANSWER])

    def test_bad_arguments(self):
        for arg in ("[]", "null", "oops", '{"x":NaN}', '{"a": 1, "a": 2}', {}):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                from_messages([USER, ask(call(args=arg)), RESULT])

    def test_broken_chain(self):
        q = ask(call())
        for tail in ([RESULT], [q], [q, ANSWER, RESULT], [q, RESULT, RESULT],
                     [q, RESULT, q, RESULT], [ask(call(), call()), RESULT],
                     [q, {**RESULT, "name": "other"}], [q, {**RESULT, "tool_call_id": "z"}]):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                from_messages([USER, *tail])

    def test_unsupported(self):
        for data in ([], {}, [ANSWER], [USER, {"role": "function"}],
                     [USER, {**ANSWER, "content": []}], [USER, {**ANSWER, "function_call": {}}]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                from_messages(data)

    def test_example(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "messages.json"
        case, = json.loads(path.read_text(encoding="utf-8"))
        case["events"] = from_messages(case.pop("messages"))
        self.assertEqual(evaluate(case)["status"], "pass")
