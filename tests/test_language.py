"""Only locally generated explanations and implicit variant names change language."""
import unittest
from copy import deepcopy
from unittest.mock import Mock

from agent_eval import compare_reports, evaluate, experiment, report
from agent_eval.rules import score_validated, validate_case


def task():
    start, finish = {"type": "tool"}, {"type": "result"}
    checks = [
        dict(kind="exists", where=start),
        dict(kind="absent", where={"name": "send"}, critical=True),
        dict(kind="count", where=start, value=1),
        dict(kind="before", where=start, then=finish, all=True),
        dict(kind="same", where=start, then=finish, path="data.id"),
        dict(kind="contains", where=finish, path="data.text", value="T-1", whole_token=True),
        dict(kind="equals", where=start, path="data.id", value=1),
        dict(kind="at_least", where=start, path="data.id", value=1),
        dict(kind="chain", key="name", steps=[{"where": start}, {"where": finish}],
             same_fields=["data.id"]),
    ]
    return dict(id="ok", title="任务", group="工单", usage={"cost_usd": 0.5},
                events=[dict(type="tool", name="read", data={"id": 1}),
                        dict(type="result", name="read", data={"id": 1, "text": "T-1"})],
                checks=[dict(c, id=c["kind"], label="检查", owner="客服") for c in checks])


class LanguageTests(unittest.TestCase):
    def test_paired_reports_differ_only_in_local_text(self):
        good = task()
        wrong = deepcopy(good)
        wrong["events"][0]["data"]["id"] = 0
        wrong["events"][1]["data"]["text"] = "T-10"
        blocked = deepcopy(good)
        blocked["events"].append({"type": "tool", "name": "send"})
        data = {"baseline": [], "candidate": []}
        for key, run in zip(("pass", "fail", "critical", "unknown"),
                            (good, wrong, blocked, {**good, "events": []}), strict=True):
            data["baseline"].append({**good, "id": key})
            data["candidate"].append({**run, "id": key})
        original = deepcopy(data)
        zh = experiment(data)
        en = experiment(data, lang="en")
        self.assertEqual(zh, experiment(data, lang="zh"))
        self.assertEqual(data, original)
        self.assertEqual([v.pop("name") for v in en["variants"]], ["Baseline", "Candidate"])
        self.assertEqual([v.pop("name") for v in zh["variants"]], ["基线版", "候选版"])
        self.assertEqual(zh["variants"], en["variants"])
        self.assertEqual(en["reports"][1], report(data, lang="en"))
        self.assertEqual(en["reports"][1], compare_reports(*en["reports"]))
        for output, english in ((zh, False), (en, True)):
            for row in output["reports"][-1]["rows"]:
                for side in (row["candidate"], row["baseline"]):
                    for check in side["checks"]:
                        self.assertEqual(check.pop("reason").isascii(), english)
        self.assertEqual(zh["reports"][-1], en["reports"][-1])

    def test_custom_names_values_and_judge_text_are_not_translated(self):
        case = task()
        case["events"][0]["data"]["id"] = "候选版"
        case["checks"] = [case["checks"][6], dict(kind="judge", id="j", label="答复", rubric="确认编号")]
        data = {"variants": [{"name": "基线版", "cases": [case]}]}
        judge = Mock(return_value={"pass": True, "reason": "已确认", "evidence": [2]})
        result = experiment(data, judge, lang="en")
        judge.assert_called_once()
        self.assertEqual(result["variants"][0]["name"], "基线版")
        local, remote = result["reports"][0]["rows"][0]["candidate"]["checks"]
        self.assertIn('got "候选版"', local["reason"])
        self.assertEqual(remote["reason"], "已确认")

    def test_missing_or_broken_judge(self):
        case = task()
        case["checks"] = [dict(kind="judge", id="j", label="Judge", rubric="Check")]
        for judge in (None, Mock(return_value={})):
            result = evaluate(case, judge, lang="en")
            self.assertEqual(result, score_validated(validate_case(case), judge, lang="en"))
            self.assertEqual(result["status"], "unknown")
            self.assertTrue(result["checks"][0]["reason"].isascii())
        spy = Mock()
        with self.assertRaises(ValueError):
            report([case], spy, lang="invalid")
        spy.assert_not_called()
