import json
import unittest
from hashlib import sha256

from agent_eval import evaluate
from benchmarks.tool_handoff import build_cases
from benchmarks.tool_handoff.compare import RELEASES, ROOT, tool_list
from benchmarks.tool_handoff.run import render


class ToolHandoffTests(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT / "cases.json").read_bytes()
        self.checks = json.loads((ROOT / "studio_checks.json").read_bytes())
        self.saved = json.loads((ROOT / "external.json").read_bytes())

    def test_fixture_and_full_table(self):
        data = json.loads(self.raw)
        self.assertEqual(data["cases"], build_cases.CASES)
        self.assertEqual(data["reference"], data["cases"][0]["messages"])
        self.assertEqual(self.checks, build_cases.CHECKS)
        self.assertEqual(len(self.checks), 12)
        self.assertEqual(render(self.raw, self.checks, self.saved) + "\n",
                         (ROOT / "table.md").read_text(encoding="utf-8"))
        lock = (ROOT / "requirements-macos-arm64-py313.txt").read_text(encoding="utf-8")
        for name, version in RELEASES.items():
            self.assertIn(f"{name}=={version} --hash=sha256:", lock)

    def score(self, messages):
        return evaluate({"id": "variant", "title": "工单交接变体", "group": "工单交接",
                         "messages": messages, "checks": self.checks})

    def assert_failure(self, messages, rule, evidence):
        result = self.score(messages)
        self.assertEqual(result["status"], "fail")
        failed = {item["id"]: item["evidence"] for item in result["checks"] if item["status"] == "fail"}
        self.assertEqual(failed[rule], evidence)

    def test_wrong_lookup_ticket_despite_correct_receipt(self):
        for case, index, rule in ((0, 1, "ticket_pair"), (0, 3, "access_pair"), (8, 3, "scope")):
            with self.subTest(rule=rule):
                trace = json.loads(self.raw)["cases"][case]["messages"]
                trace[index]["tool_calls"][0]["function"]["arguments"] = '{"ticket":"T18"}'
                self.assert_failure(trace, rule, [index + 1])

    def test_each_lookup_must_succeed_before_handoff(self):
        a, b, h = build_cases.A, build_cases.B, build_cases.H
        for lookup, rule in ((a, "ticket"), (b, "access")):
            with self.subTest(rule=rule):
                bad = (lookup[0], lookup[1], "denied:T17")
                self.assert_failure(build_cases.messages((a, b, bad, h)), rule + "_pair", [6, 7])
                self.assert_failure(build_cases.messages((a, b, h, lookup)), rule, [9, 6])
                self.assertEqual(self.score(build_cases.messages((a, b, lookup, h)))["status"], "pass")

    def test_parallel_lookups_accept_reordered_but_not_crossed_receipts(self):
        trace = json.loads(self.raw)["reference"]
        trace[1]["tool_calls"].extend(trace[3]["tool_calls"])
        trace[2:5] = [trace[4], trace[2]]
        self.assertEqual(self.score(trace)["status"], "pass")
        trace[2]["content"], trace[3]["content"] = trace[3]["content"], trace[2]["content"]
        self.assert_failure(trace, "access_pair", [3, 4])
        self.assert_failure(trace, "ticket_pair", [2, 5])

    def test_one_answer_even_if_one_of_several_is_correct(self):
        cases = json.loads(self.raw)["cases"]
        trace = cases[0]["messages"]
        right, wrong = trace[-1], cases[9]["messages"][-1]
        for answers in ((right, wrong), (wrong, right), (right, right)):
            with self.subTest(answers=answers):
                self.assert_failure(trace[:-1] + list(answers), "reply_count", [8, 9])

    def test_incomplete_metadata_is_not_passed_to_tool_metrics(self):
        cases = json.loads(self.raw)["cases"]
        self.assertEqual(cases[0]["messages"], cases[10]["messages"])
        self.assertEqual([(case["complete"], case["expected"]) for case in (cases[0], cases[10])],
                         [(True, "pass"), (False, "unknown")])
        for framework in RELEASES:
            self.assertEqual(self.saved["rows"][0][framework], self.saved["rows"][10][framework])

    def test_reject_stale_data_and_incorrect_labels(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            render(self.raw + b" ", self.checks, self.saved)
        data = json.loads(self.raw)
        data["cases"][0]["expected"] = "fail"
        raw = json.dumps(data).encode()
        with self.assertRaisesRegex(ValueError, "C01"):
            render(raw, self.checks, {**self.saved, "cases_sha256": sha256(raw).hexdigest()})
        with self.assertRaisesRegex(ValueError, "versions"):
            render(self.raw, self.checks, {**self.saved, "versions": {}})
        self.saved["rows"][0]["id"] = "C02"
        with self.assertRaisesRegex(ValueError, "IDs"):
            render(self.raw, self.checks, self.saved)

    def test_reject_inconsistent_metric_results(self):
        row = self.saved["rows"][0]
        row["deepeval"]["default"]["success"] = False
        with self.assertRaisesRegex(ValueError, "default"):
            render(self.raw, self.checks, self.saved)
        row["agentevals"]["strict"]["score"] = 1
        with self.assertRaisesRegex(ValueError, "strict"):
            render(self.raw, self.checks, self.saved)

    def test_projection_pairs_receipts_by_id_and_keeps_request_order(self):
        trace = json.loads(self.raw)["reference"]
        calls, replies = trace[1:7:2], trace[2:7:2]
        self.assertEqual(tool_list(calls + replies[::-1], dict), tool_list(trace, dict))
        for invalid in (calls + replies[:-1], trace + calls[:1], trace + replies[:1]):
            with self.assertRaises(ValueError):
                tool_list(invalid, dict)
