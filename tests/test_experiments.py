import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from agent_eval import experiment, report, run_matrix
from agent_eval.__main__ import main
from agent_eval.experiments import configurations
from agent_eval.support import SCENARIO, paired_runs, support_agent


class ExperimentTests(unittest.TestCase):
    def test_matrix_dispatch_repeats_and_fixed_baseline(self):
        calls = []

        def factory(config, session):
            calls.append((config["model"], config["prompt"], config["version"]))
            return support_agent(session, reuse_ticket=config["version"] == "v1")

        data = run_matrix(iter([SCENARIO]), factory, models=["A", "B"],
                          prompts=["short", "long"], versions=["v1", "v2"], repeats=2)
        expected = [(m, p, v) for m in ("A", "B") for p in ("short", "long")
                    for v in ("v1", "v2") for _ in range(2)]
        self.assertEqual(calls, expected)
        result = experiment(data)
        self.assertEqual([v["summary"]["regressed"] for v in result["variants"]], [0, 2] * 4)
        self.assertEqual([r["summary"]["pass"] for r in result["reports"]], [2, 0] * 4)
        self.assertEqual([row["id"] for row in result["reports"][0]["rows"]],
                         [SCENARIO["id"] + suffix for suffix in ("@1", "@2")])

    def test_alignment_by_id_and_legacy_input(self):
        data = paired_runs()
        good, bad = data["baseline"][0], data["candidate"][0]
        data["baseline"].append({**bad, "id": "other"})
        data["candidate"].insert(0, {**good, "id": "other"})
        result = experiment(data)["reports"]
        self.assertEqual(result[0], report(data["baseline"]))
        self.assertEqual(result[1], report(data))
        self.assertEqual([row["change"] for row in result[1]["rows"]], ["fixed", "regressed"])
        self.assertEqual(experiment([good])["reports"], [report([good])])

    def test_validate_before_judging_and_score_each_cell_once(self):
        case = paired_runs()["baseline"][0]
        case["checks"] = [{"kind": "judge", "label": "相关性", "id": "r", "rubric": "回答切题"}]
        cells = [{"name": name, "cases": [case]} for name in ("a", "b", "c")]
        judge = Mock(return_value={"pass": True, "reason": "切题", "evidence": [1]})
        for field in ("id", "checks", "events"):
            invalid = deepcopy(case)
            if field == "id":
                invalid["id"] = "different"
            elif field == "checks":
                invalid["checks"][0]["rubric"] = "changed"
            else:
                invalid["events"][0]["data"]["text"] = "changed"
            with self.assertRaises(ValueError):
                experiment({"variants": cells + [{"name": "d", "cases": [invalid]}]}, judge)
        judge.assert_not_called()
        result = experiment({"variants": cells}, judge)
        self.assertEqual(judge.call_count, 3)
        self.assertTrue(all(r["summary"]["gate"] for r in result["reports"]))

    def test_invalid_matrix_text_stops_before_first_runner(self):
        for axis in ("models", "prompts", "versions"):
            with self.subTest(axis=axis):
                axes = dict(models="m", prompts="p", versions="v")
                axes[axis] = ["ok", "\ud800"]
                factory = Mock()
                with self.assertRaises(ValueError):
                    run_matrix([SCENARIO], factory, **axes)
                factory.assert_not_called()

    def test_invalid_dimensions_and_records(self):
        for axis in ([], ["x", "x"], [" "], [1]):
            with self.assertRaises(ValueError):
                configurations(["m"], axis, ["v"])
        cell = {"name": "base", "cases": paired_runs()["baseline"]}
        for bad in ({"variants": []}, {"variants": [cell], "candidate": cell["cases"]},
                    {"variants": [cell, {**cell, "name": " base "}]},
                    {"variants": [{**cell, "version": 1}]}):
            with self.assertRaises(ValueError):
                experiment(bad)

    def test_cli_gate_checks_all_candidates_only(self):
        pair = paired_runs()
        with TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            path = Path(tmp) / "runs.json"
            for sequence, code in [(["candidate", "baseline"], 0),
                                   (["baseline", "candidate", "baseline"], 1),
                                   (["candidate"], 1), ([], 2)]:
                cells = [{"name": str(i), "cases": pair[key]} for i, key in enumerate(sequence)]
                path.write_text(json.dumps({"variants": cells}), encoding="utf-8")
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(["compare", str(path), "--gate"]), code)
                if sequence:
                    self.assertEqual(json.loads(output.getvalue()), experiment({"variants": cells}))
