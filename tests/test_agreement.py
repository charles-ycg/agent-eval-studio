"""Contract tests for the offline agreement example."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from agent_eval import load_example, report
from examples.agreement import agreement, main


def labels(*statuses):
    return [{"id": str(i), "status": s} for i, s in enumerate(statuses)]


class AgreementTests(unittest.TestCase):
    def test_demo_matches_hand_calculation(self):
        with redirect_stdout(StringIO()) as output:
            main(["--demo"])
        result = json.loads(output.getvalue())
        self.assertTrue(result["synthetic_demo"])
        self.assertEqual(result["positive"], "pass")
        self.assertEqual((result["total"], result["binary_pairs"], result["excluded"]), (10, 8, 2))
        self.assertEqual(result["confusion"], dict(tp=2, fn=1, fp=2, tn=3))
        self.assertEqual(result["reference_support"], {"pass": 4, "fail": 5, "unknown": 1})
        self.assertEqual(result["review_unknown_rate"], 1 / 10)
        self.assertEqual(result["false_pass_rate"], 2 / 5)
        self.assertEqual(result["false_rejection_rate"], 1 / 4)
        self.assertEqual(result["raw_agreement"], 5 / 8)
        self.assertEqual(result["expected_agreement"], 1 / 2)
        self.assertEqual(result["cohens_kappa"], 1 / 4)

    def test_aligns_by_id_and_uses_each_raters_own_marginal(self):
        left = labels("pass", "fail", "pass", "pass", "pass")
        right = labels("fail", "critical", "pass", "pass", "fail")[::-1]
        result = agreement(left, right)
        self.assertEqual(result["review_support"], {"pass": 2, "fail": 3, "unknown": 0})
        self.assertEqual(result["confusion"], dict(tp=2, fn=2, fp=0, tn=1))
        self.assertEqual(result["expected_agreement"], 11 / 25)
        self.assertEqual(result["cohens_kappa"], 2 / 7)
        self.assertEqual(agreement(right, left)["cohens_kappa"], result["cohens_kappa"])
        self.assertEqual(agreement(labels("pass", "fail"), labels("fail", "pass"))["cohens_kappa"], -1)

    def test_zero_denominators_and_shared_abstentions(self):
        one = labels("pass")
        same = agreement(one, one)
        self.assertEqual(same["raw_agreement"], 1)
        self.assertIsNone(same["cohens_kappa"])
        self.assertIsNone(same["false_pass_rate"])
        none = agreement(labels("unknown", "fail"), labels("unknown", "unknown"))
        self.assertEqual((none["excluded"], none["binary_pairs"]), (2, 0))
        self.assertEqual(none["review_unknown_rate"], 1)
        for field in ("cohens_kappa", "expected_agreement", "raw_agreement", "false_rejection_rate"):
            self.assertIsNone(none[field])

    def test_rejects_duplicates_unaligned_sets_and_invalid_labels(self):
        valid = labels("pass")
        for bad in [[], None, valid * 2, labels("fail", "pass"), [{"id": "1", "status": "pass"}],
                    labels(True), labels(None), labels("PASS"), [{}],
                    *[[{"id": key, "status": "pass"}] for key in (123, "", " ", " x")]]:
            for args in [(valid, bad), (bad, valid)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    agreement(*args)

    def test_reads_candidate_from_single_score_report(self):
        reference = [{"id": f"HO-0{i}", "status": status}
                     for i, status in enumerate(("fail", "pass", "unknown", "fail", "pass"), 1)]
        scored = report(load_example("handoff"))
        files = [json.dumps(reference[::-1]).encode(), json.dumps(scored).encode()]
        with patch.object(Path, "read_bytes", side_effect=files), redirect_stdout(StringIO()) as output:
            main(["reference.json", "review.json"])
        result = json.loads(output.getvalue())
        self.assertEqual(result["binary_pairs"], 4)
        self.assertEqual(result["cohens_kappa"], 1)
        self.assertEqual(result["confusion"], dict(tp=2, fn=0, fp=0, tn=2))

    def test_bad_cli_input_exits_two_without_a_partial_report(self):
        valid = b'[{"id":"x","status":"pass"}]'
        for args, data in [
            ([], []), (["--demo", "file"], []), (["one"], []),
            (["a", "b"], [valid, b'[{"id":"x","status":"pass","status":"fail"}]']),
            (["a", "b"], [valid, b'{"rows":[{"id":"x","candidate":{"status":"pass","complete":false}}]}']),
            (["a", "b"], [valid, b'{"reports":[]}']),
        ]:
            with self.subTest(args=args, data=data), patch.object(Path, "read_bytes", side_effect=data), \
                    redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()), \
                    self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(output.getvalue(), "")
