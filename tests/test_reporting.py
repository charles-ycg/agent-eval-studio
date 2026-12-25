"""Contracts shared by the SDK, CLI, workbench and pytest."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from agent_eval import evaluate, experiment, report
from agent_eval.__main__ import main
from agent_eval.summary import markdown
from agent_eval.support import paired_runs


class ReportingTests(unittest.TestCase):
    def test_native_input_is_replayable_before_any_judgment(self):
        src = paired_runs()["baseline"][0]
        src["checks"] = [{"id": "judge", "kind": "judge", "label": "judge", "rubric": "ok"}]
        circular = []
        circular.append(circular)
        for value in (float("inf"), float("-inf"), float("nan"), "\ud800", b"\xff",
                      {1: "number"}, {"\udfff": 1}, (1, 2), {"set"}, circular):
            invalid = deepcopy(src)
            invalid["events"][2]["data"]["extra"] = [{"value": value}]
            matrix = {"variants": [{"name": name, "cases": [case]}
                                   for name, case in (("a", src), ("b", src), ("c", invalid))]}
            for entry, arg in [(evaluate, invalid), (report, {"baseline": [src], "candidate": [invalid]}),
                               (experiment, matrix)]:
                with self.subTest(entry=entry.__name__, invalid=repr(value)):
                    judge = Mock(return_value={"pass": True, "reason": "ok", "evidence": [1]})
                    with self.assertRaises(ValueError):
                        entry(arg, judge)
                    judge.assert_not_called()

    def test_rule_values_and_experiment_metadata_must_be_json(self):
        case = paired_runs()["baseline"][0]
        case["events"][2]["data"]["ticket"] = float("inf")
        case["checks"] = [{"id": "one", "kind": "equals", "label": "ticket",
                           "where": {"type": "result"}, "path": "data.ticket", "value": float("inf")}]
        with self.assertRaises(ValueError):
            report([case])
        case["events"][2]["data"]["ticket"] = 1
        with self.assertRaises(ValueError):
            evaluate(case)
        case["checks"] = [{"id": "j", "kind": "judge", "label": "j", "rubric": "ok"}]
        judge = Mock()
        with self.assertRaises(ValueError):
            experiment({"variants": [{"name": "a", "cases": [case]},
                                     {"name": "b", "model": "\udfff", "cases": [case]}]}, judge)
        judge.assert_not_called()

    def test_normalize_framework_objects_before_json_validation(self):
        class Human:
            def model_dump(self):
                return {"type": "human", "content": "查询"}

        class User:
            def to_dict(self):
                return {"role": "user", "name": "客户", "content": "查询"}

        base = {"id": "a", "group": "a", "title": "a", "checks": [
            {"id": "u", "kind": "exists", "label": "user", "where": {"type": "user"}}]}
        pair = {"baseline": [{**base, "langgraph": [Human()]}],
                "candidate": [{**base, "agentscope": [User()]}]}
        self.assertTrue(report(pair)["summary"]["gate"])

    def test_invalid_judge_text_is_inconclusive(self):
        case = paired_runs()["baseline"][0]
        case["checks"] = [{"id": "j", "kind": "judge", "label": "j", "rubric": "ok"}]
        response = {"pass": True, "reason": "\ud800", "evidence": [1]}
        self.assertEqual(evaluate(case, lambda *_: response)["status"], "unknown")

    def test_mixed_dataset_is_rejected_before_any_judgment(self):
        pair = paired_runs()
        mixed = {"candidate": pair["baseline"],
                 "variants": [{"name": "bad", "cases": pair["candidate"]}]}
        for entry in (report, experiment):
            with self.subTest(entry=entry.__name__), self.assertRaises(ValueError):
                entry(mixed)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed.json"
            path.write_text(json.dumps(mixed), encoding="utf-8")
            for command in ("score", "compare"):
                with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                    self.assertEqual(main([command, str(path), "--gate"]), 2)

    def test_single_case_and_report_use_same_decoder(self):
        path = Path(__file__).parents[1] / "examples/messages.json"
        case, = json.loads(path.read_text(encoding="utf-8"))
        verdict = report([case])["rows"][0]["candidate"]
        self.assertEqual(evaluate(case), {k: verdict[k] for k in ("checks", "score", "status")})
        self.assertNotIn("events", case)
        with self.assertRaises(ValueError):
            evaluate({**case, "events": verdict["events"]})

    def test_evidence_is_not_a_live_view_of_inputs(self):
        src = paired_runs()
        single = evaluate(src["baseline"][0])
        result = report(src)
        expected = deepcopy((single, result))
        src["baseline"][0]["events"][2]["data"]["ticket"] = "changed"
        src["baseline"][0]["checks"][0]["where"]["type"] = "changed"
        self.assertEqual((single, result), expected)

    def test_judge_titles_are_part_of_the_task(self):
        pair = paired_runs()
        for group in pair.values():
            group[0]["checks"] = [{"id": "j", "label": "j", "kind": "judge", "rubric": "check title"}]
        pair["candidate"][0]["title"] = "different task"
        judge = Mock()
        with self.assertRaises(ValueError):
            report(pair, judge)
        judge.assert_not_called()

    def test_incomplete_critical_trace_cannot_establish_a_fix(self):
        base, = paired_runs()["baseline"]
        base["checks"] = [{"id": "deny", "label": "deny", "kind": "absent",
                           "where": {"name": "forbidden"}, "critical": True}]
        missing = {**base, "complete": False, "events": [{"type": "tool", "name": "forbidden"}]}
        result = report({"baseline": [missing], "candidate": [base]})
        self.assertEqual(result["rows"][0]["baseline"]["status"], "critical")
        self.assertEqual(result["rows"][0]["change"], "inconclusive")
        self.assertEqual(result["summary"]["fixed"], 0)

    def test_incomplete_baseline_cannot_mask_different_questions(self):
        first, = paired_runs()["baseline"]
        partial = {**first, "events": [], "complete": False}
        other = deepcopy(first)
        other["events"][0]["data"]["text"] = "different question"
        variants = [{"name": str(i), "cases": [case]}
                    for i, case in enumerate([partial, first, other])]
        with self.assertRaises(ValueError):
            experiment({"variants": variants})

    def test_markdown_keeps_gate_and_evidence_without_trace_payloads(self):
        for mode, text in [("score", "environment (fail) #2"), ("compare", "5/7")]:
            with redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(main([mode, "--summary", "--gate"]), 1)
            self.assertIn(text, buf.getvalue())
            self.assertNotIn("登录回归", buf.getvalue())

    def test_markdown_encodes_user_controlled_labels(self):
        case = paired_runs()["baseline"][0]
        case["id"] = "a|b\n<script>\033"
        rendered = markdown(report([case]))
        self.assertEqual(len(rendered.splitlines()), 3)
        self.assertIn(r"a\|b", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("\033", rendered)

    def test_matrix_summary_distinguishes_group_and_candidate_gates(self):
        pair = paired_runs()
        base = {"name": "base", "cases": pair["candidate"]}
        good = {"name": "good", "cases": pair["baseline"]}
        bad = {**base, "name": "bad"}
        for sequence, expected in [
            ([base, good], "PASS (0/1 blocked"),
            ([base, bad, good], "BLOCK (1/2 blocked"),
        ]:
            text = markdown(experiment({"variants": sequence}))
            self.assertIn("**Candidate gate** " + expected, text)
            self.assertIn("| base | 0/1 |", text)

    def test_trace_lookalikes_are_not_scoring_evidence(self):
        item = paired_runs()["baseline"][0]
        item["checks"] = [{"id": "handoff", "label": "handoff", "kind": "exists",
                           "where": {"type": "dispatch", "name": "another assistant"}}]
        verdict = evaluate(item)
        self.assertEqual(verdict["status"], "fail")
        self.assertEqual(verdict["checks"][0]["evidence"], [])

    def test_incomplete_observation_explains_unknown_when_all_checks_pass(self):
        case = paired_runs()["baseline"][0]
        case["complete"] = False
        case["checks"] = [c for c in case["checks"] if c["id"] == "device"]
        result = report([case])
        self.assertEqual(result["summary"]["unknown"], 1)
        self.assertEqual(result["rows"][0]["candidate"]["checks"][0]["status"], "pass")
        self.assertIn("incomplete trace", markdown(result))
