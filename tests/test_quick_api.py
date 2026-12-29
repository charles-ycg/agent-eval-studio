"""Check the one-question API path with synthetic credentials and no network."""

import getpass
import io
import json
import os
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval.__main__ import main
from agent_eval.model_data import fingerprint, load_demo

ENV = {"EVAL_MODEL_URL": "https://private-host.invalid/v1/chat/completions",
       "EVAL_MODEL_NAME": "fixture", "EVAL_MODEL_KEY": "private-env"}
ONE = ("run", "studio-mini", "--limit", "1", "--max-requests", "1")
REPLY = b'{"choices":[{"finish_reason":"stop","message":{"content":"29"}}]}'


@patch.dict(os.environ, ENV, clear=True)
class QuickApiTests(unittest.TestCase):
    def setUp(self):
        for name, target, value in (("post", "agent_eval.models._post", REPLY),
                                    ("prompt", "getpass.getpass", "private-prompt"),
                                    ("tty", "sys.stdin.isatty", True)):
            stub = patch(target, return_value=value)
            setattr(self, name, stub.start())
            self.addCleanup(stub.stop)

    def cli(self, *args, expected=0):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            try:
                code = main(["model", *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, err.getvalue())
        self.assertNotIn("private-", out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue())
            return err.getvalue()
        return out.getvalue()

    def test_prompt_overrides_env_once_and_saves_a_replayable_slice(self):
        with TemporaryDirectory() as folder:
            raw = Path(folder) / "first.json"
            self.cli(*ONE, "--ask-key", "--output", raw)
            contents = raw.read_text(encoding="utf-8")
            self.assertNotIn("private-", contents)
            data = json.loads(contents)
            full = load_demo()["dataset"]
            self.assertEqual(data["dataset"]["items"], full["items"][:1])
            run, = data["runs"]
            self.assertEqual(run["dataset_sha256"], fingerprint(data["dataset"]))
            self.assertNotEqual(run["dataset_sha256"], fingerprint(full))
            self.assertEqual(run["predictions"][0]["usage"]["model_calls"], 1)
            self.assertIn("1/1", self.cli("score", raw, "--summary"))
        self.prompt.assert_called_once()
        self.post.assert_called_once()
        _, url, body, headers, *_ = self.post.call_args.args
        self.assertEqual(url.geturl(), ENV["EVAL_MODEL_URL"])
        self.assertEqual(body["messages"], [{"role": "user", "content": full["items"][0]["prompt"]}])
        self.assertEqual(headers, {"Authorization": "Bearer private-prompt"})
        self.assertEqual(os.environ["EVAL_MODEL_KEY"], ENV["EVAL_MODEL_KEY"])

    def test_without_flag_uses_env_and_local_no_key_still_works(self):
        self.tty.return_value = False
        self.cli(*ONE)
        self.assertEqual(self.post.call_args.args[3], {"Authorization": "Bearer private-env"})
        del os.environ["EVAL_MODEL_KEY"]
        os.environ["EVAL_MODEL_URL"] = "http://127.0.0.1:8080/v1/chat/completions"
        self.cli(*ONE)
        self.assertEqual(self.post.call_args.args[3], {})
        self.prompt.assert_not_called()

    def test_budget_uses_available_rows_and_preserves_source_hash(self):
        source = dict(load_demo()["dataset"], sha256="a" * 64)
        source["items"] = source["items"][:1]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "prepared.json"
            path.write_text(json.dumps(source), encoding="utf-8")
            raw = json.loads(self.cli("run", path, "--limit", "5", "--max-requests", "1"))
        self.post.assert_called_once()
        self.assertEqual(raw["dataset"], source)
        self.assertEqual(raw["runs"][0]["dataset_sha256"], fingerprint(source))

    def test_offline_by_default_even_with_env(self):
        self.cli("score", "--summary")
        self.cli("prepare", "--limit", "1")
        self.cli("score", "--ask-key", expected=2)
        self.prompt.assert_not_called()
        self.post.assert_not_called()

    def test_invalid_urls_options_and_budget_do_not_prompt_or_send(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "private-vendor"}, clear=True):
            message = self.cli(*ONE, "--ask-key", expected=2)
            self.assertIn("EVAL_MODEL_URL", message)
            self.assertIn("EVAL_MODEL_NAME", message)
        for options in ({"EVAL_MODEL_URL": ""}, {"EVAL_MODEL_NAME": ""}, {"EVAL_MODEL_PROTOCOL": "private-kind"},
                        {"EVAL_MODEL_URL": "http://private-host.invalid/v1/chat/completions"},
                        {"EVAL_MODEL_URL": "https://private-user@host.invalid/v1/chat/completions"},
                        {"EVAL_MODEL_URL": ENV["EVAL_MODEL_URL"] + "?key=private-query"},
                        {"EVAL_MODEL_URL": "https://private-host.invalid/v1"}):
            with self.subTest(options=options), patch.dict(os.environ, options):
                self.cli(*ONE, "--ask-key", expected=2)
        for flags in (("--limit", "0"), ("--limit", "-1"), ("--limit", "2"), ("--retries", "1"),
                      ("--repeats", "2"), ("--ask-key=private-cli",), ("--key", "private-cli")):
            with self.subTest(flags=flags):
                self.cli(*ONE, "--ask-key", *flags, expected=2)
        self.assertIn("12 requests", self.cli("run", "studio-mini", "--max-requests", "1", expected=2))
        self.post.assert_not_called()
        self.prompt.assert_not_called()

    def test_no_tty_no_echo_fallback_and_no_environment_fallback(self):
        self.tty.return_value = False
        self.assertIn("EVAL_MODEL_KEY", self.cli(*ONE, "--ask-key", expected=2))
        self.prompt.assert_not_called()
        self.tty.return_value = True
        for key in ("", " ", "private-bad key"):
            self.prompt.return_value = key
            self.cli(*ONE, "--ask-key", expected=2)
        for error in (EOFError(), KeyboardInterrupt(), OSError("private-io")):
            self.prompt.side_effect = error
            self.cli(*ONE, "--ask-key", expected=2)
        self.prompt.side_effect = lambda *_: warnings.warn("private-echo", getpass.GetPassWarning)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "unused.json"
            self.cli(*ONE, "--ask-key", "--output", path, expected=2)
            self.assertFalse(path.exists())
        self.post.assert_not_called()

    def test_repeated_trials_prompt_once_and_never_record_a_reflected_key(self):
        self.post.return_value = REPLY.replace(b"29", b"private-prompt")
        raw = json.loads(self.cli("run", "studio-mini", "--limit", "1", "--ask-key",
                                  "--repeats", "2", "--max-requests", "2", expected=1))
        self.prompt.assert_called_once()
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual([row["error"] for row in raw["runs"][0]["predictions"]], ["invalid_response"] * 2)
