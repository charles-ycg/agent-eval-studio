"""Raw measurements survive scoring, comparison and replay without estimation."""
import unittest
from copy import deepcopy

from agent_eval import analyze, compare_reports, experiment, load_example, report


class ObservationTests(unittest.TestCase):
    def test_cost_and_tail_latency_include_nonpassing_cases(self):
        records = load_example("handoff")
        for i, case in enumerate(records["candidate"], 1):
            case["usage"] = {"cost_usd": 0.5, "input_tokens": 2*i, "model_calls": 0}
            if i != 1:
                case["usage"]["duration_ms"] = i
        base, new = experiment(records)["reports"]
        records["candidate"][0]["usage"]["cost_usd"] = 1
        replay = compare_reports(base, new)
        self.assertEqual(replay, new)
        expected = dict(duration_ms=dict(n=4, p50=3, p95=5), input_tokens=dict(n=5, total=30),
                        cost_usd=dict(n=5, total=2.5, per_success=1.25), model_calls=dict(n=5, total=0))
        self.assertEqual(analyze(replay)["usage"], expected)
        self.assertEqual(replay["breakdown"]["usage"], expected)
        self.assertNotIn("usage", base["breakdown"])
        del records["candidate"][1]["usage"]["cost_usd"]
        cost = report(records)["breakdown"]["usage"]["cost_usd"]
        self.assertEqual(cost, dict(n=4, total=2.5, per_success=None))

    def test_bad_measurements_fail_before_any_judging(self):
        tasks = load_example("handoff")["baseline"]
        tasks[0]["checks"] = [dict(id="j", label="Check", kind="judge", rubric="Evaluate")]
        calls = []
        for sample in [None, [], {"costs": 1}, {"input_tokens": 1.0}, {"output_tokens": False},
                       {"model_calls": -1}, {"duration_ms": -1}, {"duration_ms": "1"},
                       {"cost_usd": 1e999}, {"cost_usd": True}, {"cost_usd": -0.1}]:
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                tasks[-1]["usage"] = sample
                report(tasks, judge=lambda *args: calls.append(args))
        self.assertFalse(calls)

    def test_must_compare_the_same_group_and_trial_even_for_saved_reports(self):
        source = load_example("handoff")["baseline"][:1]
        base = report(source)
        for key, value in (("trial", 2), ("scenario_id", "different"), ("group", "other")):
            changed = deepcopy(source)
            changed[0][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                report(dict(baseline=source, candidate=changed))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                compare_reports(base, report(changed))
