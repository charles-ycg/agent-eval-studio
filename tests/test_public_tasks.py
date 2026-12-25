"""Synthetic cases only. No download or public examples required."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import evaluate, experiment
from agent_eval.inputs import compact_json, loads
from benchmarks.public_tasks.run import dataset, load, summary


EXAMPLES = {
    "word_sorting": {"canary": "local", "examples": [
        {"input": "Sort: zephyr alder alder", "target": "alder alder zephyr"},
    ]},
    "dyck_languages": {"canary": "local", "examples": [
        {"input": "Finish: ( [ ] {", "target": "} )"},
        {"input": "Finish: ( ) < {", "target": "} >"},
    ]},
}


class PublicTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = loads(compact_json(dataset(EXAMPLES)))
        cls.parallel = cls.data["variants"][2]["cases"][0]

    def test_same_inputs_different_organizations_and_forced_delivery(self):
        scored = experiment(self.data, lang="en")
        self.assertEqual([v["name"] for v in scored["variants"]],
                         ["single", "serial", "parallel", "parallel-positional"])
        self.assertEqual([r["summary"]["pass"] for r in scored["reports"]], [3, 3, 3, 0])
        for i, variant in enumerate(self.data["variants"]):
            events = variant["cases"][0]["events"]
            self.assertEqual([e["agent"] for e in events if e["type"] == "job"],
                             ["main", "main"] if i == 0 else ["left", "right"])
            self.assertEqual([e["type"] for e in events[1:5]],
                             ["job", "result"] * 2 if i < 2 else ["job"] * 2 + ["result"] * 2)
            self.assertEqual([e["data"]["call_id"] for e in events if e["type"] == "result"],
                             [1, 2] if i < 2 else [2, 1])
            self.assertEqual([e["data"]["call_id"] for e in events if e["type"] == "consume"],
                             [1, 2] if i < 3 else [2, 1])

    def test_same_receipts_can_hide_or_expose_the_wrong_join(self):
        counts = summary(self.data)
        self.assertEqual(counts["single"]["word_sorting"]["delegated"], 0)
        self.assertEqual(counts["serial"]["dyck_languages"]["delegated"], 4)
        faulty = counts["parallel-positional"]
        self.assertEqual(faulty["word_sorting"], dict(cases=1, exact=1, misplaced=1, hidden=1, passed=0, delegated=2))
        self.assertEqual(faulty["dyck_languages"], dict(cases=2, exact=1, misplaced=2, hidden=1, passed=0, delegated=4))
        for good, bad in zip(*(v["cases"] for v in self.data["variants"][2:]), strict=True):
            self.assertEqual(good["events"][:5], bad["events"][:5])
            checks = {c["id"]: c for c in evaluate(bad)["checks"]}
            self.assertEqual(checks["placement"]["evidence"], [4, 6])
            self.assertEqual(checks["worker"]["status"], "pass")

    def test_mutations_with_correct_reply_and_incomplete_capture(self):
        for position, field, value, rule in [
            (3, "agent", "left", "worker"),
            (5, "partial", {"items": ["other"]}, "placement"),
            (1, "tokens", ["other"], "left"),
        ]:
            case = deepcopy(self.parallel)
            event = case["events"][position]
            if field == "agent":
                event[field] = value
            else:
                event["data"][field] = value
            verdict = {c["id"]: c["status"] for c in evaluate(case)["checks"]}
            self.assertEqual(verdict[rule], "fail")
            self.assertEqual(verdict["exact"], "pass")
        partial = deepcopy(self.data)
        case = partial["variants"][2]["cases"][0]
        del case["events"][3]["data"]["call_id"]
        self.assertEqual(evaluate(case)["status"], "unknown")
        with self.assertRaisesRegex(ValueError, "Incomplete evidence"):
            summary(partial)

    def test_preview_keeps_warning_and_changed_target_only_affects_scoring(self):
        changed = deepcopy(EXAMPLES)
        changed["word_sorting"]["examples"][0]["target"] = "incorrect"
        changed["dyck_languages"]["examples"] *= 2
        preview = dataset(changed, preview=True)
        self.assertEqual(preview["canary"], {"word_sorting": "local", "dyck_languages": "local"})
        for before, after in zip(self.data["variants"], preview["variants"], strict=True):
            self.assertEqual(len(after["cases"]), 4)
            self.assertEqual(before["cases"][0]["events"], after["cases"][0]["events"])
        self.assertEqual(summary(preview)["single"]["word_sorting"]["exact"], 0)

    def test_reject_changed_file_before_parsing(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "word_sorting.json").write_bytes(b"invalid json")
            with self.assertRaisesRegex(ValueError, "differs"):
                load(folder)
