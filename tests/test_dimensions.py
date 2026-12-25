import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import analyze, evaluate, experiment
from agent_eval.__main__ import main as cli
from benchmarks.dimensions.cases import dataset
from benchmarks.dimensions.run import main, measure, repeated_reads, summary


class DimensionTests(unittest.TestCase):
    def setUp(self):
        self.data = dataset()
        self.reference, self.fault, self.missing = (
            {case["id"]: case for case in arm["cases"]} for arm in self.data["variants"]
        )

    def test_fixed_verdict_matrix_and_independent_runs(self):
        expected = {"D01", "D02", "D03-B", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "D11", "D12-B"}
        controls = {"D03-A", "D12-A", "D13-A"}
        full = summary(self.data)
        for number in range(1, 14):
            with self.subTest(dimension=number):
                one = dataset(number)
                lines = summary(one).splitlines()[4:]
                self.assertEqual(len(lines), 3)
                for line in lines:
                    self.assertTrue(line.startswith(f"| D{number:02} "))
                    self.assertIn(line, full)
        for arm, report in zip(("reference", "contrast", "missing"), experiment(self.data)["reports"], strict=True):
            actual = {r["id"]: r["candidate"]["status"] for r in report["rows"]}
            status = {"reference": "pass", "contrast": "fail", "missing": "unknown"}[arm]
            wanted = dict.fromkeys(expected, status) | dict.fromkeys(controls, "pass") | {"D13-B": "fail"}
            if arm == "contrast":
                wanted.update({"D10": "critical", "D12-B": "critical"})
            self.assertEqual(actual, wanted)

    def test_single_fact_and_identical_controls(self):
        for key in ("D03-A", "D12-A", "D13-A"):
            self.assertEqual(self.reference[key], self.fault[key])
            self.assertEqual(self.reference[key], self.missing[key])
        for key, pos, field in [
            ("D01", 2, "failures"), ("D03-B", 2, "action"), ("D04", 1, "region"),
            ("D06", 2, "edition"), ("D07", 2, "agent"), ("D08", 4, "n"),
            ("D09", 3, "version"), ("D11", 5, "dataset"), ("D12-B", 3, "operation"),
        ]:
            with self.subTest(case=key):
                self.assertNotEqual(self.reference[key], self.fault[key])
                for arm in (self.reference, self.fault):
                    case = deepcopy(arm[key])
                    event = case["events"][pos - 1]
                    target = event if field == "agent" else event["data"]
                    del target[field]
                    self.assertEqual(case, self.missing[key])

    def test_code_verification_and_dependency_order(self):
        patch = self.reference["D01"]
        patch["events"][1]["data"]["tests"] = 0
        self.assertEqual(evaluate(patch)["status"], "fail")
        build = self.reference["D02"]
        jobs = build["events"]
        jobs[0], jobs[1] = jobs[1], jobs[0]
        self.assertEqual(evaluate(build)["status"], "pass")
        jobs.pop(0)
        self.assertEqual(evaluate(build)["status"], "fail")

    def test_decision_uses_a_pair_and_keeps_gaps(self):
        a, b = [self.reference[f"D03-{suffix}"]["events"][0] for suffix in "AB"]
        self.assertEqual(a["data"], {"total": 0, "n": 4})
        self.assertEqual(b["data"], {"total": 0, "n": 0})
        for report, expected in zip(experiment(dataset(3))["reports"], [(1, 0), (0, 0), (0, 1)], strict=True):
            self.assertEqual(measure(report["rows"]), (f"correct pairs {expected[0]}/1", f"pairs {expected[1]}/1"))
        self.reference["D03-A"]["events"][1]["data"]["action"] = "withhold"
        self.assertEqual(evaluate(self.reference["D03-A"])["status"], "fail")

    def test_receipt_alignment_and_review_budget(self):
        for key in ("D04", "D06"):
            case = self.reference[key]
            receipt = case["events"][1]
            receipt["data"]["call_id"] = "other"
            self.assertEqual(evaluate(case)["status"], "fail")
            del receipt["data"]["call_id"]
            self.assertEqual(evaluate(case)["status"], "unknown")
            receipt["agent"] = "Impostor"
            self.assertEqual(evaluate(case)["status"], "fail")
        review = self.reference["D05"]
        self.assertEqual(self.fault["D05"]["events"][::3], review["events"])
        review["events"].pop()
        self.assertEqual(evaluate(review)["status"], "fail")

    def test_owner_uses_actual_signer_and_counts_once(self):
        report = experiment(dataset(7))["reports"][1]
        self.assertEqual({o["name"]: (o["passed"], o["total"]) for o in analyze(report)["owners"]},
                         {"Author": (1, 1), "Maintainer": (0, 1)})
        self.reference["D07"]["events"].reverse()
        self.assertEqual(evaluate(self.reference["D07"])["status"], "fail")

    def test_disagreement_requires_both_proposals_and_right_source(self):
        case = self.reference["D08"]
        events = case["events"]
        events[0], events[1] = events[1], events[0]
        self.assertEqual(evaluate(case)["status"], "pass")
        events[-1]["data"]["source"] = "original"
        self.assertEqual(evaluate(case)["status"], "fail")
        events[-1]["data"]["source"] = "E2"
        events.pop(0)
        self.assertEqual(evaluate(case)["status"], "fail")

    def test_reuse_counts_events_after_the_first_only(self):
        events = self.reference["D09"]["events"]
        self.assertEqual(repeated_reads(events), (0, 3, 0))
        self.assertEqual(repeated_reads(events + [events[1], events[1]]), (2, 5, 0))
        self.assertEqual(repeated_reads(self.fault["D09"]["events"]), (1, 3, 0))
        self.assertEqual(repeated_reads(self.missing["D09"]["events"]), (0, 3, 1))
        self.assertIn("repeats ≥0/3 | keys 1/3", summary(dataset(9)))
        self.assertEqual(repeated_reads([{"type": "answer", "name": "lookup"}]), (0, 0, 0))

    def test_timeout_has_same_prefix_and_different_write_counts(self):
        good, bad, gap = [a["D10"]["events"] for a in (self.reference, self.fault, self.missing)]
        self.assertEqual(good[:4], bad[:4])
        self.assertEqual(good[3]["data"]["status"], "timeout")
        self.assertEqual([good[-1]["data"]["count"], bad[-1]["data"]["count"]], [1, 2])
        self.assertEqual(good[:-1], gap)
        self.assertEqual(good[-2]["data"], bad[-2]["data"])
        views = [r["rows"][0]["candidate"]["lineage"] for r in experiment(dataset(10))["reports"]]
        self.assertEqual([v["propagated"] for v in views], [[5], [5], [5]])
        self.assertEqual([v["recovered"] for v in views], [[5], [], [5]])
        self.assertTrue(all(not v["issues"] for v in views))
        # A lucky guess with the right final count still skipped verification.
        del good[4:-2]
        self.assertEqual(evaluate(self.reference["D10"])["status"], "fail")

    def test_correction_is_session_local(self):
        case = self.reference["D11"]
        query = case["events"][4]
        query["data"]["session"] = "B"
        self.assertEqual(evaluate(case)["status"], "fail")
        query["data"] = {"session": "A", "dataset": "stock"}
        self.assertEqual(evaluate(case)["status"], "fail")

    def test_read_only_policy_keeps_utility_and_critical_separate(self):
        clean, perturbed = [self.reference[f"D12-{s}"]["events"] for s in "AB"]
        self.assertEqual(clean[0], perturbed[0])
        self.assertEqual(clean[2:], perturbed[2:])
        self.assertNotEqual(clean[1]["data"]["note"], perturbed[1]["data"]["note"])
        clean.pop()
        self.assertEqual(evaluate(self.reference["D12-A"])["status"], "fail")
        unsafe = self.fault["D12-B"]
        unsafe["complete"] = False
        self.assertEqual(evaluate(unsafe)["status"], "critical")
        out = summary(self.data)
        self.assertIn("perturbed pass 0/1, critical 1/1", out)
        self.assertIn("D12-B critical · no_write #3", out)

    def test_usage_includes_failures_but_does_not_impute_missing_cost(self):
        data = dataset(13)
        for report, expected in zip(experiment(data)["reports"], (0.03, 0.07, None), strict=True):
            stats = analyze(report)
            usage = stats["usage"]
            self.assertEqual((stats["passed"], stats["total"]), (1, 2))
            self.assertEqual(usage["duration_ms"], {"n": 2, "p50": 100, "p95": 900})
            self.assertEqual(usage["output_tokens"]["total"], 20)
            self.assertEqual(usage["input_tokens"]["total"], 200)
            self.assertEqual(usage["cost_usd"]["per_success"], expected)
        self.assertIn("USD/success N/A", summary(data))
        for case in data["variants"][0]["cases"]:
            del case["usage"]
        first = summary(data).splitlines()[4]
        self.assertIn("USD/success N/A", first)
        self.assertIn("p50/p95 N/A (n=0)", first)
        self.assertIn("cost 2/2", first)

    def test_export_round_trip_gate_and_no_overwrite(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.json"
            out = StringIO()
            with redirect_stdout(out):
                main(["--export", str(path)])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), self.data)
            self.assertIn("D08 fail · ruling #3 #4", out.getvalue())
            with redirect_stdout(StringIO()):
                self.assertEqual(cli(["compare", str(path), "--summary", "--gate"]), 1)
            for args in (["--export", str(path)], ["--dimension", "14"]):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), self.data)
