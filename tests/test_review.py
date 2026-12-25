"""A saved verdict, including a paid judge's explanation, must survive review."""

import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

from agent_eval import experiment, load_example, report
from agent_eval.inputs import compact_json, equal, loads
from agent_eval.review import compare_tasks, review, task_runs
from agent_eval.sharing import aggregate


def judged(key):
    return {"id": key, "group": "Orders", "title": "Check receipt",
            "events": [{"type": "user", "name": "request", "data": {"id": key}},
                       {"type": "answer", "name": "reply"}],
            "checks": [{"id": "j", "kind": "judge", "label": "Receipt", "rubric": "Check ID",
                        "context": {"version": 2}}]}


class ReviewTests(unittest.TestCase):
    def test_score_and_compare_retain_judge_decisions_by_id(self):
        a, b = judged("a"), judged("b")
        judge = Mock(side_effect=[{"pass": ok, "reason": f"原判 #{i} · review", "evidence": [2, 1]}
                                  for i, ok in enumerate((True, False, True, False))])
        matrix = experiment({"baseline": [a, b], "candidate": [b, a]}, judge)
        base, pair = matrix["reports"]
        before = compact_json(matrix)
        with (patch("agent_eval.reporting.score_validated", side_effect=AssertionError),
              patch("agent_eval.rules._check", side_effect=AssertionError),
              patch("socket.create_connection", side_effect=AssertionError)):
            self.assertTrue(equal(review(loads(before), lang="en"), matrix))
            single = review(base)
            self.assertEqual(single["reports"], [base])
            self.assertEqual(single["variants"][0]["name"], "候选版")
            view = review(pair, lang="en")
        self.assertEqual([v["name"] for v in view["variants"]], ["Baseline", "Candidate"])
        first, last = view["reports"]
        self.assertEqual(last, pair)
        self.assertEqual([(r["id"], r["change"]) for r in last["rows"]], [("b", "fixed"), ("a", "regressed")])
        self.assertEqual(first["rows"], base["rows"][::-1])
        self.assertEqual(aggregate(view), aggregate(matrix))
        self.assertEqual(judge.call_count, 4)
        self.assertEqual(compact_json(matrix), before)

    def test_valid_incomplete_traces_and_zero_matches(self):
        blank = {**judged("blank"), "events": []}
        blocked = {**judged("blocked"), "complete": False, "checks": [
            {"id": "x", "label": "No answer", "kind": "absent", "where": {"type": "answer"}, "critical": True}]}
        clean = {**judged("clean"), "checks": [
            {"id": "y", "label": "No sends", "kind": "count", "where": {"name": "send"}, "value": 0}]}
        matrix = experiment([blank, blocked, clean])
        self.assertTrue(equal(review(matrix), matrix))
        rows = review(matrix["reports"][0])["reports"][0]["rows"]
        self.assertEqual([row["candidate"]["status"] for row in rows], ["unknown", "critical", "pass"])

    def test_task_pair_preserves_original_judge_reasons_and_candidate_order(self):
        a, b = judged("a"), judged("b")
        judge = Mock(side_effect=[{"pass": ok, "reason": f"判词 {i}", "evidence": [2]}
                                  for i, ok in enumerate((False, True, False, True))])
        first = experiment({"variants": [{"name": "first", "cases": [a, b]}]}, judge)
        second = experiment({"variants": [{"name": "second", "cases": [b, a]}]}, judge)
        with patch("agent_eval.rules._check", side_effect=AssertionError):
            result = compare_tasks(task_runs(first)["first"], task_runs(second)["second"])
            rows = review(result)["reports"][1]["rows"]
        self.assertEqual([(r["id"], r["change"]) for r in rows], [("b", "regressed"), ("a", "fixed")])
        self.assertEqual([r[side]["checks"][0]["reason"] for r in rows for side in ("baseline", "candidate")],
                         ["判词 1", "判词 2", "判词 0", "判词 3"])
        self.assertEqual(judge.call_count, 4)

    def test_matching_statuses_do_not_override_a_conflicting_task_or_judge_definition(self):
        private = "PRIVATE_CASE_ID"
        case = judged(private)
        old = task_runs(experiment([case]))["候选版"]
        for different in (
            {"complete": False, "events": [{"type": "user", "name": "request", "data": {"id": "other"}}]},
            {"checks": [{**case["checks"][0], "context": {"version": 3}}]},
            {"checks": [{**case["checks"][0], "rubric": "Review a different property"}]},
            {"title": "Another judge input"}, {"group": "Other"}, {"trial": 2}, {"scenario_id": "other"},
        ):
            new = task_runs(experiment([{**case, **different}], lang="en"))["Candidate"]
            for pair in ((old, new), (new, old)):
                with self.assertRaisesRegex(ValueError, "user inputs") as caught:
                    compare_tasks(*pair, lang="en")
                self.assertNotIn(private, str(caught.exception))
        with self.assertRaises(ValueError):
            task_runs(report([case]))

    def test_single_and_paired_score_reject_partial_and_contradictory_records(self):
        data = load_example("support")
        pair = report(data)
        single = report(data["baseline"])
        for bad in (None, [], {}, data, aggregate(pair), {"rows": []}, {"reports": [pair]},
                    {"variants": [], "reports": []}, {**pair, "variants": []}):
            with self.assertRaises(ValueError):
                review(bad)
        for source in (single, pair):
            for edit in (
                lambda run: run.pop("lineage"),
                lambda run: run.update(summary={}),
                lambda run: run["lineage"].update(first_failure=1),
                lambda run: run.update(score=True),
                lambda run: run.update(complete=1),
                lambda run: run.update(status="pass", score=50.0),
                lambda run: run["checks"][0].pop("required"),
                lambda run: run["checks"][0].update(status="unknown"),
                lambda run: run["checks"][0].update(reason=" "),
                lambda run: run["checks"][0].update(evidence=[]),
                lambda run: run["checks"][0].update(evidence=[True]),
                lambda run: run["checks"][0].update(evidence=[len(run["events"]) + 1]),
            ):
                copy = deepcopy(source)
                edit(copy["rows"][0]["candidate"])
                with self.assertRaises(ValueError):
                    review(copy)
        for edit in (
            lambda row: row.update(baseline=None),
            lambda row: row["baseline"].update(status="fail"),
            lambda row: row["baseline"]["checks"][0].update(weight=3),
            lambda row: row["baseline"]["events"][0].update(data={"text": "different"}),
        ):
            copy = deepcopy(pair)
            edit(copy["rows"][0])
            with self.assertRaises(ValueError):
                review(copy)

    def test_matrix_checks_all_inputs_even_when_baseline_is_incomplete(self):
        task = judged("a")
        source = experiment({"variants": [{"name": "base", "cases": [{**task, "complete": False, "events": []}]},
                                          {"name": "one", "cases": [task]}, {"name": "two", "cases": [task]}]})
        self.assertEqual(review(source), source)
        for edit in (
            lambda x: x["variants"].pop(),
            lambda x: x["variants"][0].update(name="one"),
            lambda x: x["variants"][1].update(model=1),
            lambda x: x["variants"][1]["summary"].update(gate=0),
            lambda x: x["reports"][1]["summary"].update(total=True),
            lambda x: x["reports"][1]["breakdown"].update(covered=1),
            lambda x: x["reports"][1]["rows"][0].update(change="same"),
            lambda x: x["reports"][1]["rows"][0].update(title="different judge input"),
            lambda x: x["reports"][1]["rows"][0]["baseline"]["checks"][0].update(reason="changed"),
            lambda x: x["reports"][1]["rows"][0]["candidate"]["checks"][0].update(evidence=[1]),
            lambda x: x["reports"][1]["rows"][0]["candidate"]["checks"][0].update(rubric="changed"),
            lambda x: x["reports"][2]["rows"][0]["candidate"]["events"][0]["data"].update(id="b"),
        ):
            copy = loads(compact_json(source))
            edit(copy)
            with self.assertRaises(ValueError):
                review(copy)

    def test_errors_do_not_disclose_identifiers(self):
        private = "DO_NOT_ECHO"
        data = report([judged(private)])
        data["rows"][0]["candidate"]["checks"][0].update(id=private, weight=0)
        with self.assertRaisesRegex(ValueError, "lang"):
            review(data, lang=private)
        for lang, hint in (("zh", "完整 JSON"), ("en", "full")):
            with self.assertRaisesRegex(ValueError, hint) as caught:
                review(data, lang=lang)
            self.assertNotIn(private, str(caught.exception))
