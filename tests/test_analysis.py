"""Reproduce the documented paired example and exercise missing evidence."""

import json
import unittest
from copy import deepcopy
from math import comb
from pathlib import Path

from agent_eval import analyze, compare_reports, experiment, load_example, report, run_cases
from agent_eval.analysis import _mcnemar, breakdown
from agent_eval.inputs import loads
from agent_eval.support import SCENARIO, support_agent


def recorded(key, names, *, complete=True):
    checks = [
        dict(id="call", label="call", kind="count", where={"name": "call"}, value=1, owner="router"),
        dict(id="log", label="log", kind="exists", where={"name": "log"}, required=False, owner="router"),
        dict(id="target", label="target", kind="equals", where={"name": "transfer"},
             path="data.target", value="team", owner="router"),
        dict(id="deny", label="deny", kind="absent", where={"name": "send"}, critical=True, owner="router"),
        dict(id="reply", label="reply", kind="exists", where={"name": "reply"}, owner="team"),
    ]
    events = [dict(type="tool", name=name, agent="other", data={"target": "team"})
              for name in names.split()]
    return dict(id=key, title=key, group="orders", checks=checks, events=events, complete=complete)


class AnalysisTests(unittest.TestCase):
    def test_order_03_to_04(self):
        data = loads((Path(__file__).parents[1] / "agent_eval/order.json").read_bytes())
        runs = experiment(data)["reports"]
        pair = compare_reports(runs[2], runs[3])
        self.assertIsNone(analyze(pair)["paired"]["p_exact"])
        self.assertEqual(analyze(pair)["paired"]["p_reason"], "independence_not_assumed")
        result = analyze(pair, independent=True)
        self.assertEqual((result["total"], result["passed"], result["critical"], result["covered"]),
                         (16, 13, 0, 16))
        self.assertEqual([(g["name"], g["passed"], g["total"]) for g in result["groups"]],
                         [("退款", 5, 8), ("物流", 8, 8)])
        self.assertEqual(result["paired"], dict(comparable=16, fixed=4, regressed=3, gained=4, lost=3,
                                                delta_pp=6.25, p_exact=1.0, p_reason=None))
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_owners_count_cases_not_rules_and_require_even_optional_checks(self):
        source = report([
            recorded("ok", "call log transfer reply"),
            recorded("optional", "call transfer reply"),
            recorded("failed and unknown", "log reply"),
            recorded("unknown", "call log reply"),
            recorded("partial failure", "call call transfer log reply", complete=False),
            recorded("partial critical", "send reply", complete=False),
        ])
        saved = deepcopy(source)
        result = analyze(source)
        self.assertEqual(source, saved)
        self.assertIsNone(result["paired"])
        self.assertEqual((result["passed"], result["covered"], result["critical"]), (2, 2, 1))
        self.assertEqual(result["groups"], [
            dict(name="orders", total=6, passed=2, critical=1, covered=2, failed=1, unknown=2)])
        self.assertEqual(result["owners"], [
            dict(name="router", total=6, passed=1, critical=1, covered=2, failed=2, unknown=2),
            dict(name="team", total=6, passed=4, critical=0, covered=4, failed=0, unknown=2)])

    def test_missing_owner_is_not_inferred_from_trace(self):
        case = recorded("solo", "call log transfer reply")
        for check in case["checks"]:
            del check["owner"]
        self.assertEqual(analyze(report([case]))["owners"], [])

    def test_regressions_include_severity_changes_but_test_uses_pass_changes_only(self):
        passing = recorded("lost", "call log transfer reply")
        failed = recorded("escalated", "log reply")
        severe = recorded("escalated", "send reply")
        partial = recorded("partial", "send reply", complete=False)
        unknown = recorded("unknown", "call log reply")
        result = analyze(report({
            "baseline": [passing, failed, partial, {**passing, "id": "unknown"}],
            "candidate": [{**failed, "id": "lost"}, severe, {**passing, "id": "partial"}, unknown],
        }), independent=True)
        self.assertEqual(result["paired"], dict(comparable=2, fixed=0, regressed=2, gained=0, lost=1,
                                                delta_pp=-50.0, p_exact=1.0, p_reason=None))

    def test_empty_no_comparable_pairs_and_no_change(self):
        self.assertEqual(analyze({"rows": []}), dict(total=0, passed=0, critical=0, covered=0,
                                                      groups=[], owners=[], paired=None))
        unknown = recorded("a", "call log reply")
        paired = analyze(report({"baseline": [unknown], "candidate": [unknown]}))["paired"]
        self.assertEqual(paired, dict(comparable=0, fixed=0, regressed=0, gained=0, lost=0,
                                      delta_pp=None, p_exact=None, p_reason="no_comparable_pairs"))
        known = recorded("a", "call log transfer reply")
        paired = analyze(report({"baseline": [known], "candidate": [known]}), independent=True)["paired"]
        self.assertEqual((paired["delta_pp"], paired["p_exact"]), (0, 1.0))

    def test_independence_requires_a_boolean(self):
        six = report(dict(baseline=[recorded(str(i), "log reply") for i in range(6)],
                          candidate=[recorded(str(i), "call log transfer reply") for i in range(6)]))
        for invalid in ("false", "true", None, 1, 0):
            with self.subTest(independent=invalid), self.assertRaisesRegex(ValueError, "independent"):
                analyze(six, independent=invalid)
        self.assertIsNone(analyze(six, independent=False)["paired"]["p_exact"])
        self.assertEqual(analyze(six, independent=True)["paired"]["p_exact"], 0.03125)

    def test_exact_test_distinguishes_underflow_from_a_representable_tail(self):
        source = report(dict(baseline=[recorded("one", "log reply")],
                             candidate=[recorded("one", "call log transfer reply")]))
        rows = [dict(source["rows"][0], id=str(i)) for i in range(1076)]
        limit = analyze({"rows": rows[:-1]}, independent=True)["paired"]
        self.assertEqual(limit["p_exact"], 2.0**-1074)
        tail = analyze({"rows": rows}, independent=True)["paired"]
        self.assertEqual((tail["p_exact"], tail["p_reason"]), (None, "p_value_underflow"))

    def test_repeats_keep_execution_counts_but_skip_inference(self):
        runs = [run_cases([SCENARIO], lambda s: support_agent(s, reuse_ticket=ok), repeats=2)
                for ok in (False, True)]
        base, candidate = experiment(dict(baseline=runs[0], candidate=runs[1]))["reports"]
        self.assertEqual(candidate["breakdown"]["reliability"],
                         dict(k=2, scenarios=1, any_pass=1, all_pass=1))
        paired = analyze(compare_reports(base, candidate), independent=True)["paired"]
        self.assertEqual(paired, dict(comparable=2, fixed=2, regressed=0, gained=2, lost=0,
                                      delta_pp=100, p_exact=None, p_reason="repeated_trials"))
        cases = [recorded(key, "call log transfer reply") for key in ("a", "b")]
        for side in ("baseline", "candidate"):
            for metadata in ({"trial": 2}, {"scenario_id": "same"}):
                data = dict(baseline=cases, candidate=cases)
                data[side] = [{**case, **metadata} for case in cases]
                with self.subTest(side=side, metadata=metadata):
                    with self.assertRaises(ValueError):
                        report(data)
                    aligned = dict(baseline=data[side], candidate=data[side])
                    self.assertIsNone(analyze(report(aligned), independent=True)["paired"]["p_exact"])

    def test_reliability_uses_scenario_ids_and_counts_unknown_as_no_pass(self):
        cases = []
        for trial in (3, 1, 2):
            for scenario, successes in (("all", 3), ("some", 1), ("none", 0)):
                events = "call log transfer reply" if trial <= successes else "call log reply"
                cases.append(dict(recorded(f"{scenario}-{trial}", events), group=scenario,
                                  scenario_id=scenario, trial=trial))
        result = analyze(report(cases))
        self.assertEqual(result["reliability"], dict(k=3, scenarios=3, any_pass=2, all_pass=1))
        self.assertEqual((result["total"], result["passed"]), (9, 4))

    def test_reliability_compares_scored_rules_and_groups_not_verdicts(self):
        first, second = load_example("handoff")["candidate"][:2]
        first.update(scenario_id="pickup", trial=1)
        second.update(scenario_id="pickup", trial=2)
        second["checks"][0].update(required=True, weight=1, critical=False)
        source = report([first, second])
        saved = deepcopy(source)
        self.assertEqual(analyze(source)["reliability"], dict(k=2, scenarios=1, any_pass=1, all_pass=0))
        self.assertEqual(source, saved)

        for change, passed in ((dict(group="other"), 1), (dict(checks=first["checks"][1:]), 2)):
            with self.subTest(field=next(iter(change))):
                source = report([{**first, **change}, second])
                self.assertEqual(source["summary"]["pass"], passed)
                self.assertEqual(source["breakdown"]["reliability"], {"reason": "inconsistent_trials"})
                self.assertEqual(analyze(source)["reliability"], {"reason": "inconsistent_trials"})

    def test_rule_specific_defaults_align_across_inputs_reports_and_trials(self):
        first = dict(recorded("one", "call reply"), scenario_id="task", trial=1)
        call, reply = {"name": "call"}, {"name": "reply"}
        for rule, field, default, changed in (
                (dict(kind="before", where=call, then=reply), "all", False, True),
                (dict(kind="contains", where=reply, path="data.target", value="team"),
                 "whole_token", False, True),
                (dict(kind="chain", key="data.target", steps=[dict(where=call), dict(where=reply)]),
                 "same_fields", [], ["agent"])):
            with self.subTest(kind=rule["kind"]):
                first["checks"] = [dict(rule, id="check", label="check")]
                second = deepcopy(first)
                second["checks"][0][field] = default
                direct = report(dict(baseline=[first], candidate=[second]))
                self.assertEqual(direct, compare_reports(report([first]), report([second])))
                second.update(id="two", trial=2)
                self.assertEqual(report([first, second])["breakdown"]["reliability"],
                                 dict(k=2, scenarios=1, any_pass=1, all_pass=1))
                second["checks"][0][field] = changed
                self.assertEqual(report([first, second])["breakdown"]["reliability"],
                                 {"reason": "inconsistent_trials"})

    def test_reliability_compares_user_turns_across_complete_trials_after_interruption(self):
        first = dict(recorded("one", "", complete=False), scenario_id="a", trial=1)
        second = dict(recorded("two", "call log transfer reply"), scenario_id="a", trial=2)
        prompt = dict(type="user", name="ask", data={"id": 1})
        second["events"].insert(0, prompt)
        third = dict(second, id="three", trial=3)
        self.assertEqual(analyze(report([first, third, second]))["reliability"],
                         dict(k=3, scenarios=1, any_pass=1, all_pass=0))
        for change in (dict(turn=2), dict(data={"id": True})):
            with self.subTest(change=change):
                third["events"] = [{**prompt, **change}, *second["events"][1:]]
                source = report([first, third, second])
                self.assertEqual(source["summary"]["pass"], 2)
                self.assertEqual(source["breakdown"]["reliability"], {"reason": "inconsistent_trials"})

    def test_reliability_checks_the_title_when_it_is_judge_input(self):
        first = dict(recorded("one", "reply"), scenario_id="a", trial=1,
                     checks=[dict(id="j", label="judge", kind="judge", rubric="Answer the request")])
        second = dict(first, id="two", trial=2)
        self.assertEqual(report([first, second])["breakdown"]["reliability"],
                         dict(k=2, scenarios=1, any_pass=0, all_pass=0))
        second["title"] = "different request"
        self.assertEqual(report([first, second])["breakdown"]["reliability"],
                         {"reason": "inconsistent_trials"})

    def test_no_estimate_for_missing_duplicate_or_uneven_trials(self):
        first = dict(recorded("one", "call log transfer reply"), scenario_id="a", trial=1)
        second = dict(first, id="two", trial=2)
        self.assertNotIn("reliability", report([first])["breakdown"])
        for cases in ([second], [first, dict(second, trial=1)], [first, dict(second, trial=10**20)],
                      [first, second, dict(first, id="three", scenario_id="b")],
                      [first, dict(recorded("two", "log"), scenario_id="a")],
                      [first, dict(recorded("two", "log"), trial=2)]):
            with self.subTest(ids=[case["id"] for case in cases]):
                self.assertEqual(report(cases)["breakdown"]["reliability"], {"reason": "unbalanced_trials"})

    def test_usage_has_per_field_counts_nearest_ranks_and_cost_of_failed_runs(self):
        source = report([recorded(str(i), "call log transfer reply" if i < 2 else "log reply")
                         for i in range(21)])
        for i, row in enumerate(source["rows"]):
            usage = {"cost_usd": 0.25}
            if i:
                usage.update(duration_ms=21 - i, input_tokens=10)
            else:
                usage.update(output_tokens=3, model_calls=0)
            row["candidate"]["usage"] = usage
        expected = dict(duration_ms=dict(n=20, p50=10, p95=19), input_tokens=dict(n=20, total=200),
                        model_calls=dict(n=1, total=0), output_tokens=dict(n=1, total=3),
                        cost_usd=dict(n=21, total=5.25, per_success=2.625))
        self.assertEqual(breakdown(source["rows"])["usage"], expected)
        self.assertEqual(analyze(source)["usage"], expected)

    def test_partial_cost_coverage_and_no_success(self):
        failed, passed = report([recorded("failed", "log reply"),
                                 recorded("passed", "call log transfer reply")])["rows"]
        failed["candidate"]["usage"] = {"cost_usd": 0.5, "duration_ms": 0}
        for rows in ([failed], [failed, passed]):
            self.assertEqual(breakdown(rows)["usage"],
                             dict(cost_usd=dict(n=1, total=0.5, per_success=None),
                                  duration_ms=dict(n=1, p50=0, p95=0)))
        self.assertNotIn("usage", breakdown([passed]))
        for name in ("cost_usd", "model_calls"):
            for row in (failed, passed):
                row["candidate"]["usage"] = {name: 1e308}
            with self.assertRaisesRegex(ValueError, name):
                breakdown([failed, passed])

    def test_exact_two_sided_tail_has_no_large_float_intermediate(self):
        for n in range(1, 16):
            for gained in range(n + 1):
                k = min(gained, n - gained)
                expected = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)
                self.assertEqual(_mcnemar(gained, n - gained), expected)
        self.assertEqual(_mcnemar(1024, 0), 2.0**-1023)
        self.assertAlmostEqual(_mcnemar(1001, 999), 1 - comb(2000, 1000) / 2**2000)
