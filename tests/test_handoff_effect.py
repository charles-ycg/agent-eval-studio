"""Check the offline editor contrasts, including outcomes absent from the local captures."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import experiment
from agent_eval.inputs import compact_json
from benchmarks.handoff_effect.collect import CELLS, capture, controls
from benchmarks.handoff_effect.run import REPEAT_SHA256, STUDY, read, replay, table
from benchmarks.team_model.tasks import final_prompt


def recapture(record):
    # Recompute the digest so tests also reach the checks against the original team.
    calls = (row[cell] for row in record["rows"] for cell in CELLS)
    prompts = []

    def predict(batch, labels):
        [prompt] = batch
        prompts.append(prompt)
        length, _, *logits = next(calls)
        return [(length, logits)]

    data = capture(controls()[1], predict, record["environment"])
    return data, prompts


class HandoffEffectTests(unittest.TestCase):
    def test_every_control_and_intervention_matches_its_source(self):
        record = read()
        rebuilt, prompts = recapture(record)
        self.assertEqual(record, rebuilt)
        self.assertEqual((len(prompts), len(set(prompts))), (120, 96))
        studies = replay(record)
        for order, cases in controls()[1].items():
            data = studies[order]
            self.assertLess(len(compact_json(data).encode()), 2 * 1024**2)
            result = experiment(data)
            expected = 2 if order == "ABCD" else 3
            self.assertEqual([r["summary"]["pass"] for r in result["reports"]], [expected] * 5)
            for variant, flips in zip(data["variants"], ((), (), (1,), (2,), (1, 2)), strict=True):
                for original, case in zip(cases, variant["cases"], strict=True):
                    self.assertEqual(case["checks"], original["checks"])
                    question, first, second, editor = case["events"]
                    self.assertEqual(question, original["events"][0])
                    self.assertEqual(editor["parents"], [1, 2, 3])
                    for i, event in enumerate((first, second), 1):
                        value = original["events"][i]["data"]["text"]
                        self.assertEqual(event["agent"], "Experiment")
                        self.assertEqual(event["data"]["observed"], value)
                        self.assertEqual(event["data"]["text"] != value, i in flips)
                    pair = first["data"]["text"] + second["data"]["text"]
                    current = editor["data"]
                    source = original["events"][-1]["data"]
                    self.assertEqual(
                        current["prompt"], final_prompt(question["data"]["text"], pair, order)
                    )
                    self.assertEqual(current["text"], source["text"])
                    self.assertEqual(current["logits"] != source["logits"], bool(flips))
                    self.assertEqual(
                        case["usage"],
                        {"model_calls": 1, "output_tokens": 1, "input_tokens": source["input_tokens"]},
                    )
        guide = STUDY.with_name("README.md").read_text(encoding="utf-8")
        result = table(studies)
        self.assertIn("| ABCD | 2/12 | 0/9 |", result)
        self.assertIn("| DCBA | 3/12 | 0/9 |", result)
        self.assertIn(result, guide)
        self.assertIn(REPEAT_SHA256, guide)

    def test_note_one_and_nonconstant_reader_pair(self):
        notes = [r for r in read()["rows"] if r["id"] == "NOTE-1"]
        self.assertEqual([r["observed"] for r in notes], ["NN", "NN"])
        self.assertEqual(
            [r["unchanged"] for r in notes],
            [
                [135, "A", 14.75, 13.4375, 10.1875, 14.5],
                [135, "D", 13.875, 12.9375, 10.125, 14.8125],
            ],
        )
        for row in read()["rows"]:
            if row["id"] == "NOTE-4":
                self.assertEqual(row["observed"], "NY")
                self.assertEqual(row["NN"][1], "D")

    def test_fixes_regressions_and_joint_verdict_can_differ_from_joint_answer(self):
        record = read()
        one, two, three = record["rows"][:3]
        one["YY"][4] = 99.0  # D to C, fixed only when both change
        two["YN"][3] = 99.0  # D to B, still wrong
        two["YY"][2] = 99.0  # D to A, joint-only verdict change
        three["NY"][2] = 99.0  # D to A, regression
        three["YY"][2] = 99.0  # Same regression when both change
        result = table(replay(recapture(record)[0]))
        self.assertIn("| ABCD | one flip, pooled | 24 | 24 | 2 | 0 | 1 | 1 |", result)
        self.assertIn("| ABCD | flip-both | 12 | 12 | 3 | 2 | 1 | 0 |", result)
        # YY fixes two answers, but only DATA-2 actually needs YY. DATA-1 needs NY.
        self.assertIn("| ABCD | 2/12 | 1/9 | 3/12 | 1/12 | 2/12 | 60 | 8095 | 60 |", result)

    def test_correction_selects_the_right_pair_even_if_only_one_reader_was_wrong(self):
        record = read()
        rows = {r["id"]: r for r in record["rows"] if r["order"] == "ABCD"}
        rows["DATA-1"]["NY"][4] = 99.0  # NN to NY, editor picks C
        rows["NOTE-4"]["YY"][2] = 99.0  # NY to YY, editor picks A
        rows["DATA-2"]["YN"][2] = 99.0  # Editor picks A with a still-wrong suggestion
        result = table(replay(recapture(record)[0]))
        self.assertIn("| ABCD | 2/12 | 2/9 | 3/12 |", result)
        self.assertIn("| DCBA | 3/12 | 0/9 |", result)

    def test_no_eligible_failures_when_editor_or_readers_already_correct(self):
        data = replay(read())["ABCD"]
        for variant in data["variants"]:
            # NOTE-1 failed with correct suggestions. Make DATA-1 pass despite NN.
            cases = [c for c in variant["cases"] if c["id"] in ("DATA-1", "NOTE-1")]
            cases[0]["events"][-1]["data"].update(text="C", logits=[0, 0, 1, 0])
            variant["cases"] = cases
        self.assertIn("| ABCD | 1/2 | N/A |", table({"ABCD": data}))

    def test_control_drift_even_without_label_change_blocks_comparison(self):
        for cell in ("unchanged", "NN", "YY"):
            with self.subTest(cell=cell):
                record = read()
                call = record["rows"][0][cell]
                if cell == "YY":
                    call[0] += 1
                else:
                    call[-1] += 0.125
                with self.assertRaisesRegex(ValueError, "Unstable control|prompt length"):
                    replay(recapture(record)[0])

    def test_corrupt_scores_order_and_assignment_are_rejected(self):
        for field, value in (
            ("YY", [123, "D", 0, 1, True, 4]),
            ("NY", []),
            ("observed", "YN"),
            ("order", "DCBA"),
            ("id", "DATA-2"),
        ):
            with self.subTest(field=field):
                record = read()
                record["rows"][0][field] = value
                with self.assertRaises(ValueError):
                    replay(record)
        record = read()
        record["rows"][0]["YY"][2] += 0.001
        with self.assertRaisesRegex(ValueError, "do not match"):
            replay(record)
        with self.assertRaisesRegex(ValueError, "Missing"):
            replay({**read(), "rows": read()["rows"][:-1]})

    def test_repeat_must_be_separate_and_match_before_scoring(self):
        with TemporaryDirectory() as tmp:
            other = Path(tmp) / "second.json"
            other.write_bytes(STUDY.read_bytes())
            self.assertEqual(read([STUDY, other]), read())
            other.write_bytes(STUDY.read_bytes().replace(b"14.75", b"14.76", 1))
            for repeat in (STUDY, other):
                with self.assertRaisesRegex(ValueError, "separate matching"):
                    read([STUDY, repeat])
