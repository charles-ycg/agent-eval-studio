import json
import unittest

from agent_eval.adapters.agentscope import from_agentscope
from agent_eval.rules import evaluate
from agent_eval.runner import report


USER = {"name": "客户", "role": "user", "content": "只查询 B-71 的进度"}
CALL = {"type": "tool_use", "id": "a", "name": "lookup", "input": {"ticket": "B-71"}}
RESULT = {"type": "tool_result", "id": "a", "name": "lookup",
          "output": [{"type": "text", "text": "待处理"}]}


def msg(*blocks, name="查询员", role="assistant"):
    return {"name": name, "role": role, "content": list(blocks)}


class AgentScopeTests(unittest.TestCase):
    def test_one_reply_for_multiple_text_blocks(self):
        a, b = ({"type": "text", "text": t} for t in "AB")
        row = {"id": "reply", "group": "演示", "title": "答复次数",
               "checks": [{"id": "once", "kind": "count", "label": "一次答复",
                           "where": {"type": "answer", "agent": "查询员"}, "value": 1}]}
        plain = [USER, {**msg(), "content": "A\nB"}]
        for blocks in ((a, b), (a, {"type": "thinking", "thinking": "private"}, b)):
            messages = [USER, msg(*blocks)]
            self.assertEqual(from_agentscope(messages), from_agentscope(plain))
            self.assertTrue(report([{**row, "agentscope": messages}])["summary"]["gate"])
        separate = [USER, msg(a), msg(b)]
        self.assertFalse(report([{**row, "agentscope": separate}])["summary"]["gate"])

    def test_tool_and_result_delimit_visible_text(self):
        a, b = ({"type": "text", "text": t} for t in "AB")
        events = from_agentscope([USER, msg(a, b, CALL, b, a, RESULT, a, b)])
        self.assertEqual([e["type"] for e in events],
                         ["user", "message", "tool", "message", "result", "answer"])
        self.assertEqual([events[i]["data"]["text"] for i in (1, 3, 5)],
                         ["A\nB", "B\nA", "A\nB"])

    def test_split_messages_with_system_result(self):
        messages = [{"role": "system", "name": "system", "content": "private"}, USER,
                    msg(CALL), msg(RESULT, name="工具", role="system"),
                    msg({"type": "text", "text": "待处理"}, name="汇总员")]
        events = from_agentscope(messages)
        self.assertEqual([e["agent"] for e in events], ["客户", "查询员", "工具", "汇总员"])
        self.assertEqual(events[2]["data"]["text"], "待处理")
        self.assertNotIn("private", json.dumps(events))
        row = {"id": "s", "group": "演示", "title": "保留编号", "events": events,
               "checks": [{"id": "ticket", "kind": "equals", "label": "单号",
                           "where": {"type": "tool", "agent": "查询员"},
                           "path": "data.arguments.ticket", "value": "B-71"}]}
        self.assertEqual(evaluate(row)["status"], "pass")
        del row["events"]
        row["agentscope"] = messages
        self.assertTrue(report([row])["summary"]["gate"])

    def test_inline_blocks_and_turns(self):
        content = msg({"type": "thinking", "thinking": "omit me"},
                      {"type": "text", "text": "我会查询"},
                      {**CALL, "type": "tool_call", "input": '{"ticket":"B-71"}', "state": "finished"},
                      {**RESULT, "output": "下游失败", "state": "error"},
                      {"type": "text", "text": "暂时无法查询"})
        events = from_agentscope([USER, content, USER])
        self.assertEqual([e["type"] for e in events], ["user", "message", "tool", "result", "answer", "user"])
        self.assertEqual(events[2]["data"]["arguments"], CALL["input"])
        self.assertEqual(events[3]["data"]["state"], "error")
        self.assertNotIn("omit me", json.dumps(events))
        self.assertEqual(events[-1]["turn"], 2)

    def test_parallel_results_use_ids(self):
        events = from_agentscope([USER, msg(CALL, {**CALL, "id": "b"}),
                                  msg({**RESULT, "id": "b"}, RESULT, role="system")])
        self.assertEqual([e["data"]["call_id"] for e in events[1:]], ["a", "b", "b", "a"])

    def test_incomplete_or_ambiguous_trace_fails(self):
        for content in ([msg(CALL)], [msg(RESULT)], [msg(CALL, CALL, RESULT)],
                        [msg(CALL, {**RESULT, "name": "cancel"})], [msg(CALL), USER],
                        [msg({**CALL, "input": '{"x":1,"x":2}'}, RESULT)],
                        [msg({**CALL, "input": {"value": float("inf")}}, RESULT)],
                        [msg({**CALL, "input": {"ids": (1,)}}, RESULT)],
                        [msg({**CALL, "input": {"ids": [{1: "x"}]}}, RESULT)],
                        [msg({**CALL, "state": "pending"}, RESULT)],
                        [msg(CALL, {**RESULT, "state": "invalid"})],
                        [{**USER, "content": " "}], [msg({"type": "text", "text": ""})],
                        [msg({"type": "text", "text": "A"}, {"type": "text", "text": " "})],
                        [msg(CALL, {**RESULT, "output": [{"type": "data"}]})],
                        [msg(CALL, {**RESULT, "state": "running"})],
                        [msg({"type": "hint", "hint": "信息"})]):
            with self.subTest(content=content), self.assertRaises(ValueError):
                from_agentscope([USER, *content])

    def test_object_protocols_match_json(self):
        class Legacy:
            def to_dict(self):
                return USER

        class Current:
            def model_dump(self, mode):
                if mode != "json":
                    raise ValueError(mode)
                return msg({"type": "text", "text": "已查询"})

        self.assertEqual(from_agentscope([Legacy(), Current()]),
                         from_agentscope([USER, Current().model_dump(mode="json")]))
