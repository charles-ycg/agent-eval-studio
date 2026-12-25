import unittest

from agent_eval.adapters.spring_ai import from_spring_ai


USER = {"messageType": "USER", "text": "读取运行结果"}
ANSWER = {"messageType": "ASSISTANT", "text": "任务完成", "toolCalls": []}


def query(ref):
    return {"id": ref, "type": "function", "name": "status", "arguments": '{"n": 3}'}


def reply(ref):
    return {"id": ref, "name": "status", "responseData": "完成"}


class SpringAiTests(unittest.TestCase):
    def test_parallel_and_follow_up(self):
        events = from_spring_ai([
            USER,
            {"messageType": "ASSISTANT", "text": None, "toolCalls": [query("a"), query("b")]},
            {"messageType": "TOOL", "responses": [reply("b"), reply("a")]},
            ANSWER, USER, ANSWER,
        ])
        self.assertEqual([e["type"] for e in events],
                         ["user", "tool", "tool", "result", "result", "answer", "user", "answer"])
        self.assertEqual([e["data"]["call_id"] for e in events[1:5]], ["a", "b", "b", "a"])
        self.assertEqual(events[1]["data"]["arguments"], {"n": 3})
        self.assertEqual(events[-1]["turn"], 2)

    def test_errors_point_to_source_messages_after_batched_replies(self):
        trace = [
            USER, {**ANSWER, "toolCalls": [query("a"), query("b")]},
            {"messageType": "TOOL", "responses": [reply("a"), reply("missing")]},
        ]
        for lang, label in (("en", "message 3"), ("zh", "消息 3")):
            with self.assertRaisesRegex(ValueError, label):
                from_spring_ai(trace, lang=lang)
        trace[2]["responses"][1] = reply("b")
        trace.append({**ANSWER, "toolCalls": [{**query("c"), "arguments": "{"}]})
        with self.assertRaisesRegex(ValueError, "Message 4 tool arguments"):
            from_spring_ai(trace, lang="en")

    def test_reject_ambiguous_shape(self):
        for obj in (None, [], [None], [{**USER, "media": ["image"]}],
                    [USER, {"messageType": "TOOL", "responses": []}],
                    [USER, {**ANSWER, "toolCalls": None}],
                    [USER, {**ANSWER, "toolCalls": [None]}],
                    [USER, {"messageType": "TOOL", "responses": [None]}]):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                from_spring_ai(obj)

    def test_reject_unmatched_id_or_tool(self):
        for response in (reply("x"), {**reply("a"), "name": "send"}):
            with self.subTest(reply=response), self.assertRaises(ValueError):
                from_spring_ai([USER, {**ANSWER, "toolCalls": [query("a")]},
                                {"messageType": "TOOL", "responses": [response]}])
