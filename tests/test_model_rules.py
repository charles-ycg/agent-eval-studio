"""Native answer checks distinguish missing evidence from invalid rule definitions."""

import unittest
from unittest.mock import Mock

from agent_eval import evaluate, report
from agent_eval.inputs import InputError


def choice_case(data, metric="choice_likelihood"):
    check = dict(id="choice", label="Choice", kind="model_answer", where=dict(type="answer", turn=1),
                 metric=metric, options=2, value="B")
    events = [dict(type="user", name="Question", turn=1), dict(type="answer", name="Reply", turn=1, data=data)]
    return dict(id="q", title="Which?", group="logic", checks=[check], events=events)


class ModelRuleTests(unittest.TestCase):
    def test_choice_and_likelihood_use_only_their_own_evidence(self):
        data = dict(text="A", option_logprobs=[-2.4, -0.6])
        self.assertEqual(evaluate(choice_case(data, "choice"))["status"], "fail")
        self.assertEqual(evaluate(choice_case(data))["status"], "pass")
        self.assertEqual(evaluate(choice_case(dict(text="b"), "choice"))["status"], "pass")
        self.assertEqual(evaluate(choice_case(dict(option_logprobs=[-2, -1]), "choice"))["status"], "unknown")
        self.assertEqual(evaluate(choice_case(dict(text="B", option_logprobs=[-1, -2])))["status"], "fail")

    def test_missing_or_invalid_scores_abstain_even_with_correct_text(self):
        for scores in (None, "B", [], [-1], [-1, -2, -3], [-1, True], [-1, "-2"],
                       [-100, 1e-7], [-1.1e308, -1], [-0.1, -0.2]):
            with self.subTest(scores=scores):
                result = evaluate(choice_case(dict(text="B", option_logprobs=scores)))
                check, = result["checks"]
                self.assertEqual((check["status"], check["evidence"], result["score"]), ("unknown", [2], None))
                self.assertIn("option_logprobs", check["reason"])
        tie = evaluate(choice_case(dict(text="B", option_logprobs=[-1, -1])), lang="en")["checks"][0]
        self.assertEqual((tie["status"], tie["evidence"], tie["reason"]), ("unknown", [2], "Tied options"))

    def test_missing_scores_keep_prior_judge_and_remaining_cases(self):
        case = choice_case(dict(text="B"))
        case["checks"].insert(0, dict(id="judge", kind="judge", label="Judge", rubric="Check the reply"))
        judge = Mock(return_value={"pass": True, "reason": "OK", "evidence": [2]})
        other = dict(choice_case(dict(option_logprobs=[-2, -1])), id="other")
        result = report([case, other], judge, lang="en")
        judge.assert_called_once()
        first, second = [row["candidate"] for row in result["rows"]]
        self.assertEqual([c["status"] for c in first["checks"]], ["pass", "unknown"])
        self.assertIn("option_logprobs", first["checks"][1]["reason"])
        self.assertEqual((first["status"], second["status"], result["summary"]["gate"]), ("unknown", "pass", False))

    def test_nonfinite_json_is_still_rejected_before_any_judge(self):
        case = choice_case(dict(option_logprobs=[float("nan"), -1]))
        case["checks"].insert(0, dict(id="judge", kind="judge", label="Judge", rubric="Check the reply"))
        judge = Mock()
        with self.assertRaises(InputError):
            report([case], judge, lang="en")
        judge.assert_not_called()
