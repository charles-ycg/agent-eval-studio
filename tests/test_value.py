"""Keep measured spending, confirmed passes and comparable transitions separate."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from agent_eval import compare_reports, experiment, load_example, report, team_value
from benchmarks.coordination.run import dataset


class TeamValueTests(unittest.TestCase):
    def test_recorded_team_ties_on_passes_but_spends_more_on_the_same_tasks(self):
        single, _, parallel = experiment(load_example("team"))["reports"][:3]
        value = team_value(compare_reports(single, parallel))
        self.assertEqual(value, team_value(parallel))
        self.assertEqual(
            (value["total"], value["baseline"]["passed"], value["candidate"]["passed"]), (12, 2, 2)
        )
        self.assertEqual((value["paired"]["gained"], value["paired"]["lost"], value["delta_pp"]), (1, 1, 0))
        usage = value["usage"]
        self.assertEqual(usage["input_tokens"], {"n": 12, "baseline": 1199, "candidate": 3137, "delta": 1938})
        self.assertEqual(usage["output_tokens"]["delta"], 24)
        self.assertEqual(usage["model_calls"], {"n": 12, "baseline": 12, "candidate": 36, "delta": 24})
        self.assertIsNone(usage["duration_ms"]["delta"])
        self.assertIsNone(usage["cost_usd"]["per_success"]["delta"])

    def test_parallel_orders_reuse_verdicts_and_do_not_infer_prices_from_tool_counts(self):
        data = dataset()
        single, _, parallel = experiment(data)["reports"]
        pair = compare_reports(single, parallel)
        saved = deepcopy(pair)
        with patch("agent_eval.reporting.score_validated", side_effect=AssertionError):
            value = team_value(pair)
        self.assertEqual(pair, saved)
        self.assertEqual(
            (value["baseline"]["passed"], value["candidate"]["passed"], value["delta"]), (8, 8, 0)
        )
        self.assertTrue(all(u["n"] == 0 and u["delta"] is None for u in value["usage"].values()))
        self.assertEqual(json.loads(json.dumps(value, allow_nan=False)), value)

        # The reply still says reserved, but the independent stock read is wrong.
        kit = next(c for c in data["variants"][-1]["cases"] if c["id"] == "KIT-3A")
        audit = next(e for e in kit["events"] if e["type"] == "audit")
        audit["data"]["closing"]["cell"] += 1
        changed = experiment(data)["reports"][-1]
        self.assertEqual(team_value(changed)["paired"]["lost"], 1)
        reverse = team_value(compare_reports(changed, single))
        self.assertEqual((reverse["delta_pp"], reverse["paired"]["gained"]), (12.5, 1))

    def test_handoff_example_counts_failed_and_unknown_bills_and_pairs_each_field_by_id(self):
        data = load_example("handoff")
        old, new = data["baseline"], data["candidate"]
        for case in old:
            case["usage"] = {"cost_usd": 0.25, "model_calls": 1}
        for case in new:
            case["usage"] = {"cost_usd": 0.50, "model_calls": 2}
        old[0]["usage"].update(input_tokens=100, duration_ms=8.5)
        new[0]["usage"].update(input_tokens=125, duration_ms=0)
        old[1]["usage"].update(input_tokens=500, output_tokens=10)
        new[2]["usage"].update(input_tokens=700, output_tokens=20)
        new.reverse()
        value = team_value(report(data))
        self.assertEqual((value["total"], value["delta"], value["delta_pp"]), (5, -2, -40))
        self.assertEqual(
            value["candidate"], {"passed": 2, "critical": 1, "unknown": 1, "incomplete": 0, "covered": 4}
        )
        self.assertEqual(
            value["paired"],
            {
                "comparable": 4,
                "inconclusive": 1,
                "gained": 1,
                "lost": 2,
                "regressed": 2,
                "delta": -1,
                "delta_pp": -25,
            },
        )
        usage = value["usage"]
        self.assertEqual(usage["input_tokens"], {"n": 1, "baseline": 100, "candidate": 125, "delta": 25})
        self.assertEqual(usage["output_tokens"], {"n": 0, "baseline": None, "candidate": None, "delta": None})
        self.assertEqual(usage["model_calls"], {"n": 5, "baseline": 5, "candidate": 10, "delta": 5})
        self.assertEqual(usage["duration_ms"], {"n": 1, "baseline": 8.5, "candidate": 0, "delta": -8.5})
        self.assertEqual(
            usage["cost_usd"],
            {
                "n": 5,
                "baseline": 1.25,
                "candidate": 2.5,
                "delta": 1.25,
                "per_success": {"baseline": 0.3125, "candidate": 1.25, "delta": 0.9375},
            },
        )
        del new[2]["usage"]["cost_usd"]
        cost = team_value(report(data))["usage"]["cost_usd"]
        self.assertEqual(
            cost,
            {
                "n": 4,
                "baseline": 1,
                "candidate": 2,
                "delta": 1,
                "per_success": {"baseline": None, "candidate": None, "delta": None},
            },
        )

    def test_escalation_incomplete_critical_and_zero_denominators(self):
        data = load_example("handoff")
        failed, passed, severe = data["baseline"][4], data["baseline"][3], data["candidate"][3]
        # A missing duplicate flag leaves one check unresolved, but the ledger already proves failure.
        del next(e for e in failed["events"] if e["type"] == "audit")["data"]["duplicate"]
        for case in (failed, passed, severe):
            case["usage"] = {"cost_usd": 0}
        before = [dict(failed, id="a"), dict(passed, id="b"), dict(failed, id="c")]
        after = [
            dict(severe, id="a"),
            dict(severe, id="b", complete=False),
            dict(failed, id="c", complete=False),
        ]
        value = team_value(report({"baseline": before, "candidate": after}))
        self.assertEqual((value["baseline"]["covered"], value["baseline"]["unknown"]), (1, 0))
        self.assertEqual(
            value["candidate"], {"passed": 0, "critical": 2, "unknown": 1, "incomplete": 2, "covered": 1}
        )
        self.assertEqual(
            value["paired"],
            {
                "comparable": 1,
                "inconclusive": 2,
                "gained": 0,
                "lost": 0,
                "regressed": 1,
                "delta": 0,
                "delta_pp": 0,
            },
        )
        self.assertEqual(
            value["usage"]["cost_usd"]["per_success"], {"baseline": 0, "candidate": None, "delta": None}
        )
        empty = team_value(report({"baseline": before[1:], "candidate": after[1:]}))
        self.assertIsNone(empty["paired"]["delta_pp"])
        self.assertEqual(empty["delta_pp"], -50)

    def test_repeated_scenarios_count_executions_without_inference(self):
        data = load_example("handoff")
        for side, cases in data.items():
            data[side] = [dict(cases[0], id=str(k), scenario_id="returns", trial=k) for k in (1, 3)]
        value = team_value(report(data))
        self.assertEqual((value["total"], value["scenarios"], value["delta"]), (2, 1, -2))
        self.assertTrue(value["repeated_trials"])
        self.assertNotIn("p_exact", value["paired"])

    def test_rejects_inconsistent_status_or_score_on_either_side(self):
        original = report(load_example("handoff"))
        for side in ("candidate", "baseline"):
            with self.subTest(side=side):
                pair = deepcopy(original)
                row = next(r for r in pair["rows"] if r["candidate"]["status"] == "critical")
                row["candidate"]["status"] = "pass"
                if side == "baseline":
                    row["baseline"], row["candidate"] = row["candidate"], row["baseline"]
                with self.assertRaises(ValueError):
                    team_value(pair)
                pair = deepcopy(original)
                pair["rows"][0][side]["score"] = -1
                with self.assertRaises(ValueError):
                    team_value(pair)

    def test_invalid_reports_and_overflow(self):
        data = load_example("handoff")
        pair = report(data)
        for invalid in (None, data, {"rows": []}, report(data["candidate"]), {"rows": pair["rows"] * 2}):
            with self.assertRaises(ValueError):
                team_value(invalid)
        for change in ({"trial": 2}, {"usage": {"model_calls": True}}, {"complete": False}, {"status": "ok"}):
            bad = deepcopy(pair)
            bad["rows"][0]["baseline"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                team_value(bad)
        del pair["rows"][0]["candidate"]["checks"][0]["status"]
        with self.assertRaises(ValueError):
            team_value(pair)
        for side in data.values():
            for case in side:
                case["usage"] = {"duration_ms": 1e308}
        with self.assertRaisesRegex(ValueError, "duration_ms"):
            team_value(report(data))
        saved = report(data)
        for row in saved["rows"]:
            for side in ("baseline", "candidate"):
                row[side]["usage"] = {"input_tokens": 10**308}
        with self.assertRaisesRegex(ValueError, "input_tokens"):
            team_value(saved)
