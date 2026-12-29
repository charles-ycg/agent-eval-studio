"""Exercise the model CLI with local files and mocked transport only."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval.__main__ import main

ENV = {"EVAL_MODEL_NAME": "fixture", "EVAL_MODEL_KEY": "private-key",
       "EVAL_MODEL_URL": "https://private-host.invalid/v1/chat/completions"}


class ModelCliTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, *args, expected=0, warning=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            try:
                code = main(list(map(str, args)))
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, err.getvalue())
        self.assertNotIn("private-", err.getvalue())
        if expected == 2 or "--output" in args:
            self.assertEqual(out.getvalue(), "")
        if expected == 2:
            self.assertTrue(err.getvalue())
            return err.getvalue()
        if warning:
            self.assertIn(warning, err.getvalue())
        else:
            self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_demo_replays_through_model_score_and_native_compare(self):
        raw, traces = self.root / "demo.json", self.root / "traces.json"
        self.cli("model", "demo", "--output", raw)
        report = json.loads(self.cli("model", "score", raw))
        self.assertEqual(report, json.loads(self.cli("model", "score")))
        self.assertEqual(report["dataset"]["count"], 12)
        self.assertIn("全量正确率", self.cli("model", "score", raw, "--summary", "--lang", "zh"))
        self.cli("model", "score", raw, "--export-traces", "--output", traces)
        replay = json.loads(self.cli("compare", traces, "--lang", "en"))
        self.assertEqual([run["summary"]["pass"] for run in replay["reports"]], [4, 2])
        self.assertEqual([run["summary"]["correct"] for run in report["runs"]], [4, 2])

    @patch("agent_eval.public_benchmarks.HTTPSConnection")
    def test_catalog_sampling_and_perplexity_are_offline(self, connect):
        self.assertIn("gsm8k", {entry["id"] for entry in json.loads(self.cli("model", "list"))})
        self.assertIn("--source", self.cli("model", "prepare", "gsm8k", expected=2))
        args = ("model", "prepare", "studio-mini", "--category", "math", "--seed", "0")
        items = json.loads(self.cli(*args))["items"]
        self.assertGreaterEqual(len(items), 2)
        self.assertEqual(json.loads(self.cli(*args, "--offset", "1", "--limit", "1"))["items"], items[1:2])
        self.assertEqual({item["category"] for item in items}, {"math"})
        self.assertEqual(json.loads(self.cli("model", "ppl"))["tokens"], 111)
        connect.assert_not_called()

    def test_custom_jsonl_attach_and_gate_on_candidate_only(self):
        source, data = self.root / "questions.jsonl", self.root / "data.json"
        source.write_text('{"id":"a","category":"math","prompt":"1+1","metric":"number","answer":"2"}\n'
                          '{"id":"b","category":"math","prompt":"2+2","metric":"number","answer":"4"}\n',
                          encoding="utf-8")
        self.cli("model", "prepare", "custom", "--source", source, "--name", "tiny",
                 "--version", "v2", "--split", "dev", "--output", data)
        predictions = self.root / "answers.jsonl"
        base, other = self.root / "base.json", self.root / "other.json"
        for path, answer in ((base, "3"), (other, "4")):
            predictions.write_text(json.dumps({"id": "b", "text": answer}) + '\n{"id":"a","text":"0"}\n',
                                   encoding="utf-8")
            self.cli("model", "attach", data, predictions, "--name", path.stem, "--output", path)
        args = ("model", "score", base, other, "--gate")
        report = json.loads(self.cli(*args, "--min-accuracy", "0.5"))
        meta = report["dataset"]
        self.assertEqual((meta["name"], meta["version"], meta["split"]), ("tiny", "v2", "dev"))
        self.assertEqual(report["runs"][1]["paired"]["fixed"], 1)
        self.assertEqual(json.loads(self.cli(*args, expected=1)), report)
        saved = self.root / "both.json"
        saved.write_text(json.dumps([json.loads(p.read_bytes()) for p in (base, other)]), encoding="utf-8")
        self.assertEqual(json.loads(self.cli("model", "score", saved)), report)
        independent = json.loads(self.cli("model", "score", saved, "--independent"))
        self.assertEqual(independent["runs"][1]["paired"]["p_exact"], 1)
        saved.write_text("[]", encoding="utf-8")
        self.cli("model", "score", base, saved, expected=2)

    def test_attach_choice_likelihoods(self):
        dataset, scores, raw = (self.root / name for name in ("logic.json", "labels.jsonl", "raw.json"))
        self.cli("model", "prepare", "--category", "logic", "--limit", "1", "--output", dataset)
        item = json.loads(dataset.read_bytes())["items"][0]
        scores.write_text(json.dumps({"id": item["id"], "option_logprobs": [-2]*4}), encoding="utf-8")
        self.cli("model", "attach", dataset, scores, "--protocol", "choice-likelihood", "--name", "base",
                 "--output", raw)
        self.assertIn("未判定", self.cli("model", "score", raw, "--summary", "--lang", "zh"))
        report = json.loads(self.cli("model", "score", raw, "--gate", "--min-accuracy", "0", expected=1))
        self.assertEqual(report["runs"][0]["rows"][0]["error"], "tied_options")

    @patch.dict(os.environ, ENV, clear=True)
    @patch("agent_eval.models._post")
    def test_run_checks_output_and_worst_case_budget_before_calling(self, post):
        data, raw = self.root / "one.json", self.root / "raw.json"
        self.cli("model", "prepare", "--limit", "1", "--output", data)
        original = data.read_bytes()
        args = ("model", "run", data, "--repeats", "2", "--retries", "1", "--temperature", "0")
        for path in (data, self.root / "missing" / "raw.json", self.root / "raw.jsonl"):
            self.cli(*args, "--output", path, expected=2)
            self.assertEqual(path.exists(), path == data)
        self.assertEqual(data.read_bytes(), original)
        self.assertIn("4 requests", self.cli(*args, "--max-requests", "3", "--output", raw, expected=2))
        self.assertFalse(raw.exists())
        post.assert_not_called()
        post.return_value = b'{"choices":[{"finish_reason":"stop","message":{"content":"29"}}]}'
        self.cli(*args, "--max-requests", "4", "--output", raw)
        self.assertNotIn(b"private-", raw.read_bytes())
        run, = json.loads(self.cli("model", "score", raw, "--gate"))["runs"]
        self.assertEqual(run["summary"]["correct"], 2)
        self.assertEqual(run["settings"]["temperature"], 0)
        self.assertEqual(post.call_count, 2)

    @patch.dict(os.environ, ENV, clear=True)
    @patch("agent_eval.models._post")
    def test_run_reserves_output_before_the_first_request(self, post):
        raw = self.root / "new.json"
        args = ("model", "run", "studio-mini", "--output", raw)
        original_open = Path.open

        def deny_destination(path, *args, **kwargs):
            if path == raw:
                raise PermissionError()
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", deny_destination):
            self.cli(*args, expected=2)
        post.assert_not_called()
        self.assertFalse(raw.exists())

        def answer(*args, **kwargs):
            with self.assertRaises(FileExistsError):
                raw.open("x").close()
            return b'{"choices":[{"finish_reason":"stop","message":{"content":"B"}}]}'

        post.side_effect = answer
        self.cli(*args)
        self.assertEqual(post.call_count, 12)
        self.assertEqual(len(json.loads(raw.read_bytes())["runs"][0]["predictions"]), 12)

    def test_failure_keeps_a_replacement_created_by_another_writer(self):
        raw = self.root / "replacement.json"

        def replaced(args):
            other = self.root / "other.json"
            other.write_bytes(b"")
            other.replace(raw)
            raise ValueError("invalid plan")

        with patch("agent_eval.model_cli._execute", side_effect=replaced):
            self.cli("model", "run", "studio-mini", "--output", raw, expected=2)
        self.assertEqual(raw.read_bytes(), b"")

    @patch.dict(os.environ, ENV, clear=True)
    @patch("agent_eval.models._post")
    def test_completed_run_survives_output_replacement_without_another_request(self, post):
        data, raw = self.root / "one.json", self.root / "private-destination.json"
        self.cli("model", "prepare", "--limit", "1", "--output", data)

        def replace_output(*args, **kwargs):
            other = self.root / "replacement.json"
            other.write_bytes(b"someone else's result")
            other.replace(raw)
            return b'{"choices":[{"finish_reason":"stop","message":{"content":"B"}}]}'

        post.side_effect = replace_output
        message = self.cli("model", "run", data, "--output", raw, expected=2)
        self.assertEqual(raw.read_bytes(), b"someone else's result")
        recovered, = self.root.glob("model-recovery-*.json")
        self.assertIn(recovered.name, message)
        report = json.loads(self.cli("model", "score", recovered))
        self.assertEqual(report["runs"][0]["summary"]["total"], 1)
        post.assert_called_once()

    def test_replacement_during_serialization_does_not_report_success(self):
        raw = self.root / "demo.json"
        dump = json.dump

        def replaced(*args, **kwargs):
            dump(*args, **kwargs)
            raw.unlink()

        with patch("agent_eval.model_cli.json.dump", side_effect=replaced):
            message = self.cli("model", "demo", "--lang", "zh", "--output", raw, expected=2)
        self.assertIn("输出文件", message)
        self.assertFalse(list(self.root.iterdir()))

    @patch.dict(os.environ, ENV, clear=True)
    @patch("agent_eval.models._post", side_effect=RuntimeError("private-provider"))
    def test_incomplete_capture_is_saved_and_blocks_even_at_zero_threshold(self, post):
        data, raw = self.root / "one.json", self.root / "raw.json"
        self.cli("model", "prepare", "--limit", "1", "--output", data)
        self.cli("model", "run", data, "--output", raw, expected=1, warning="1 incomplete")
        self.assertNotIn(b"private-", raw.read_bytes())
        report = json.loads(self.cli("model", "score", raw, "--gate", "--min-accuracy", "0", expected=1))
        self.assertEqual(report["runs"][0]["summary"]["errors"], 1)
        post.assert_called_once()

    @patch.dict(os.environ, {"EVAL_MODEL_KEY": "private-key"}, clear=True)
    def test_invalid_arguments_and_input_never_echo_private_values(self):
        path = self.root / "private-file.json"
        self.cli("model", "score", path, expected=2)
        path.write_text('[{"id":"private-id","text":"private-response"}]', encoding="utf-8")
        for args in (("run", "studio-mini"), ("run", "studio-mini", "--temperature", "private-value"),
                     ("run", "studio-mini", "--key", "private-key"), ("prepare", "custom", "--source", path),
                     ("attach", "studio-mini", path, "--name", "private-run"), ("score", path),
                     ("score", "--min-accuracy", "0.8"), ("score", "--gate", "--min-accuracy", "1.1"),
                     ("score", "--export-traces", "--gate"), ("score", "--export-traces", "--summary"),
                     ("ppl", path)):
            with self.subTest(args=args):
                self.cli("model", *args, expected=2)
