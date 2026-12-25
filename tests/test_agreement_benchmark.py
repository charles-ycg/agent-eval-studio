"""Verify the published counts and the offline joins without an optional Parquet reader."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from benchmarks.agreement.run import aggregate, check_judge, main


class AgreementBenchmarkTests(unittest.TestCase):
    def test_replay_matches_independent_counts_and_kappa(self):
        with redirect_stdout(StringIO()) as output:
            main([])
        results = json.loads(output.getvalue())["signals"]
        for signal, pair, cells, kappa in [
            ("agreement", "human_1_vs_human_2", (66, 0, 0, 34), 1),
            ("agreement", "adjudication_vs_archived_judge", (66, 0, 0, 34), 1),
            ("relaxation", "human_1_vs_human_2", (43, 3, 5, 49), 523 / 623),
            ("relaxation", "adjudication_vs_archived_judge", (46, 4, 1, 49), 0.9),
        ]:
            with self.subTest(signal=signal, pair=pair):
                result = results[signal][pair]
                self.assertEqual(result["confusion"], dict(zip(("tp", "fn", "fp", "tn"), cells)))
                self.assertEqual((result["total"], result["excluded"]), (100, 0))
                self.assertEqual(result["cohens_kappa"], kappa)
        reflection = results["relaxation"]
        self.assertEqual(reflection["judge_mismatches_among_human_disagreements"], 3)
        judge = reflection["adjudication_vs_archived_judge"]
        self.assertEqual(judge["false_pass_rate"], 1 / 50)
        self.assertEqual(judge["false_rejection_rate"], 4 / 50)

    def test_join_by_id_preserves_disagreement_and_rejects_invalid_pairs(self):
        a = dict(sample_id="a", signal="agreement")
        b = dict(sample_id="b", signal="relaxation")
        samples = [dict(a, llm_label=True), dict(b, llm_label=False)]
        answers = [dict(b, gold_label=True), dict(a, gold_label=False)]
        labels = [
            dict(a, annotator="annotator_2", label=True),
            dict(b, annotator="annotator_1", label=True),
            dict(b, annotator="annotator_2", label=False),
            dict(a, annotator="annotator_1", label=False),
        ]
        self.assertEqual(aggregate(samples, labels, answers),
                         {"agreement": {"0101": 1}, "relaxation": {"1010": 1}})
        altered_rows = [labels[:-1], labels + labels[:1]]
        for change in (dict(signal="relaxation"), dict(sample_id="z"), dict(sample_id=""),
                       dict(annotator="other"), dict(label=None), dict(label=1)):
            altered_rows.append([dict(labels[0], **change), *labels[1:]])
        for altered in altered_rows:
            with self.subTest(labels=altered), self.assertRaises(ValueError):
                aggregate(samples, altered, answers)

    def test_same_episode_different_agent_cannot_supply_a_reflection(self):
        key = dict(run_id="r", episode_index=1, agent="alice")
        sample = dict(key, signal="relaxation", llm_label=False)
        valid = dict(key, status="valid", label=False)
        other = dict(valid, agent="bob")
        check_judge([sample], "relaxation", [other, valid])
        for rows in ([other], [valid, valid], [dict(valid, status="parse_error")],
                     [dict(valid, label=True)], [dict(valid, label=None)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_judge([sample], "relaxation", rows)

    def test_rejects_unpinned_bytes_before_parsing_or_printing(self):
        with patch.object(Path, "read_bytes", return_value=b"changed"), \
                redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors, \
                self.assertRaises(SystemExit) as error:
            main(["--verify", "inputs"])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("SHA-256 mismatch", errors.getvalue())
        self.assertEqual(output.getvalue(), "")
