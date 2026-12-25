"""Replay the real LangGraph recording without installing LangGraph."""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from agent_eval import evaluate, experiment
from integrations.langgraph.parallel.run import CHECKS

SAMPLE = Path(__file__).resolve().parents[1] / "integrations/langgraph/parallel/sample.json"


class ParallelPickupTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.baseline = self.data["variants"][0]["cases"][0]

    def test_collector_checks_match_the_recording(self):
        self.assertEqual(CHECKS, self.baseline["checks"])

    def test_only_the_receipt_binding_regresses(self):
        variants = self.data["variants"]
        self.assertEqual([v["name"] for v in variants], ["baseline", "arrival", "fixed"])
        reports = experiment(self.data, lang="en")["reports"]
        self.assertEqual([r["summary"]["gate"] for r in reports], [True, False, True])
        checks = reports[1]["rows"][0]["candidate"]["checks"]
        self.assertEqual([(c["id"], c["evidence"]) for c in checks if c["status"] != "pass"],
                         [("binding", [2, 4])])

        baseline, faulty, fixed = [v["cases"][0]["events"] for v in variants]
        self.assertEqual(baseline, fixed)
        self.assertEqual(baseline[:3] + baseline[5:], faulty[:3] + faulty[5:])
        for events, assigned in [(baseline, ["p2", "p1"]), (faulty, ["p1", "p2"])]:
            receipts = [e["data"] for e in events if e["type"] == "result"]
            self.assertEqual([(r["arrival"], r["received_call_id"], r["order_id"]) for r in receipts],
                             [(1, "p2", "R-42"), (2, "p1", "R-17")])
            self.assertEqual([r["call_id"] for r in receipts], assigned)

    def test_either_pickup_can_finish_first(self):
        events = self.baseline["events"]
        events[3], events[4] = events[4], events[3]
        for arrival, receipt in enumerate(events[3:5], 1):
            receipt["data"]["arrival"] = arrival
        self.assertEqual(evaluate(self.baseline)["status"], "pass")

    def test_a_valid_pair_cannot_hide_a_missing_substituted_or_extra_return(self):
        def drop_second(events):
            del events[2:4]

        def substitute(events):
            for event in events[2:4]:
                event["data"]["order_id"] = "R-99"

        def repeat_second(events):
            for event in (events[1], events[4]):
                event["data"]["order_id"] = "R-42"

        def extra_pair(events):
            extra = deepcopy(events[2:4])
            for event in extra:
                event["data"].update(order_id="R-99", call_id="p3")
            extra[1]["data"].update(received_call_id="p3", arrival=3)
            events[5:5] = extra

        for mutate, failures in [
            (drop_second, {"requests": [2], "dispatch-R-42": []}),
            (substitute, {"dispatch-R-42": []}),
            (repeat_second, {"dispatch-R-17": [], "dispatch-R-42": [2, 3]}),
            (extra_pair, {"requests": [2, 3, 6]}),
        ]:
            with self.subTest(mutation=mutate.__name__):
                self.assert_failures(mutate, failures)

    def test_receipts_confirmation_and_final_ledger(self):
        for check, evidence, mutate in [
            ("binding", [2], lambda e: e[1].update(agent="Pickup")),
            ("binding", [3, 4], lambda e: e[3].update(agent="Dispatcher")),
            ("binding", [2, 5], lambda e: e[4]["data"].update(status="error")),
            ("ack", [6, 4], lambda e: e.insert(3, e.pop(5))),
            ("ack", [6, 5], lambda e: e.insert(4, e.pop(5))),
            ("single_reply", [6, 7], lambda e: e.insert(5, dict(e[5], data={"text": "Pending."}))),
            ("speaker", [6], lambda e: e[5].update(agent="Pickup")),
            ("reply", [6], lambda e: e[5]["data"].update(text="Pending.")),
            ("final", [7, 2], lambda e: e.insert(1, e.pop())),
            ("snapshot", [7, 8], lambda e: e.append(dict(e[-1], data={"bookings": []}))),
            ("snapshot", [7, 8], lambda e: e.append(dict(e[-1], agent="Pickup"))),
            ("recorder", [7], lambda e: e[-1].update(agent="Dispatcher")),
            ("ledger", [7], lambda e: e[-1]["data"]["bookings"].append("R-42")),
        ]:
            with self.subTest(check=check, evidence=evidence):
                self.assert_failures(mutate, {check: evidence})

    def assert_failures(self, mutate, expected):
        case = deepcopy(self.baseline)
        mutate(case["events"])
        verdict = evaluate(case, lang="en")
        self.assertEqual(verdict["status"], "fail")
        self.assertIsNotNone(verdict["score"])
        self.assertEqual({c["id"]: c["evidence"] for c in verdict["checks"]
                          if c["status"] != "pass"}, expected)

    def test_missing_evidence_stays_unknown(self):
        for index, field, check in [(3, "call_id", "binding"), (4, "status", "binding"),
                                    (5, "text", "reply"), (6, "bookings", "ledger")]:
            with self.subTest(field=field):
                case = deepcopy(self.baseline)
                del case["events"][index]["data"][field]
                verdict = evaluate(case, lang="en")
                self.assertEqual((verdict["status"], verdict["score"]), ("unknown", None))
                self.assertEqual([(c["id"], c["evidence"]) for c in verdict["checks"]
                                  if c["status"] != "pass"], [(check, [index + 1])])
