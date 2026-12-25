from copy import deepcopy
import unittest
from unittest.mock import Mock

from agent_eval import report
from agent_eval.adapters.langgraph import from_langgraph


USER = {"type": "human", "content": "检查任务"}
ASK = {"type": "ai", "name": "lead", "content": "", "tool_calls": [
    {"type": "tool_call", "id": "a", "name": "transfer_to_ops", "args": {"ticket": "X"}}]}
RESULT = {"type": "tool", "name": "transfer_to_ops", "tool_call_id": "a",
          "content": "已受理", "status": "success"}
ANSWER = {"type": "ai", "name": "ops", "content": "任务已检查"}


class LangGraphTests(unittest.TestCase):
    def test_tool_arguments_must_be_json_before_any_judgment(self):
        def case(args):
            ask = deepcopy(ASK)
            ask["tool_calls"][0]["args"] = args
            return {"id": "a", "title": "检查任务", "group": "a",
                    "langgraph": [USER, ask, RESULT, ANSWER],
                    "checks": [{"kind": "judge", "id": "j", "label": "检查", "rubric": "是否完成"}]}

        for invalid in ({"ids": (1,)}, {"ids": [{1: "x"}]}):
            with self.subTest(args=invalid):
                judge = Mock()
                with self.assertRaises(ValueError):
                    report({"baseline": [case({"ids": [1]})], "candidate": [case(invalid)]}, judge)
                judge.assert_not_called()

    def test_errors_keep_source_positions_when_system_messages_are_omitted(self):
        history = [{"type": "system", "content": "Instructions"}, USER, RESULT]
        for lang, label in (("en", "message 3"), ("zh", "消息 3")):
            with self.assertRaisesRegex(ValueError, label):
                from_langgraph(history, lang=lang)

    def test_handoff_is_only_a_request(self):
        history = [{"type": "system", "content": "private"}, USER, ASK, RESULT, ANSWER]
        state = {"messages": deepcopy(history), "active_agent": "ops"}
        events = from_langgraph(state)
        self.assertEqual(events, from_langgraph(history))
        self.assertEqual([e["type"] for e in events], ["user", "tool", "result", "answer"])
        self.assertEqual([e["agent"] for e in events], ["user", "lead", "tool", "ops"])
        self.assertEqual(events[1]["name"], "transfer_to_ops")
        self.assertEqual(events[1]["data"], {"call_id": "a", "arguments": {"ticket": "X"}})
        self.assertEqual(events[2]["data"], {"call_id": "a", "status": "success", "text": "已受理"})
        events[1]["data"]["arguments"]["ticket"] = "Y"
        self.assertEqual(state["messages"], history)

    def test_message_objects_and_text_blocks(self):
        class Message:
            def model_dump(self):
                return {**ANSWER, "content": ["任务", {"type": "text", "text": "已检查"}]}

        events = from_langgraph([USER, Message(), USER, ANSWER])
        self.assertEqual([e["turn"] for e in events], [1, 1, 2, 2])
        self.assertEqual(events[1]["data"], {"text": "任务已检查"})

    def test_parallel_receipts_and_error_status(self):
        ask = {**ASK, "content": "先检查", "tool_calls": [
            *ASK["tool_calls"], {"id": "b", "name": "read", "args": {}}]}
        error = {"type": "tool", "tool_call_id": "b", "status": "error", "content": "失败"}
        events = from_langgraph([USER, ask, error, RESULT, ANSWER])
        self.assertEqual([e["agent"] for e in events[1:4]], ["lead"] * 3)
        self.assertEqual(events[1]["type"], "message")
        self.assertEqual([e["name"] for e in events[4:6]], ["read", "transfer_to_ops"])
        self.assertEqual(events[4]["data"]["status"], "error")

    def test_parallel_branches_can_emit_separate_ai_messages(self):
        calls = [{"type": "ai", "name": key, "content": "", "tool_calls": [
            {"type": "tool_call", "name": "lookup", "id": key, "args": {"order": key}}]}
                 for key in ("a", "b")]
        replies = [{"type": "tool", "name": "lookup", "tool_call_id": key,
                    "content": key, "status": "success"} for key in ("b", "a")]
        history = [{**USER, "name": "customer"}, *calls, *replies, ANSWER]
        events = from_langgraph({"messages": history})
        self.assertEqual(events, from_langgraph(history))
        self.assertEqual([event["agent"] for event in events],
                         ["customer", "a", "b", "tool", "tool", "ops"])
        self.assertEqual([event["data"]["call_id"] for event in events[1:5]], ["a", "b", "b", "a"])
        self.assertEqual([event["turn"] for event in events], [1] * 6)
        for tail in ([USER, *replies], [ANSWER, *replies], replies[1:],
                     [replies[0], replies[0]], [calls[0], *replies]):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                from_langgraph([USER, *calls, *tail])

    def test_interrupts_and_missing_call_evidence(self):
        for state in (None, [], {}, {"messages": [USER], "__interrupt__": ["pause"]},
                      [USER, ASK], [USER, RESULT], [USER, ASK, {**RESULT, "name": "other"}],
                      [USER, {**ANSWER, "invalid_tool_calls": [{"id": "x"}]}],
                      [USER, {**ANSWER, "additional_kwargs": {"tool_calls": [{"id": "x"}]}}],
                      [USER, {**ANSWER, "content": [{"type": "image"}]}],
                      [USER, {**ASK, "tool_calls": [{"id": "x", "args": None}]}]):
            with self.subTest(state=state), self.assertRaises(ValueError):
                from_langgraph(state)
