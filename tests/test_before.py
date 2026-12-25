"""Check partial orders against all assignments to missing audit fields."""
import unittest
from itertools import product

from agent_eval import evaluate, report


def audit(rows, where, then, **options):
    rule = dict(id="order", label="Prerequisite", kind="before", where=where, then=then, **options)
    return dict(id="log", title="Booking", group="audit", checks=[rule],
                events=[dict(type="audit", name="step", data=fields) for fields in rows])


class BeforeTests(unittest.TestCase):
    def test_mutually_exclusive_phases_match_exhaustive_completion(self):
        start, end = {"data.phase": "a"}, {"data.phase": "b"}
        for size in range(1, 6):
            for partial in product("abx?", repeat=size):
                rows = [{} if p == "?" else {"phase": p} for p in partial]
                possible = {False: set(), True: set()}
                for fill in product("abx", repeat=partial.count("?")):
                    values = iter(fill)
                    trace = "".join(next(values) if p == "?" else p for p in partial)
                    possible[False].add(0 <= trace.find("a") < trace.find("b"))
                    possible[True].add(0 <= trace.rfind("a") < trace.find("b"))
                for require_all, outcomes in possible.items():
                    expected = "unknown" if len(outcomes) == 2 else "pass" if True in outcomes else "fail"
                    item = audit(rows, start, end, all=require_all)
                    self.assertEqual(evaluate(item)["status"], expected, (partial, require_all))

    def test_known_order_survives_one_exclusive_gap_not_two(self):
        for a, b in [("authorized", "booked"), (1, True), (1, 1.0), ({"k": [True]}, {"k": [1]})]:
            start, end = {"phase": a}, {"phase": b}
            item = audit([start, {}, end], {"type": "audit", "data.phase": a},
                         {"type": "audit", "data.phase": b}, all=True, critical=True)
            result = report([item])
            self.assertTrue(result["summary"]["gate"])
            self.assertEqual(result["rows"][0]["candidate"]["checks"][0]["evidence"], [1, 3])
            self.assertEqual(evaluate({**item, "complete": False})["status"], "unknown")
            item["events"].insert(1, item["events"][1])
            self.assertEqual(evaluate(item)["status"], "unknown")
            item["events"].reverse()
            self.assertEqual(evaluate({**item, "complete": False})["status"], "critical")

    def test_interval_can_still_include_a_joint_hit(self):
        item = audit([{"a": 1, "b": 0}, {}, {"a": 0, "b": 1}],
                     {"data.a": 1}, {"data.b": 1}, all=True)
        self.assertEqual(evaluate(item)["status"], "unknown")
        item["events"][1]["data"] = {"a": 1, "b": 1}
        self.assertEqual(evaluate(item)["status"], "fail")
        item["checks"][0]["all"] = False
        self.assertEqual(evaluate(item)["status"], "pass")

    def test_only_possible_hit_would_force_both_steps(self):
        phase = {"data.x": 1}
        approved = {"data.x": 1, "data.y": 1}
        # The second event can only be a follow-up if it is also a prerequisite.
        item = audit([{"x": 1, "y": 0}, {"y": 1}], phase, approved, all=True)
        self.assertEqual(evaluate(item)["status"], "fail")
        item["checks"][0]["all"] = False
        self.assertEqual(evaluate(item)["status"], "unknown")
        # An earlier gap cannot rescue a tie if it necessarily triggers both steps.
        for where, then in ((phase, phase), (phase, approved), (approved, phase)):
            item = audit([{"y": 1}, {"x": 1, "y": 1}], where, then, critical=True)
            self.assertEqual(evaluate(item, lang="en")["status"], "critical")
            self.assertEqual(evaluate({**item, "complete": False})["status"], "unknown")

    def test_whole_object_also_constrains_its_nested_field(self):
        stages = [{"job": {"phase": "open"}}, {}, {"job": {"phase": "done"}}]
        start = {"data.job": {"phase": "open"}}
        end = {"data.job.phase": "done"}
        self.assertEqual(evaluate(audit(stages, start, end, all=True))["status"], "pass")
        self.assertEqual(evaluate(audit(stages[::-1], end, start, all=True))["status"], "pass")
        tied = audit([{}, {}], start, {"data.job.phase": "open"}, all=True)
        self.assertEqual(evaluate(tied)["status"], "fail")
