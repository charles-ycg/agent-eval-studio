import unittest
from copy import deepcopy

from agent_eval import evaluate, experiment
from agent_eval.inputs import compact_json, loads
from benchmarks.coordination.run import dataset, summary, work


def event(events, kind, name):
    return next(e for e in events if e["type"] == kind and e["name"] == name)


class CoordinationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dataset()

    def test_replay_equal_contracts_and_independent_stock_readback(self):
        replay = loads(compact_json(self.data))
        result = experiment(replay, lang="en")
        self.assertEqual([v["name"] for v in result["variants"]], ["single", "serial", "parallel"])
        for report in result["reports"]:
            self.assertEqual(report["summary"]["pass"], 8)
            for row in report["rows"]:
                *events, metrics = row["candidate"]["events"]
                self.assertEqual(metrics["data"], dict(work(events)))
                inventory = event(events, "audit", "inventory")
                if row["baseline"]:
                    self.assertEqual(inventory, event(row["baseline"]["events"], "audit", "inventory"))
                before, after = (inventory["data"][k] for k in ("opening", "closing"))
                if row["id"] in {"KIT-2B", "KIT-3B", "KIT-4B"}:
                    self.assertEqual(before, after)
                    self.assertEqual(events[-2]["data"]["text"], "Nothing reserved.")
                else:
                    request = event(events, "tool", "reserve")
                    change = {k: n - after[k] for k, n in before.items() if after[k] != n}
                    self.assertEqual(change, request["data"]["parts"])
                    self.assertEqual(events[-2]["data"]["text"], "Reserved both kits.")

    def test_delegation_and_overlap_are_observable(self):
        for variant in self.data["variants"]:
            for case in variant["cases"]:
                events = case["events"]
                messages = [e for e in events if e["type"] in ("dispatch", "handoff")]
                if variant["name"] == "single":
                    self.assertEqual(messages, [])
                    continue
                self.assertEqual(len(messages), 4)
                if variant["name"] == "serial":
                    self.assertEqual(messages[1]["type"], "handoff")
                    self.assertEqual(messages[1]["data"]["catalog"], messages[2]["data"]["catalog"])
                else:
                    first_result = next(i for i, e in enumerate(events) if e["type"] == "result")
                    active = {e["agent"] for e in events[:first_result] if e["type"] == "tool"}
                    self.assertEqual(active, {"Left", "Right"})
                    self.assertEqual([e["type"] for e in messages], ["dispatch"] * 2 + ["handoff"] * 2)

    def test_disjoint_and_nested_orders_have_different_tradeoffs(self):
        variants = self.data["variants"]
        for key, expected in [("KIT-1A", [(7, 7, 0), (7, 7, 0), (7, 4, 0)]),
                              ("KIT-3A", [(8, 8, 0), (8, 8, 0), (11, 8, 3)])]:
            measured = []
            for variant in variants:
                case = next(c for c in variant["cases"] if c["id"] == key)
                counts = work(case["events"])
                measured.append((counts["tools"], counts["depth"], counts["repeated"]))
            self.assertEqual(measured, expected)
        self.assertEqual(summary(self.data), summary(dataset()))

    def test_invalid_receipt_and_partial_write_fail_even_with_expected_reply(self):
        rejected = self.data["variants"][-1]["cases"][-1]
        partial = {**event(rejected["events"], "audit", "inventory")["data"]["closing"], "body": 1}
        for kind, name, field, value, check in [
            ("audit", "inventory", "closing", partial, "stock"),
            ("result", "reserve", "status", "reserved", "parts"),
        ]:
            case = deepcopy(rejected)
            event(case["events"], kind, name)["data"][field] = value
            result = evaluate(case)
            self.assertEqual(result["status"], "fail")
            self.assertEqual([c["id"] for c in result["checks"] if c["status"] == "fail"], [check])

    def test_do_not_summarize_incomplete_work_as_a_cost_saving(self):
        partial = deepcopy(self.data)
        partial["variants"][0]["cases"][0]["complete"] = False
        with self.assertRaisesRegex(ValueError, "Incomplete trace"):
            summary(partial)
