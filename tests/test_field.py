"""Exercise the offline path without optional SDKs, native inference or dataset access."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval import evaluate, lineage
from agent_eval.inputs import loads
from benchmarks.field import capture, prepare, records, replay
from benchmarks.field.protocol import digest, parse, read_pages


class FieldTests(unittest.TestCase):
    def test_answer_grammar_does_not_guess_or_turn_malformed_output_into_a_wrong_fact(self):
        self.assertEqual(parse("pr", " [ 03, 4, 5 ] ."), ("3,4,5", []))
        self.assertEqual(parse("qa", " YES. "), ("yes", []))
        self.assertEqual(parse("qa", "No 5, 1", analyst=True, n_pages=5), ("no", [1, 5]))
        for raw in ("no 1 1", "no 0 1", "no 1 6"):
            self.assertEqual(parse("qa", raw, analyst=True, n_pages=5), ("no", []))
        for suite, reply in (("qa", "yes, page 8"), ("pr", "0,0,-1"), ("pr", "Result: 1,2,3"),
                             ("pr", "[truncated]"), ("qa", "[empty]")):
            self.assertEqual(parse(suite, reply), (None, []))
        with self.assertRaises(ValueError):
            parse("other", "no")

    def test_source_checks_precede_optional_imports_and_refuse_ambiguous_paths(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "inputs.json").write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "Unexpected inputs"):
                records.prepared(Path(tmp))
            with self.assertRaisesRegex(ValueError, "Wrong dataset"):
                prepare.load(Path(tmp) / "inputs.json", prepare.VERIFIED, [])
        self.assertEqual(prepare.paths("diff --git a/test b/test\ndiff --git a/test b/test"), ["test"])
        for s in ("", "diff --git a/b b/c", "diff --git a/file 1 b/file 1"):
            with self.assertRaises(ValueError):
                prepare.paths(s)

    def test_incomplete_model_replies_keep_usage_and_never_retry(self):
        for reason, raw, label in (("length", "yes", "[truncated]"), ("stop", " ", "[empty]")):
            wire = {"choices": [{"finish_reason": reason, "message": {"content": raw}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 2}}
            with patch.object(capture, "_post", return_value=json.dumps(wire).encode()) as post:
                result = capture.local_call([], 1111)
            post.assert_called_once()
            self.assertEqual(result["text"], label)
            self.assertEqual(result["invalid_sha256"], digest(raw))
            self.assertEqual(result["usage"]["output_tokens"], 2)
            self.assertEqual(result["usage"]["model_calls"], 1)
            self.assertEqual(parse("qa", result["text"])[0], None)

    def test_reviewer_sees_the_draft_and_only_the_pages_that_were_selected(self):
        source = {"titles": ["A", "B", "C"], "paragraphs": ["first", "second", "third"]}
        task = {"suite": "qa", "id": "case", "question": "Do A and B agree?", "source": source}
        replies = iter(["yes 3 1", "no"])
        inputs = []

        def complete(messages):
            inputs.append(messages[-1]["content"])
            return {"text": next(replies), "usage": {"model_calls": 1}}

        def two_calls(sdk, first, second, ask):
            draft = ask([{"role": "user", "content": first}])
            return draft, ask([{"role": "user", "content": second + "\n" + draft}])

        with patch.object(capture, "run", two_calls):
            trace = capture.capture(task, "fixture", complete)
        self.assertIn("second", inputs[0])
        self.assertNotIn("second", inputs[1])
        self.assertIn("third", inputs[1])
        self.assertIn("yes 3 1", inputs[1])
        self.assertNotIn("<<PAGES>>", inputs[1])
        ref = {k: trace[k] for k in ("id", "suite", "read", "input_sha256")}
        ref.update(answer="no", pages=[1, 3], n_pages=3, lookup=read_pages(task, [1, 3])[1])
        case, actual, expected = records.project(trace, ref, "fixture", task)
        self.assertEqual([a == b for a, b in zip(actual, expected, strict=True)],
                         [True, True, True, False, True, True, True])
        run = evaluate(case)
        self.assertEqual(run["status"], "pass")
        self.assertEqual([(c["status"], c["evidence"]) for c in run["checks"]],
                         [("fail", [4]), ("pass", [4]), ("pass", [7])])
        graph = lineage({**case, **run})
        self.assertEqual(graph["first_failure"], 4)
        self.assertEqual(graph["issues"], [])
        for field in ("input_sha256", "answer", "framework"):
            with self.assertRaises(ValueError):
                records.project({**trace, field: "other"}, ref, "fixture")
        trace["lookup"]["arguments"]["pages"] = [3, 1]
        with self.assertRaisesRegex(ValueError, "page receipt"):
            records.project(trace, ref, "fixture", task)

    def test_archive_contains_both_complete_cohorts_and_matched_controls(self):
        article = (replay.ARCHIVE.parent / "README.md").read_text(encoding="utf-8")
        labels = {"qwen06": "0.6B", "qwen4": "4B"}
        frameworks = {"langgraph": "LangGraph", "crewai": "CrewAI"}
        columns = ("studio_final", "invalid_draft", "wrong_draft", "recovered",
                   "introduced", "tools_and_final", "draft_only")
        for name in replay.MODELS:
            data, raw = replay.build(replay.ARCHIVE, name)
            self.assertLess(len(json.dumps(data).encode()), 2 * 1024 * 1024)
            external = loads((replay.ARCHIVE / f"{name}-external.json").read_bytes())
            rows = replay.compare(data, raw, external)
            self.assertEqual(len(rows), 240)
            self.assertEqual(len({row["id"] for row in rows}), 240)
            self.assertEqual(len({row["id"].split(":")[1] for row in rows}), 120)
            self.assertEqual([c["cases"] for c in replay.counts(rows).values()], [60] * 4)
            for (sdk, suite), tally in replay.counts(rows).items():
                scores = " | ".join(str(tally[k]) for k in columns)
                self.assertIn(f"| {labels[name]} | {frameworks[sdk]} | {suite} | {scores} |", article)
            for row in rows:
                self.assertEqual(row["studio_final"], row["answer"] == row["expected"])
                self.assertEqual(row["studio_draft"], row["draft"] == row["expected"])
                self.assertEqual(row["draft_event"], 4)
                self.assertEqual(row["tools_and_final"], row["agent_strict"] and row["deep_exact_io"]
                                 and row["deep_final"] and row["open_final"])
                self.assertEqual(row["draft_only"],
                                 row["draft"] not in ("[invalid]", row["expected"]) and row["studio_final"]
                                 and row["agent_strict"] and row["deep_exact_io"])
                self.assertFalse(row["invalid_draft"] and row["recovered"])
            self.assertEqual(sum(c["usage"]["model_calls"] for v in data["variants"] for c in v["cases"]), 480)

    def test_walkthrough_replays_the_same_wrong_draft_with_two_different_outcomes(self):
        with TemporaryDirectory() as tmp:
            details = Path(tmp) / "checks.jsonl"
            report = Path(tmp) / "test.json"
            args = ["replay", "--model", "qwen4", "--studio", str(report), "--details", str(details)]
            with patch("sys.argv", args), redirect_stdout(io.StringIO()) as screen:
                replay.main()
            self.assertIn("10 of 170", screen.getvalue())
            self.assertIn("9 distinct tasks", screen.getvalue())
            rows = [loads(line) for line in details.read_bytes().splitlines()]
            selected = [row for row in rows if row["id"].endswith(":django__django-16255")]
            self.assertEqual([(r["draft"], r["answer"], r["draft_only"]) for r in selected],
                             [("1,1,1", "1,2,1", True), ("1,1,1", "1,1,1", False)])
            self.assertEqual([sum(r["id"].startswith(sdk + ":") and r["studio_final"]
                                  and (r["page_mismatch"] or not r["studio_draft"]) for r in rows)
                              for sdk in replay.SDKS], [17, 10])
            self.assertEqual([len(v["cases"]) for v in loads(report.read_bytes())["variants"]], [120, 120])
            original = report.read_bytes()
            for bad in (args, args + ["--pairs", str(Path(tmp) / "input")], args[:-1] + [str(report)]):
                with patch("sys.argv", bad), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    replay.main()
                self.assertEqual(exc.exception.code, 2)
            self.assertEqual(report.read_bytes(), original)

    def test_output_collision_does_not_leave_a_partial_replay(self):
        with TemporaryDirectory() as tmp:
            report = Path(tmp) / "new.json"
            details = Path(tmp) / "existing.jsonl"
            details.write_bytes(b"keep\n")
            for other in (details, Path(tmp) / "missing" / "checks.jsonl"):
                args = ["replay", "--studio", str(report), "--details", str(other)]
                with patch("sys.argv", args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    replay.main()
                self.assertEqual(exc.exception.code, 2)
                self.assertFalse(report.exists())
                self.assertEqual(details.read_bytes(), b"keep\n")

    def test_wrong_pairs_or_changed_external_verdicts_are_rejected(self):
        data, raw = replay.build(replay.ARCHIVE, "qwen06")
        external = loads((replay.ARCHIVE / "qwen06-external.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "exact pairs"):
            replay.compare(data, raw + b" ", external)
        for name, value in (("id", "other"), ("agent_strict", 1), ("deep_final", True), ("deep_draft", True)):
            altered = deepcopy(external)
            altered["rows"][0][name] = value
            with self.assertRaises(ValueError):
                replay.compare(data, raw, altered)
        with self.assertRaises(ValueError):
            replay.compare(data, raw, {**external, "rows": external["rows"][:-1]})

    def test_complete_manifest(self):
        manifest = (replay.ARCHIVE / "SHA256SUMS").read_text("ascii").splitlines()
        files = {"references.jsonl"}
        for name in replay.MODELS:
            files.add(f"{name}-external.json")
            files.update(f"{name}-{sdk}.jsonl" for sdk in replay.SDKS)
        self.assertEqual(sorted(manifest), sorted(
            f"{sha256((replay.ARCHIVE / path).read_bytes()).hexdigest()}  {path}" for path in files))
