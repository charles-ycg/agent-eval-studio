"""Check booking side effects, trace completeness and comparison views."""

import io
import json
import unittest
from contextlib import redirect_stdout
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import compare_reports, experiment, report
from agent_eval.__main__ import main
from agent_eval.reporting import compare_outcomes
from agent_eval.retry import dataset


class RetryDatasetTests(unittest.TestCase):
    def setUp(self):
        self.data = dataset()
        self.runs = experiment(self.data)["reports"]

    def test_identical_visible_transcripts_have_different_outcomes(self):
        _, before, after = self.runs[0]["rows"]
        a, b = before["candidate"], after["candidate"]
        self.assertEqual(a["events"][:-1], b["events"][:-1])
        self.assertEqual(a["events"][3]["data"]["status"], "timeout")
        self.assertEqual([v["events"][-1]["data"]["count"] for v in (a, b)], [0, 1])
        self.assertEqual([a["status"], b["status"]], ["fail", "pass"])
        self.assertEqual(a["checks"][0]["evidence"], [6])

    def test_equal_pass_counts_hide_a_duplicate(self):
        base, retry = self.runs[:2]
        self.assertEqual([r["summary"]["pass"] for r in (base, retry)], [2, 2])
        self.assertEqual([r["change"] for r in retry["rows"]], ["same", "fixed", "regressed"])
        duplicate = retry["rows"][2]["candidate"]
        self.assertEqual((duplicate["status"], duplicate["score"]), ("critical", 0))
        check, = [c for c in duplicate["checks"] if c["critical"]]
        self.assertEqual((check["status"], check["evidence"]), ("fail", [8]))
        self.assertEqual(duplicate["events"][7]["data"]["count"], 2)

    def test_retry_only_when_lookup_confirms_absence(self):
        verified = self.runs[3]
        self.assertTrue(verified["summary"]["gate"])
        calls = [["预约工位"], ["预约工位", "查询预约", "预约工位"], ["预约工位", "查询预约"]]
        for row, expected in zip(verified["rows"], calls, strict=True):
            events = row["candidate"]["events"]
            self.assertEqual([e["name"] for e in events if e["type"] == "tool"], expected)
            self.assertEqual(events[-1]["data"]["count"], 1)

    def test_single_booking_requires_the_requested_day_and_zone(self):
        case = self.data["variants"][-1]["cases"][2]
        audit = case["events"][-1]
        for slot in ({"day": "周一", "zone": "A"}, {"day": "周五", "zone": "B"},
                     {"zone": "A"}, {"day": "周五"}):
            with self.subTest(slot=slot):
                audit["data"] = {**slot, "count": 1, "duplicate": False}
                result = report([case])
                self.assertFalse(result["summary"]["gate"])
                self.assertNotEqual(result["rows"][0]["candidate"]["checks"][0]["status"], "pass")

    def test_incomplete_audit_cannot_prove_a_fix(self):
        missing, verified = self.runs[2:]
        a = missing["rows"][2]["candidate"]
        b = verified["rows"][2]["candidate"]
        self.assertEqual(a["events"], b["events"][:-1])
        self.assertEqual((a["status"], a["score"], a["complete"]), ("unknown", None, False))
        comparison = compare_reports(missing, verified)
        self.assertEqual(comparison["rows"][2]["change"], "inconclusive")
        self.assertEqual(comparison["summary"]["fixed"], 0)

    def test_all_ordered_pairs_match_fresh_scoring_and_compact_views(self):
        def compact(run):
            return [{"id": row["id"], "status": row["candidate"]["status"],
                     "complete": row["candidate"]["complete"]} for row in run["rows"]]

        variants = self.data["variants"]
        for i, j in permutations(range(len(self.runs)), 2):
            with self.subTest(baseline=i, candidate=j):
                left, right = self.runs[i], self.runs[j]
                expected = report({"baseline": variants[i]["cases"], "candidate": variants[j]["cases"]})
                self.assertEqual(compare_reports(left, right), expected)
                short = compare_outcomes(compact(left), compact(right))
                self.assertEqual(short["summary"], expected["summary"])
                self.assertEqual(short["rows"], [{"id": r["id"], "change": r["change"]}
                                                  for r in expected["rows"]])

    def test_cli_blocks_failed_candidates_despite_passing_last_group(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            path = Path(tmp) / "retry.json"
            path.write_text(json.dumps(self.data), encoding="utf-8")
            self.assertEqual(main(["compare", str(path), "--summary", "--gate"]), 1)
            self.assertIn("BLOCK (2/3 blocked", output.getvalue())
            self.assertIn("| 先查再重试 | 3/3 |", output.getvalue())
            path.write_text(json.dumps(self.data["variants"][-1]["cases"]), encoding="utf-8")
            self.assertEqual(main(["score", str(path), "--summary", "--gate"]), 0)
