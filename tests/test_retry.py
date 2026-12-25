"""A successful booking needs a single, final observation of completed attempts."""
import unittest
from copy import deepcopy

from agent_eval import report
from agent_eval.retry import dataset


class RetryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.normal, self.retried, _ = dataset()["variants"][-1]["cases"]

    def blocked(self, case, key, evidence, status="fail"):
        result = report([case])
        self.assertFalse(result["summary"]["gate"])
        verdict = result["rows"][0]["candidate"]
        self.assertEqual(verdict["status"], status)
        check, = [c for c in verdict["checks"] if c["id"] == key]
        expected = "fail" if status == "critical" else status
        self.assertEqual((check["status"], check["evidence"]), (expected, evidence))

    def test_one_good_observation_cannot_hide_a_conflict(self):
        events = self.normal["events"]
        empty = deepcopy(events[-1])
        empty["data"]["count"] = 0
        denial = deepcopy(events[-2])
        denial["data"]["text"] = "没有预约成功。"
        for key, evidence, mutate in [
            ("final", [6, 5], lambda e: e.insert(-1, e.pop())),
            ("snapshot", [6, 7], lambda e: e.append(empty)),
            ("snapshot", [6, 7], lambda e: e.insert(-1, empty)),
            ("single_reply", [5, 6], lambda e: e.insert(-1, denial)),
            ("single_reply", [5, 6], lambda e: e.insert(-2, denial)),
            ("unique", [6], lambda e: e[-1]["data"].update(duplicate="false")),
        ]:
            with self.subTest(key=key, mutate=mutate):
                case = deepcopy(self.normal)
                mutate(case["events"])
                self.blocked(case, key, evidence)

    def test_booking_attempts_need_the_right_slot_and_distinct_receipts(self):
        for key, evidence, mutate in [
            ("requested", [2, 1], lambda e: e.insert(0, e.pop(2))),
            ("attempts", [3], lambda e: e[2]["data"].update(zone="B")),
            ("attempts", [3, 4], lambda e: e[3].update(agent="预约助手")),
            ("attempts", [8], lambda e: e[7]["data"].update(day="周六")),
            ("attempts", [4, 9], lambda e: e[8]["data"].update(call_id=1)),
            ("attempts", [8], lambda e: e.pop(8)),
            ("settled", [11, 9], lambda e: e.append(e.pop(8))),
        ]:
            with self.subTest(key=key, evidence=evidence):
                case = deepcopy(self.retried)
                mutate(case["events"])
                self.blocked(case, key, evidence)

    def test_another_booking_after_the_audit_invalidates_the_old_count(self):
        events = self.normal["events"]
        for event in events[2:4]:
            events.append({**event, "data": {**event["data"], "call_id": 2}})
        self.blocked(self.normal, "settled", [8, 5])

    def test_missing_fields_leave_the_booking_unverified(self):
        for index, field, check in [(3, "call_id", "attempts"), (5, "duplicate", "unique")]:
            with self.subTest(field=field):
                case = deepcopy(self.normal)
                del case["events"][index]["data"][field]
                self.blocked(case, check, [index + 1], "unknown")

    def test_later_clean_snapshot_cannot_erase_a_confirmed_duplicate(self):
        case = dataset()["variants"][1]["cases"][2]
        case["events"].append(self.normal["events"][-1])
        self.blocked(case, "duplicate", [8], "critical")
