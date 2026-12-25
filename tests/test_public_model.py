"""Verify the public capture offline. Recreate prompts only from synthetic local inputs."""

import unittest
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from agent_eval.inputs import loads
from benchmarks.public_tasks.run import DIGESTS, REVISION
from benchmarks.public_tasks.study import (
    SIZE,
    STUDY,
    compress,
    matrix,
    questions,
    replay,
    table,
)
from benchmarks.team_model.collect import MANIFEST, MODEL, ORDERS, READERS, variant_name
from benchmarks.team_model.tasks import PAIRS


class PublicModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archives = {
            "word_sorting": {
                "canary": "private",
                "examples": [{"input": "Sort: wood pea melon pea", "target": "melon pea pea wood"}]
                * (SIZE + 1),
            },
            "dyck_languages": {
                "canary": "private",
                "examples": [
                    {"input": "Finish: (", "target": ")"},
                    *[{"input": "Finish: ( [ ] < {", "target": "} > )"}] * SIZE,
                ],
            },
        }

        def predict(prompts, labels):
            return [(len(prompt), [1] * len(labels)) for prompt in prompts]

        cls.data = matrix(cls.archives, predict, {}, {})
        cls.saved = compress(cls.data)

    def test_distractors_are_false_and_single_position_tasks_are_excluded(self):
        for key, _, _, first, last, label in questions(self.archives):
            self.assertNotEqual(key, "dyck_languages-001")
            endpoints = ("melon", "wood") if key.startswith("word") else ("}", ")")
            values = [claim.split('"')[1] for claim in (first, last)]
            actual = "".join("Y" if x == y else "N" for x, y in zip(values, endpoints, strict=True))
            self.assertEqual(actual, PAIRS[label])
        bad = deepcopy(self.archives)
        bad["dyck_languages"]["examples"][1]["target"] = "} ] )"
        with self.assertRaisesRegex(ValueError, "Reference mismatch"):
            list(questions(bad))

    def test_restore_roles_and_scores_with_no_question_text_in_the_record(self):
        self.assertNotIn("melon", str(self.saved))
        data = replay(self.archives, self.saved)
        self.assertEqual(data, self.data)
        events = data["variants"][2]["cases"][0]["events"]
        self.assertEqual([e["parents"] for e in events[1:]], [[1], [1], [1, 2, 3]])
        self.assertIn("Statement 1: Y\nStatement 2: Y", events[-1]["data"]["prompt"])
        self.assertIn("| parallel | 8/32 | 8/32 | 16/64 | 0 | 0 | 64/128 | 16/64 |", table(data))

    def test_reject_dropped_reader_changed_score_or_misaligned_key(self):
        for change in ("missing", "choice", "score", "key", "length", "extra", "role"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                saved = deepcopy(self.saved)
                row = saved["rows"][0]
                calls = row["parallel"]
                if change == "missing":
                    del calls[0]
                elif change == "choice":
                    calls[0][1] = "N"
                elif change == "score":
                    calls[0][2] += 1
                elif change == "length":
                    calls[0][0] += 1
                elif change == "extra":
                    calls.append(calls[-1])
                elif change == "role":
                    calls[0], calls[-1] = calls[-1], calls[0]
                else:
                    row["key"] = "B"
                replay(self.archives, saved)

    def test_pinned_model_labels_and_usage_without_any_external_files(self):
        raw = STUDY.read_bytes()
        saved = loads(raw)
        self.assertIn(sha256(raw).hexdigest(), STUDY.with_suffix(".md").read_text(encoding="utf-8"))
        self.assertEqual((saved["model"], saved["revision"], saved["sha256"]), (MODEL, REVISION, DIGESTS))
        files = [
            f"{digest}  {Path(path).name}"
            for digest, path in (
                line.split() for line in MANIFEST.read_text(encoding="utf-8").splitlines()
            )
            if Path(path).parent.name == MODEL
        ]
        self.assertEqual(saved["files"], files)
        rows = saved["rows"]
        self.assertEqual(len(rows), 64)
        self.assertEqual(len({r["id"] for r in rows}), 64)
        for group in DIGESTS:
            ids = [r["id"] for r in rows if r["id"].startswith(group + "-")]
            self.assertEqual(len(ids), SIZE)
            self.assertEqual(ids, sorted(ids, key=lambda k: sha256(k.encode()).digest()))
        self.assertEqual("".join(r["key"] for r in rows), "ABCD" * 16)
        totals = []
        for order in ORDERS:
            for mode, readers in READERS.items():
                name = variant_name(mode, order)
                counts = Counter()
                for row in rows:
                    calls = row[name]
                    self.assertEqual(len(calls), readers + 1)
                    for pos, (tokens, choice, *scores) in enumerate(calls):
                        labels = "YN" if pos < readers else "ABCD"
                        self.assertEqual(len(scores), len(labels))
                        self.assertEqual(choice, labels[scores.index(max(scores))])
                        self.assertGreater(tokens, 0)
                        counts["input"] += tokens
                        counts["output"] += 1
                    counts["pass"] += calls[-1][1] == row["key"]
                    if readers == 2:
                        counts["direct"] += calls[0][1] + calls[1][1] == PAIRS[row["key"]]
                totals.append((counts["pass"], counts["direct"], counts["input"], counts["output"]))
        self.assertEqual(
            totals,
            [
                (17, 0, 7573, 64),
                (15, 0, 14167, 128),
                (16, 16, 19302, 192),
                (16, 0, 7573, 64),
                (16, 0, 14167, 128),
                (16, 16, 19302, 192),
            ],
        )

    def test_small_advantage_depends_on_tied_logits(self):
        rows = loads(STUDY.read_bytes())["rows"]
        tied = []
        for row in rows:
            _, choice, *scores = row["single"][0]
            if scores.count(max(scores)) > 1:
                tied.append((row["id"], choice, row["key"]))
                self.assertEqual(scores[1], scores[3])
            self.assertEqual([c[1] for c in row["parallel"]], ["N", "N", "D"])
            self.assertEqual(row["single-reversed"][0][1], "D")
        self.assertEqual(tied, [("dyck_languages-125", "B", "B"), ("dyck_languages-231", "B", "A")])
