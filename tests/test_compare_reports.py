"""Derive new comparisons without running the agents or their judges."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from agent_eval import compare_reports, experiment, load_example, report, team_value
from agent_eval.reporting import compare_outcomes
from agent_eval.support import paired_runs


def compact(run):
    return [dict(id=row["id"], status=row["candidate"]["status"], complete=row["candidate"]["complete"])
            for row in run["rows"]]


class ComparisonTests(unittest.TestCase):
    def test_rebase_saved_swarm_in_both_directions(self):
        path = Path(__file__).parents[1] / "agent_eval" / "swarm.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        runs = json.loads(json.dumps(experiment(data)["reports"]))
        saved = deepcopy(runs)
        for a, b, change in [(6, 7, "fixed"), (7, 6, "regressed")]:
            with self.subTest(a=a, b=b):
                result = compare_reports(runs[a], runs[b])
                self.assertEqual(result, report({"baseline": data["variants"][a]["cases"],
                                                 "candidate": data["variants"][b]["cases"]}))
                changed = [r["id"] for r in result["rows"] if r["change"] == change]
                self.assertEqual(changed, ["SW-06"])
                self.assertFalse(result["summary"]["gate"])
                subset = compare_outcomes(compact(runs[a]), compact(runs[b]))
                self.assertEqual(subset["summary"], result["summary"])
                self.assertEqual(subset["rows"], [{"id": r["id"], "change": r["change"]}
                                                  for r in result["rows"]])
        result["rows"][0]["candidate"]["events"].clear()
        self.assertEqual(runs, saved)

    def test_saved_judgments_are_reused_by_id(self):
        good = paired_runs()["baseline"][0]
        check = {"id": "j", "kind": "judge", "label": "j", "rubric": "judge answer"}
        a, b = ({**good, "id": name, "checks": [check]} for name in ("a", "b"))
        judge = Mock(side_effect=[{"pass": ok, "reason": "ok", "evidence": [1]}
                                  for ok in (True, False, True, False)])
        base, candidate = experiment({"baseline": [a, b], "candidate": [b, a]}, judge)["reports"]
        with patch("agent_eval.reporting.score_validated", side_effect=AssertionError):
            paired = compare_reports(base, candidate)
        self.assertEqual(paired, candidate)
        self.assertEqual([(r["id"], r["change"]) for r in paired["rows"]],
                         [("b", "fixed"), ("a", "regressed")])
        self.assertEqual(judge.call_count, 4)

    def test_judge_metadata_cannot_be_overwritten_by_a_verdict(self):
        source = paired_runs()["baseline"][0]
        check = {"id": "state", "label": "State", "kind": "judge", "rubric": "Check shipment status"}
        judge = Mock(return_value={"pass": True, "reason": "OK", "evidence": [1]})
        for field in ("status", "reason", "evidence"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                report([dict(source, checks=[{**check, field: "ready"}])], judge)
        judge.assert_not_called()
        before, after = [report([dict(source, checks=[dict(check, expected_status=status)])], judge)
                         for status in ("sent", "ready")]
        with self.assertRaisesRegex(ValueError, "评分规则"):
            compare_reports(before, after)

    def test_interrupted_task_with_a_conflicting_user_turn_is_not_comparable(self):
        source = paired_runs()["baseline"][0]
        prompt = next(e for e in source["events"] if e["type"] == "user" and e["turn"] == 2)
        partial = dict(source, complete=False, events=[dict(prompt, data={"text": "different task"})])
        for old, new in ((source, partial), (partial, source)):
            with self.assertRaisesRegex(ValueError, "用户输入"):
                report({"baseline": [old], "candidate": [new]})
            with self.assertRaisesRegex(ValueError, "用户输入"):
                compare_reports(report([old]), report([new]))
        trials = [dict(case, id=str(i), scenario_id="order", trial=i)
                  for i, case in enumerate((source, partial), 1)]
        self.assertEqual(report(trials)["breakdown"]["reliability"], {"reason": "inconsistent_trials"})

    def test_interruption_can_omit_user_events_including_part_of_one_turn(self):
        source = paired_runs()["baseline"][0]
        first, second = [e for e in source["events"] if e["type"] == "user"]
        detail = dict(first, data={"text": "more details", "order": {"qty": 1, "id": 42}})
        whole = dict(source, events=[first, detail, second])
        unnumbered = {k: v for k, v in second.items() if k != "turn"}
        clipped = dict(detail, data={"text": "more details", "order": {"qty": 1}})
        for observed in ([], [second], [unnumbered], [detail], [clipped], [first, clipped, second]):
            with self.subTest(observed=observed):
                partial = dict(whole, complete=False, events=observed)
                pair = report({"baseline": [partial], "candidate": [whole]})
                self.assertEqual(pair["rows"][0]["change"], "inconclusive")
        conflict = dict(detail, data={"text": "more details", "order": {"qty": True}})
        for observed in ([detail, first], [conflict]):
            with self.subTest(observed=observed), self.assertRaisesRegex(ValueError, "用户输入"):
                report({"baseline": [whole], "candidate": [dict(whole, complete=False, events=observed)]})
        with self.assertRaisesRegex(ValueError, "用户输入"):
            report({"baseline": [whole], "candidate": [dict(whole, events=[detail, second])]})
        with self.assertRaisesRegex(ValueError, "用户输入"):
            report({"baseline": [dict(whole, events=[first])],
                    "candidate": [dict(whole, complete=False, events=[unnumbered])]})

    def test_two_interrupted_runs_can_retain_disjoint_segments_of_one_turn(self):
        source = paired_runs()["baseline"][0]
        first = source["events"][0]
        second = dict(first, data={"text": "more details"})
        variants = [{"name": name, "cases": [dict(source, events=events, complete=name == "whole")]}
                    for name, events in (("a", [first]), ("b", [second]), ("whole", [first, second]))]
        a, b, _ = experiment({"variants": variants})["reports"]
        self.assertEqual(compare_reports(a, b), b)
        self.assertEqual(team_value(b)["paired"]["inconclusive"], 1)

    def test_explicit_defaults_align_for_raw_and_saved_cases(self):
        checks = [dict(id=name, label=name, kind="exists", where={"name": name})
                  for name in ("receipt", "note")]
        case = dict(id="order", title="Order", group="Orders", checks=checks,
                    events=[dict(type="tool", name="receipt")])
        original = deepcopy(case)
        base = report([case])
        del base["breakdown"]  # Older reports contain only rows and summary.
        for defaults in (dict(required=True), dict(critical=False), dict(weight=1),
                         dict(required=True, critical=False, weight=1)):
            other = dict(case, checks=[{**checks[0], **defaults}, checks[1]])
            with self.subTest(defaults=defaults):
                paired = report(dict(baseline=[case], candidate=[other]))
                self.assertEqual(paired, compare_reports(base, report([other])))
                self.assertEqual(paired["rows"][0]["change"], "same")
        self.assertEqual(case, original)
        for changed in ([dict(checks[0], weight=2), checks[1]], checks[::-1]):
            other = dict(case, checks=changed)
            with self.subTest(checks=changed):
                with self.assertRaisesRegex(ValueError, "评分规则"):
                    report(dict(baseline=[case], candidate=[other]))
                with self.assertRaisesRegex(ValueError, "评分规则"):
                    compare_reports(base, report([other]))

    def test_equal_scores_can_still_regress(self):
        checks = [dict(id=name, label=name, kind="exists", where={"name": name}, required=required)
                  for name, required in (("receipt", True), ("note", False))]

        def recorded(event):
            return report([dict(id="order", title="Order", group="Orders", checks=checks,
                                events=[{"type": "tool", "name": event}])])

        result = compare_reports(recorded("receipt"), recorded("note"))
        row, = result["rows"]
        self.assertEqual([row[k]["score"] for k in ("baseline", "candidate")], [50, 50])
        self.assertEqual(row["change"], "regressed")
        self.assertFalse(result["summary"]["gate"])

    def test_rebasing_rejects_inconsistent_verdicts_on_either_side(self):
        retry = experiment(load_example("retry"))["reports"][1]
        self.assertEqual(retry["rows"][2]["candidate"]["status"], "critical")
        edits = {
            "critical to pass": lambda run: run.update(status="pass"),
            "boolean zero": lambda run: run.update(score=False),
            "missing score": lambda run: run.pop("score"),
            "missing lineage": lambda run: run.pop("lineage"),
            "missing reason": lambda run: run["checks"][0].pop("reason"),
            "invalid evidence": lambda run: run["checks"][0].update(evidence=[0]),
        }
        for name, edit in edits.items():
            changed = deepcopy(retry)
            edit(changed["rows"][2]["candidate"])
            for left, right in ((retry, changed), (changed, retry)):
                with self.subTest(edit=name, baseline=left is changed), self.assertRaises(ValueError):
                    compare_reports(left, right)

    def test_incompatible_saved_runs_rejected(self):
        source = paired_runs()["baseline"][0]
        source["checks"] = [{"id": "j", "kind": "judge", "label": "j", "rubric": "judge answer"}]
        first = report([source])
        for key in ("events", "checks", "title", "id"):
            other = deepcopy(source)
            if key == "events":
                other["events"][0]["data"]["text"] = "another task"
            elif key == "checks":
                other["checks"][0]["rubric"] = "other rule"
            else:
                other[key] = "changed"
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare_reports(first, report([other]))
        for bad in (None, first["rows"], {}, {"rows": [{}]}, {"rows": first["rows"] * 2}):
            with self.subTest(malformed=type(bad)), self.assertRaises(ValueError):
                compare_reports(first, bad)

    def test_changes_depend_on_status_and_completeness(self):
        cases = [
            ("pass", "pass", True, "same"),
            ("fail", "critical", True, "regressed"),
            ("critical", "fail", True, "still_failing"),
            ("unknown", "pass", True, "inconclusive"),
            ("critical", "pass", False, "inconclusive"),
            ("critical", "pass", True, "fixed"),
        ]
        old = [dict(id=str(i), status=a, complete=complete)
               for i, (a, _, complete, _) in enumerate(cases)]
        new = [dict(id=str(i), status=b, complete=True) for i, (_, b, _, _) in enumerate(cases)]
        result = compare_outcomes(old[::-1], new)
        self.assertEqual(result["rows"], [dict(id=str(i), change=case[-1]) for i, case in enumerate(cases)])
        self.assertEqual(result["summary"], {"total": 6, "pass": 4, "fail": 1, "critical": 1,
                                             "unknown": 0, "fixed": 1, "regressed": 1,
                                             "baseline_pass": 1, "gate": False})

    def test_partial_or_ambiguous_inputs_cannot_be_mistaken_for_success(self):
        good = dict(id="a", status="pass", complete=True)
        for bad in (None, {}, [], [None], [good, good], [{**good, "id": "x"}],
                    [{**good, "id": " "}], [{**good, "id": 2}], [{**good, "status": "ok"}],
                    [{**good, "complete": 1}], [{**good, "complete": False}],
                    [{"id": "a", "status": "pass"}], [{**good, "events": []}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare_outcomes([good], bad)
