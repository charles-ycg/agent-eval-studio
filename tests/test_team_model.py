"""Re-score the complete local inference matrix on machines without MLX."""

import unittest
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import compare_reports, evaluate, experiment, lineage, load_example
from agent_eval.inputs import loads
from benchmarks.team_model.collect import MANIFEST, MODEL, case, verified_files
from benchmarks.team_model.run import TRACES, audit_case, summarize, table
from benchmarks.team_model.tasks import PAIRS, TASKS


class TeamModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = loads(TRACES.read_bytes())
        cls.variants = cls.data["variants"]

    def test_archived_metrics_and_model_files(self):
        self.assertLess(TRACES.stat().st_size, 2 * 1024**2)
        files = {}
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            digest, name = line.split()
            if Path(name).parent.name == MODEL:
                files[Path(name).name] = digest
        self.assertEqual(len(files), 9)
        self.assertEqual(self.data["sha256"], [f"{digest}  {name}" for name, digest in files.items()])
        rows = summarize(self.data)
        self.assertEqual([s["pass"] for _, s, _ in rows], [2, 3, 2, 2, 3, 3])
        self.assertEqual([c["correct"] for _, _, c in rows], [11, 12, 10, 12, 12, 12])
        self.assertEqual([c["model_calls"] for _, _, c in rows], [12, 24, 36] * 2)
        self.assertEqual([c["batches"] for _, _, c in rows], [12, 24, 24] * 2)
        self.assertEqual([c["input_tokens"] for _, _, c in rows], [1199, 2302, 3137] * 2)
        self.assertEqual([c["overruled"] for _, _, c in rows], [0, 0, 3, 0, 0, 1])
        guide = Path(__file__).resolve().parents[1] / "benchmarks/team_model/README.md"
        text = guide.read_text(encoding="utf-8")
        self.assertIn(table(self.data), text)
        self.assertIn(sha256(TRACES.read_bytes()).hexdigest(), text)
        self.assertEqual(load_example("team"), self.data)

    def test_lineage_records_independent_readers_and_the_editor_join(self):
        links = {
            "single": [(1, 2)],
            "serial": [(1, 2), (1, 3), (2, 3)],
            "parallel": [(1, 2), (1, 3), (1, 4), (2, 4), (3, 4)],
        }
        result = experiment(self.data)
        for variant, report in zip(result["variants"], result["reports"], strict=True):
            for row in report["rows"]:
                graph = lineage(row["candidate"])
                self.assertEqual(graph["issues"], [])
                self.assertEqual(
                    graph["edges"],
                    [{"source": a, "target": b, "kind": "parent"} for a, b in links[variant["version"]]],
                )
                if variant["name"] == "parallel" and row["id"] == "NOTE-1":
                    self.assertEqual(graph["failure_evidence"], [4])
                    self.assertEqual(graph["propagated"], [])

    def test_option_reversal_preserves_every_reader_and_label(self):
        for group in ("DATA", "CODE", "NOTE"):
            self.assertEqual(Counter(t[-1] for t in TASKS if t[0].startswith(group)), Counter("ABCD"))
        for original, changed in zip(self.variants[:3], self.variants[3:], strict=True):
            for a, b in zip(original["cases"], changed["cases"], strict=True):
                self.assertEqual(a["events"][:-1], b["events"][:-1])
                self.assertEqual(a["checks"], b["checks"])
                before = a["events"][-1]["data"]["prompt"].splitlines()
                after = b["events"][-1]["data"]["prompt"].splitlines()
                self.assertEqual(after, before[:5] + before[5:9][::-1] + before[9:])

    def test_paired_verdicts_and_join_failure(self):
        reports = experiment(self.data)["reports"]
        self.assertEqual(
            [(row["id"], row["change"]) for row in reports[2]["rows"] if row["change"] != "same"],
            [("CODE-2", "fixed"), ("NOTE-1", "regressed")],
        )
        comparison = compare_reports(reports[2], reports[5])
        self.assertEqual(
            [row["id"] for row in comparison["rows"] if row["change"] == "fixed"], ["NOTE-1"]
        )
        item = next(c for c in self.variants[2]["cases"] if c["id"] == "NOTE-1")
        self.assertEqual([e["data"]["text"] for e in item["events"][1:]], ["N", "N", "A"])
        self.assertEqual(item["usage"]["input_tokens"], 63 + 64 + 135)
        self.assertEqual(evaluate(item)["checks"][1]["evidence"], [4])

    def test_reader_accuracy_depends_on_one_tie(self):
        yes = []
        recorded = n_first = 0
        for item in self.variants[2]["cases"]:
            truth = PAIRS[item["checks"][1]["value"]]
            for event, target in zip(item["events"][1:3], truth, strict=True):
                data = event["data"]
                if data["text"] == "Y":
                    yes.append((item["id"], event["agent"], data["logits"]))
                y, n = data["logits"]
                recorded += data["text"] == target
                n_first += ("Y" if y > n else "N") == target
        self.assertEqual(yes, [("NOTE-4", "Reader 2", [20.25, 20.25])])
        self.assertEqual((recorded, n_first), (13, 12))

    def test_single_omits_both_suggestions_and_the_final_instruction(self):
        for single, parallel in zip(self.variants[::3], self.variants[2::3], strict=True):
            for a, b in zip(single["cases"], parallel["cases"], strict=True):
                self.assertEqual(a["id"], b["id"])
                question, suffix = b["events"][-1]["data"]["prompt"].split("\nReader suggestions")
                self.assertEqual(question, a["events"][-1]["data"]["prompt"])
                self.assertTrue(suffix.endswith("Check them and choose A, B, C or D."))

    def test_trace_audit_rejects_bad_handoffs_even_when_answer_matches(self):
        original = self.variants[2]["cases"][2]
        for change in (
            "missing",
            "role",
            "join",
            "branch",
            "parent",
            "batch",
            "logits",
            "types",
            "usage",
        ):
            with self.subTest(change=change):
                row = deepcopy(original)
                events = row["events"]
                if change == "missing":
                    del events[1]
                elif change == "role":
                    events[2]["agent"] = "Reader 1"
                elif change == "join":
                    events[-1]["data"]["prompt"] = events[0]["data"]["text"]
                elif change == "branch":
                    events[2]["parents"] = [1, 2]
                elif change == "parent":
                    events[-1]["parents"] = [1, 2]
                elif change == "batch":
                    events[2]["data"]["row"] = 1
                elif change == "logits":
                    events[1]["data"]["logits"] = [99.0, 0.0]
                elif change == "types":
                    events[1]["data"]["logits"] = ["0", "1"]
                else:
                    row["usage"]["model_calls"] -= 1
                self.assertEqual(evaluate(row)["status"], "pass")
                with self.assertRaisesRegex(ValueError, "Inconsistent evidence"):
                    audit_case(TASKS[2], "parallel", "ABCD", row)

    def test_batched_inputs_ignore_the_key_and_feed_both_suggestions(self):
        calls = []

        def predict(prompts, labels):
            calls.append((prompts, labels))
            if labels == "YN":
                return [(9, [1, 2]), (10, [2, 1])]
            return [(20, [0, 0, 1, 1])]

        captured = case(TASKS[0], "parallel", "ABCD", predict)
        self.assertEqual([len(prompts) for prompts, _ in calls], [2, 1])
        self.assertIn("Statement 1: N\nStatement 2: Y", calls[1][0][0])
        self.assertEqual(captured["events"][-1]["data"]["text"], "C")
        self.assertEqual(evaluate(captured)["status"], "pass")
        changed = case((*TASKS[0][:-1], "D"), "parallel", "ABCD", predict)
        self.assertEqual(calls[:2], calls[2:])
        self.assertEqual(evaluate(changed)["status"], "fail")
        captured["events"].append(deepcopy(captured["events"][-1]))
        self.assertEqual(evaluate(captured)["status"], "fail")

    def test_corrupt_model_file_stops_before_mlx_import(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / MODEL).mkdir()
            (root / MODEL / "added_tokens.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Fingerprint mismatch"):
                verified_files(root, root)
