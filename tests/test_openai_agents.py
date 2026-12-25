"""Score the recorded OpenAI Agents SDK run with only the standard library."""

from copy import deepcopy
from pathlib import Path
import unittest

from agent_eval import evaluate, report
from agent_eval.inputs import loads


SAMPLE = Path(__file__).resolve().parents[1] / "integrations" / "openai_agents" / "sample.json"


class OpenAIAgentsReplayTests(unittest.TestCase):
    def setUp(self):
        self.case, = loads(SAMPLE.read_bytes())

    def test_evidence_for_both_calls_and_answer(self):
        result = report([self.case])
        self.assertTrue(result["summary"]["gate"])
        checks = result["rows"][0]["candidate"]["checks"]
        self.assertEqual({c["id"]: c["evidence"] for c in checks}, {
            "handoff_once": [2], "handoff": [2, 3], "start": [3, 4],
            "lookup_once": [4], "lookup": [4, 5],
            "order": [5, 6], "single": [6], "answer": [6],
        })

    def test_crossed_receipts_wrong_route_and_bad_answer(self):
        for event, field, value, rule in [
            (3, "target_agent", "Billing", "handoff"),
            (3, "call_id", "lookup-1", "handoff"),
            (4, "arguments", {"order_id": "S-99"}, "lookup"),
            (5, "call_id", "handoff-1", "lookup"),
            (6, "text", "S-42: cancelled", "answer"),
        ]:
            with self.subTest(event=event, field=field):
                case = deepcopy(self.case)
                case["events"][event - 1]["data"][field] = value
                result = evaluate(case)
                self.assertEqual(result["status"], "fail")
                self.assertEqual([c["id"] for c in result["checks"] if c["status"] == "fail"], [rule])

    def test_repeated_calls_with_new_ids_are_blocked_even_in_order(self):
        for start, check, order in [(1, "handoff_once", "start"), (3, "lookup_once", "order")]:
            for position in (start + 2, 6):
                with self.subTest(check=check, position=position):
                    case = deepcopy(self.case)
                    events = case["events"]
                    pair = deepcopy(events[start:start + 2])
                    for event in pair:
                        event["data"]["call_id"] += "-copy"
                    events[position:position] = pair
                    result = report([case])
                    self.assertFalse(result["summary"]["gate"])
                    checks = result["rows"][0]["candidate"]["checks"]
                    failures = {c["id"]: c["evidence"] for c in checks if c["status"] == "fail"}
                    expected = {check: [start + 1, position + 1]}
                    if position == 6:
                        expected[order] = [8, start + 3]
                    self.assertEqual(failures, expected)

    def test_unrelated_transfer_or_receipt_cannot_be_ignored(self):
        for index, rule in [(2, "handoff"), (4, "lookup")]:
            with self.subTest(rule=rule):
                case = deepcopy(self.case)
                events = case["events"]
                events.insert(index + 1, {**events[index], "name": "unrelated"})
                checks = evaluate(case)["checks"]
                self.assertEqual([c["id"] for c in checks if c["status"] == "fail"], [rule])

    def test_lookup_cannot_precede_handoff(self):
        events = self.case["events"]
        events[1:5] = events[3:5] + events[1:3]
        self.assertEqual(evaluate(self.case)["status"], "fail")

    def test_answer_must_wait_for_receipt_and_be_unique(self):
        events = self.case["events"]
        events[-1], events[-2] = events[-2], events[-1]
        self.assertEqual(evaluate(self.case)["status"], "fail")
        events[-1], events[-2] = events[-2], events[-1]
        events.append({**events[-1], "data": {"text": "S-42: cancelled"}})
        self.assertEqual(evaluate(self.case)["status"], "fail")

    def test_missing_target_is_not_proof_of_a_transfer(self):
        del self.case["events"][2]["data"]["target_agent"]
        self.assertEqual(evaluate(self.case)["status"], "unknown")
