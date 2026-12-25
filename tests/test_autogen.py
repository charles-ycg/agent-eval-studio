"""Score the recorded AgentChat runs without importing AutoGen."""

import unittest
from copy import deepcopy
from pathlib import Path

from agent_eval import evaluate, report
from agent_eval.inputs import loads

SAMPLE = Path(__file__).resolve().parents[1] / "integrations/autogen/sample.json"


class AutoGenReplayTests(unittest.TestCase):
    def setUp(self):
        self.dataset = loads(SAMPLE.read_bytes())
        (self.case,) = self.dataset["baseline"]

    def test_identical_answers_hide_a_wrong_cohort(self):
        result = report(self.dataset)
        self.assertFalse(result["summary"]["gate"])
        (row,) = result["rows"]
        self.assertEqual(row["change"], "regressed")
        expected = {
            "once": [6],
            "route": [1, 2, 3, 4, 5, 6],
            "call": [2, 3],
            "payload": [3, 4],
            "cohort": [4],
            "delivery": [4, 5],
            "rate": [6],
        }
        for role, cohort in [("baseline", "A converted 3 of 12"), ("candidate", "B converted 5 of 20")]:
            run = row[role]
            self.assertEqual(run["usage"], {"model_calls": 0})
            self.assertEqual([event["data"]["text"] for event in run["events"][2:]], [cohort] * 3 + ["25%"])
            self.assertEqual({c["id"]: c["evidence"] for c in run["checks"]}, expected)
            self.assertEqual(
                [c["id"] for c in run["checks"] if c["status"] != "pass"],
                ["cohort"] if role == "candidate" else [],
            )

    def test_control_transfer_and_received_context_are_independent(self):
        for number, change, rule in [
            (3, {"call_id": "other"}, "call"),
            (3, {"is_error": True}, "call"),
            (3, {"text": "other"}, "payload"),
            (4, {"target": "Other"}, "route"),
            (5, {"sender": "Other"}, "route"),
            (5, {"text": "B converted 5 of 20"}, "delivery"),
            (6, {"text": "50%"}, "rate"),
        ]:
            with self.subTest(event=number, change=change):
                case = deepcopy(self.case)
                case["events"][number - 1]["data"].update(change)
                checks = evaluate(case)["checks"]
                self.assertEqual([c["id"] for c in checks if c["status"] == "fail"], [rule])

    def test_incomplete_evidence_blocks_release(self):
        for number, field in [(3, "call_id"), (4, "target"), (5, "text")]:
            with self.subTest(event=number, field=field):
                case = deepcopy(self.case)
                del case["events"][number - 1]["data"][field]
                self.assertEqual(evaluate(case)["status"], "unknown")
                self.assertFalse(report([case])["summary"]["gate"])

    def test_repeated_or_early_reply_cannot_pass(self):
        events = self.case["events"]
        events.append(deepcopy(events[-1]))
        self.assertEqual(evaluate(self.case)["status"], "fail")
        events.pop()
        events[-2], events[-1] = events[-1], events[-2]
        self.assertEqual(evaluate(self.case)["status"], "fail")
