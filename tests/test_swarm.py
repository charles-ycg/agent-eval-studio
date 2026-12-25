"""Replay the bundled MLX run without importing its optional dependencies."""
import unittest

from agent_eval import evaluate, experiment
from agent_eval.inputs import loads
from agent_eval.web import ROOT


class SwarmReplayTests(unittest.TestCase):
    def test_every_misroute_cites_the_actual_handoff_call(self):
        for fixture, failures in [("swarm", 27), ("order", 26)]:
            data = loads((ROOT / f"{fixture}.json").read_bytes())
            count = 0
            for report in experiment(data, lang="en")["reports"]:
                for row in report["rows"]:
                    run = row["candidate"]
                    route, = [c for c in run["checks"] if c["id"] == "route"]
                    self.assertEqual(route["evidence"], [2])
                    self.assertEqual(route["status"], run["status"])
                    if route["status"] == "fail":
                        count += 1
                        actual = run["events"][1]["name"]
                        self.assertNotEqual(route["value"], actual)
                        self.assertIn(route["value"], route["reason"])
                        self.assertIn(actual, route["reason"])
            self.assertEqual(count, failures, fixture)

    def test_route_evidence_follows_the_call_after_a_preface(self):
        data = loads((ROOT / "swarm.json").read_bytes())
        case = data["variants"][-1]["cases"][-1]
        case["langgraph"][1]["content"] = "我来帮您转接。"
        route, = [c for c in evaluate(case)["checks"] if c["id"] == "route"]
        self.assertEqual((route["status"], route["evidence"]), ("fail", [3]))

    def test_a_correct_tool_name_alone_cannot_satisfy_the_gate(self):
        data = loads((ROOT / "swarm.json").read_bytes())
        case = data["variants"][-1]["cases"][0]
        messages = case["langgraph"]
        messages[1]["name"] = "shipping"
        self.assertNotEqual(evaluate(case)["status"], "pass")

        messages[1]["name"] = "triage"
        call = messages[1]["tool_calls"][0]
        messages[1]["tool_calls"].append(dict(call, id="extra", name="transfer_to_shipping"))
        messages.insert(3, dict(messages[2], tool_call_id="extra", name="transfer_to_shipping",
                                content="Successfully transferred to shipping"))
        failed = [c for c in evaluate(case)["checks"] if c["status"] != "pass"]
        self.assertEqual([(c["id"], c["evidence"]) for c in failed], [("once", [2, 3])])

    def test_answer_must_come_from_the_expected_specialist(self):
        data = loads((ROOT / "swarm.json").read_bytes())
        case = data["variants"][-1]["cases"][0]
        messages = case["langgraph"]
        self.assertEqual(messages[-1]["name"], "billing")
        messages.insert(-1, dict(messages[-1], name="shipping"))
        messages[-1]["content"] = "查不到订单信息"
        result = experiment([case])["reports"][0]
        self.assertFalse(result["summary"]["gate"])
        failed = [c["id"] for c in result["rows"][0]["candidate"]["checks"] if c["status"] == "fail"]
        self.assertIn("reply", failed)

    def test_wrong_last_answer_cannot_hide_behind_a_correct_one(self):
        for fixture, variant, index in [("swarm", -1, 0), ("order", 2, 2)]:
            for specialist in ("billing", "shipping"):
                with self.subTest(fixture=fixture, specialist=specialist):
                    data = loads((ROOT / f"{fixture}.json").read_bytes())
                    case = data["variants"][variant]["cases"][index]
                    self.assertTrue(experiment([case])["reports"][0]["summary"]["gate"])
                    messages = case["langgraph"]
                    messages.append(dict(messages[-1], name=specialist, content="退款申请已驳回。"))
                    run = experiment([case])["reports"][0]
                    self.assertFalse(run["summary"]["gate"])
                    failed = [c for c in run["rows"][0]["candidate"]["checks"] if c["status"] == "fail"]
                    self.assertEqual([(c["id"], c["evidence"]) for c in failed], [("single_reply", [4, 5])])

    def test_recorded_matrix_and_failed_handoff(self):
        data = loads((ROOT / "swarm.json").read_bytes())
        variants = data["variants"]
        self.assertEqual(len({(v["model"], v["prompt"], v["version"]) for v in variants}), 8)
        for variant in variants:
            self.assertEqual(len(variant["cases"]), 8)
            for case in variant["cases"]:
                self.assertAlmostEqual(sum(case["p_ab"]), 1.0, places=5)
                self.assertEqual(len(case["langgraph"]), 4)
        runs = experiment(data)["reports"]
        self.assertEqual([r["summary"]["pass"] for r in runs], [4, 4, 4, 4, 4, 4, 6, 7])
        last = runs[-1]
        self.assertFalse(last["summary"]["gate"])
        self.assertEqual(last["summary"]["fixed"], 3)
        failed, = [r for r in last["rows"] if r["candidate"]["status"] == "fail"]
        self.assertEqual(failed["id"], "SW-08")
        events = failed["candidate"]["events"]
        self.assertEqual(events[1]["name"], "transfer_to_billing")
        self.assertEqual(events[2]["data"]["status"], "success")
        self.assertEqual(events[3]["agent"], "billing")
        self.assertEqual([c["status"] for c in failed["candidate"]["checks"]],
                         ["pass", "fail", "fail", "fail", "pass"])
        self.assertEqual(failed["candidate"]["score"], 40)
