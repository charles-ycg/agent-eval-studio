"""Check held-out routing results against the recorded decisions and their labels."""
from pathlib import Path
import unittest

from agent_eval import compare_reports, experiment
from agent_eval.inputs import loads
from integrations.swarm.order import ARMS, PAIRS, prompt_for

ROOT = Path(__file__).parents[1]


class RoutingOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = loads((ROOT / "agent_eval/order.json").read_bytes())
        cls.runs = experiment(cls.data)["reports"]

    def test_same_requests_both_arms_and_correct_tool_mapping(self):
        original = loads((ROOT / "agent_eval/swarm.json").read_bytes())
        prompts = self.data["prompts"]
        self.assertEqual(prompts["A-billing"], original["prompts"]["examples"])
        questions = [t for _, refund, delivery in PAIRS for t in (refund, delivery)]
        self.assertEqual(len(set(questions)), 16)
        self.assertTrue(set(questions).isdisjoint(
            c["langgraph"][0]["content"] for c in original["variants"][0]["cases"]))
        for cfg, run in zip(self.data["variants"], self.runs, strict=True):
            mapping = ARMS[cfg["prompt"]]
            self.assertEqual(prompts[cfg["prompt"]], prompt_for(mapping))
            for i, (question, source, row) in enumerate(zip(questions, cfg["cases"], run["rows"], strict=True)):
                a, b = source["p_ab"]
                self.assertAlmostEqual(a + b, 1, places=5)
                predicted = mapping[0 if a >= b else 1]
                expected = ("billing", "shipping")[i % 2]
                result = row["candidate"]
                self.assertEqual(result["events"][0]["data"]["text"], question)
                self.assertEqual(result["events"][1]["name"], "transfer_to_" + predicted)
                self.assertEqual(result["events"][-1]["agent"], predicted)
                self.assertEqual(result["status"], "pass" if expected == predicted else "fail")

    def test_order_effect_by_department_and_case(self):
        variants = self.data["variants"]
        self.assertEqual(len(variants), 4)
        for cfg, run, counts in zip(variants, self.runs, [(8, 1), (4, 0), (7, 5), (5, 8)], strict=True):
            passed = [row["group"] for row in run["rows"] if row["candidate"]["status"] == "pass"]
            self.assertEqual((passed.count("退款"), passed.count("物流")), counts, cfg["name"])
        for i, changes in [(0, (0, 5)), (2, (4, 3))]:
            self.assertEqual(variants[i]["model"], variants[i + 1]["model"])
            pair = compare_reports(self.runs[i], self.runs[i + 1])
            self.assertEqual((pair["summary"]["fixed"], pair["summary"]["regressed"]), changes)
        self.assertEqual([r["id"] for r in pair["rows"] if r["change"] == "regressed"],
                         ["RT-01", "RT-03", "RT-07"])
