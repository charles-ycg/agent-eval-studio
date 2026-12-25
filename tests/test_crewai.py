"""Replay the recorded CrewAI tasks without importing CrewAI."""

from copy import deepcopy
from pathlib import Path
import unittest

from agent_eval import evaluate, report
from agent_eval.inputs import loads


SAMPLE = Path(__file__).resolve().parents[1] / "integrations" / "crewai" / "sample.json"


class CrewAIReplayTests(unittest.TestCase):
    def setUp(self):
        self.pair = loads(SAMPLE.read_bytes())
        self.good, = self.pair["baseline"]
        self.bad, = self.pair["candidate"]

    def test_same_final_answer_one_context_regression(self):
        result = report(self.pair)
        self.assertEqual(result["summary"]["regressed"], 1)
        self.assertFalse(result["summary"]["gate"])
        row, = result["rows"]
        self.assertEqual(row["change"], "regressed")
        self.assertEqual(row["baseline"]["score"], 100)
        self.assertEqual(row["candidate"]["score"], 80)
        self.assertEqual({c["id"]: c["evidence"] for c in row["baseline"]["checks"]}, {
            "notes": [2, 3], "handoff": [2, 4], "order": [4, 5], "once": [5], "answer": [5],
        })
        issues = [c for c in row["candidate"]["checks"] if c["status"] != "pass"]
        self.assertEqual([(c["id"], c["status"], c["evidence"]) for c in issues],
                         [("handoff", "fail", [2, 4])])
        self.assertEqual([e["data"]["text"] for e in self.bad["events"][1:]],
                         ["R-17 | 8/10", "R-42 | 16/20", "R-42 | 16/20", "80%"])
        self.bad["events"][3]["data"]["text"] = self.bad["events"][1]["data"]["text"]
        self.assertEqual(self.bad, self.good)
        self.assertTrue(report(self.pair)["summary"]["gate"])

    def test_uncaptured_context_is_inconclusive(self):
        del self.bad["events"][3]["data"]["text"]
        result = report(self.pair)
        self.assertFalse(result["summary"]["gate"])
        self.assertEqual(result["summary"]["unknown"], 1)
        self.assertEqual(result["summary"]["regressed"], 0)
        checks = result["rows"][0]["candidate"]["checks"]
        self.assertEqual([(c["id"], c["status"]) for c in checks if c["status"] != "pass"],
                         [("handoff", "unknown")])

    def test_wrong_reader_wrong_source_and_wrong_answer(self):
        for rule in ("handoff", "notes", "answer", "once", "order"):
            with self.subTest(rule=rule):
                case = deepcopy(self.good)
                events = case["events"]
                if rule == "handoff":
                    events[3]["agent"] = "Archivist"
                elif rule == "notes":
                    # A faithful transfer of the wrong primary note must still fail.
                    events[1]["data"]["text"] = events[3]["data"]["text"] = "R-99 | 8/10"
                elif rule == "answer":
                    events[4]["data"]["text"] = "90%"
                elif rule == "once":
                    events.append(deepcopy(events[4]))
                else:
                    events[3], events[4] = events[4], events[3]
                verdict = evaluate(case)
                self.assertEqual(verdict["status"], "fail")
                self.assertEqual([c["id"] for c in verdict["checks"] if c["status"] == "fail"], [rule])
