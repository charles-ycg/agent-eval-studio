"""Command-line guidance must be replayable without exposing trace data."""
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval import experiment, report
from agent_eval.__main__ import main
from agent_eval.examples import EXAMPLES, load_example


class CliTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private-input.json"

    def cli(self, *args, expected=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_every_advertised_example_runs(self):
        for mode in ("score", "compare", "analyze"):
            help_text = self.cli(mode, "--help")
            for name in EXAMPLES:
                with self.subTest(mode=mode, example=name):
                    args = (mode, "--example", name, "--lang", "en")
                    if mode == "score" and "variants" in load_example(name):
                        self.assertNotIn(name, help_text)
                        self.assertIn(f"compare --example {name}", self.cli(*args, expected=2))
                    else:
                        self.assertIn(name, help_text)
                        json.loads(self.cli(*args))

    @patch("agent_eval.web.ThreadingHTTPServer")
    def test_reports_are_not_replay_inputs(self, server):
        data = load_example("support")
        stats = json.loads(self.cli("analyze", "--example", "support"))
        for saved in (report(data), experiment(data), stats):
            self.path.write_text(json.dumps(saved), encoding="utf-8")
            for mode in ("score", "compare", "analyze", "serve"):
                options = ("--db", ":memory:") if mode == "serve" else ()
                for lang, hint in (("zh", "原始输入"), ("en", "input JSON")):
                    with self.subTest(mode=mode, lang=lang, fields=list(saved)):
                        error = self.cli(mode, str(self.path), "--lang", lang, *options, expected=2)
                        self.assertIn(hint, error)
                        self.assertNotIn("compare", error)
        server.assert_not_called()

    def test_report_like_metadata_is_allowed_on_valid_input(self):
        data = load_example("support")
        self.assertEqual(report({**data, "rows": [], "summary": {}}), report(data))
        matrix = {"variants": [{"name": "a", "cases": data["candidate"]}]}
        self.assertEqual(experiment({**matrix, "reports": []}), experiment(matrix))

    def test_english_input_errors_are_actionable_and_do_not_print_private_fields(self):
        case = load_example("support")["candidate"][0]
        case["id"] = "private-id"
        for raw, hint in (("{", "line"), ("[]", "cases"), (json.dumps([case, case]), "id"),
                          (json.dumps({"variants": [{"name": "private-run", "cases": [case]}]}), "compare")):
            self.path.write_text(raw, encoding="utf-8")
            error = self.cli("score", str(self.path), "--lang", "en", expected=2)
            self.assertTrue(error.isascii(), error)
            self.assertIn(hint, error.lower())
            self.assertNotIn("private-", error)
        error = self.cli("analyze", str(self.path), "--candidate", "missing", "--lang", "en", expected=2)
        self.assertIn("compare --summary", error)
        self.assertNotIn("private-", error)
        error = self.cli("analyze", "--example", "order", "--candidate", "missing", "--lang", "en", expected=2)
        self.assertIn("ORDER-04", error)

    def test_judge_setup_errors_show_variable_names_only(self):
        with patch.dict(os.environ, {"EVAL_JUDGE_KEY": "private-key"}, clear=True):
            error = self.cli("score", "--judge", "--lang", "en", expected=2)
        self.assertIn("EVAL_JUDGE_URL", error)
        self.assertNotIn("private-key", error)

    def test_file_diagnostics_preserve_the_limit_and_hide_paths(self):
        args = ("serve", str(self.path), "--lang", "en", "--db", ":memory:")
        error = self.cli(*args, expected=2)
        self.assertIn("path", error)
        self.assertNotIn("private-input", error)
        self.path.write_bytes(b" " * (2 * 1024 * 1024 + 1))
        self.assertIn("2 MiB", self.cli(*args, expected=2))
