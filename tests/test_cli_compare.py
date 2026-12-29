"""Offline tests. Only the temporary test binary is on PATH."""

import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval import model_report
from agent_eval.__main__ import main as studio
from examples.cli_compare import _reply, main


FAKE = """
import json, os, sys, time
from pathlib import Path
args = sys.argv[1:]
if args == ["--version"]:
    print("codex-cli 0.144.5")
    sys.exit()
model = args[args.index("--model") + 1]
prompt = sys.stdin.read()
with Path(__file__).with_name("audit.jsonl").open("a", encoding="utf-8") as audit:
    print(json.dumps(dict(args=args, prompt=prompt, cwd=os.getcwd(), files=os.listdir(),
                          home=os.environ.get("HOME"), keys=list(os.environ))), file=audit)
print("private-diagnostic", file=sys.stderr)
if model == "timeout":
    time.sleep(20)
if model == "broken":
    sys.exit(3)
if model == "malformed":
    print("private-diagnostic")
    sys.exit()
if model == "race":
    target = Path(__file__).with_name("out.json")
    target.unlink()
    target.write_text("other writer")
print(json.dumps(dict(type="thread.started", thread_id="private-thread")))
print(json.dumps(dict(type="turn.started")))
if model in ("unknown-id", "diagnostic"):
    message = "Model metadata for private-name not found." if model == "unknown-id" else "private-error"
    print(json.dumps(dict(type="item.completed", item=dict(type="error", message=message))))
if model == "tool":
    print(json.dumps(dict(type="item.started", item=dict(type="command_execution", command="private-command"))))
print(json.dumps(dict(type="item.completed", item=dict(type="reasoning", text="private-note"))))
print(json.dumps(dict(type="item.completed", item=dict(type="agent_message", phase="commentary", text="private-note"))))
if model != "no-final":
    text = ("A" if model == "old" else "B") if "A. First" in prompt else "done"
    print(json.dumps(dict(type="item.completed", item=dict(type="agent_message", text=text))))
if model != "partial":
    print(json.dumps(dict(type="turn.completed", usage=dict(input_tokens=65, output_tokens=7, cached_input_tokens=8))))
"""


class CliComparisonTests(unittest.TestCase):
    def test_missing_or_invalid_counts_stay_unknown(self):
        message = dict(type="item.completed", item=dict(type="agent_message", text="48"))
        for counts in [None, {}, {"input_tokens": -1, "output_tokens": True}, {"output_tokens": 2**64}]:
            final = dict(type="turn.completed", usage=counts)
            events = "\n".join(map(json.dumps, [message, final]))
            self.assertEqual(_reply(events), {"text": "48"})

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, dict(PATH=str(self.root), HOME=str(self.root), EVAL_MODEL_KEY="fixture",
                                         CODEX_HOME=str(self.root / "auth"), OPENAI_API_KEY="fixture"), clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.cli = self.root / "codex"
        self.cli.write_text(f"#!{sys.executable}\n" + FAKE, encoding="utf-8")
        self.cli.chmod(0o700)
        self.data, self.output = self.root / "items.json", self.root / "out.json"
        self.items = [
            dict(id="q1", category="format", metric="exact", prompt="Return done.\n--flag; echo $HOME",
                 answer="private-key"),
            dict(id="q2", category="logic", metric="choice", prompt="Pick the second.",
                 choices=["First", "Second"], answer="B"),
        ]
        self.data.write_text(json.dumps(self.items), encoding="utf-8")
        self.execute = ["--dataset", self.data, "--execute", "--output", self.output]

    def invoke(self, *args, expected=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            try:
                code = main(list(map(str, args)))
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, err.getvalue())
        self.assertNotIn("private-", out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_default_preview_is_offline_and_never_writes(self):
        with patch("examples.cli_compare.subprocess.Popen") as popen:
            result = self.invoke("--baseline", "old", "--candidate", "new", "--output", self.output)
            self.assertIn("24 CLI turns", result)
            self.assertIn("No requests sent", result)
            popen.assert_not_called()
            self.assertFalse(self.output.exists())

    def test_parse_errors_do_not_echo_credentials_or_option_values(self):
        for args in [("--api-key", "sk-private-example"), ("--limit", "private-invalid"),
                     ("--timeout=private-value",), ("--private-other",)]:
            with self.subTest(args=args):
                self.assertIn("--help", self.invoke("--baseline", "old", *args, expected=2))

    def test_fail_before_launch_on_bad_plan_or_output(self):
        with patch("examples.cli_compare.subprocess.Popen") as popen:
            for args in [[], ["--baseline", "old", "--candidate", "old"], ["--baseline", "old;echo"],
                         ["--candidate=--help"], ["--candidate", "sk-private-example"], ["--baseline", "old", "--limit", "0"],
                         ["--candidate", "new", "--timeout", "nan"], ["--baseline", "old", "--timeout", "0"],
                         ["--baseline", "old", "--candidate", "new", "--max-requests", "3"]]:
                with self.subTest(args=args):
                    self.invoke(*self.execute, *args, expected=2)
            for args in [["--execute"], ["--exec", "--output", self.output], ["--execute", "--output", self.data],
                         ["--execute", "--output", self.root / "bad.jsonl"]]:
                self.invoke("--candidate", "new", "--dataset", self.data, *args, expected=2)
            self.assertEqual(json.loads(self.data.read_bytes()), self.items)
            self.data.write_text(json.dumps([self.items[0]] * 2), encoding="utf-8")
            self.invoke(*self.execute, "--candidate", "new", "--limit", "1", expected=2)
            popen.assert_not_called()
            self.assertFalse(self.output.exists())

    def test_unavailable_and_unverified_cli_never_capture(self):
        with patch("examples.cli_compare._ask") as ask:
            with patch("examples.cli_compare.shutil.which", return_value=None):
                self.invoke(*self.execute, "--baseline", "old", expected=2)
            with patch("examples.cli_compare.shutil.which", return_value=str(self.cli)), \
                    patch("examples.cli_compare.subprocess.run") as probe:
                probe.return_value.returncode = 0
                probe.return_value.stdout = b"codex-cli 0.144.5\nprivate-diagnostic"
                self.invoke(*self.execute, "--baseline", "old", expected=2)
            ask.assert_not_called()
            self.assertFalse(self.output.exists())

    @unittest.skipUnless(os.name == "posix", "The fake executable uses a shebang.")
    def test_interrupt_saves_finished_answers_and_stops_new_turns(self):
        with patch("examples.cli_compare._ask", side_effect=[{"text": "done"}, KeyboardInterrupt]) as ask:
            self.invoke(*self.execute, "--baseline", "old", "--candidate", "new", expected=1)
        self.assertEqual(ask.call_count, 2)
        old, new = json.loads(self.output.read_bytes())["runs"]
        self.assertEqual(old["predictions"][0]["text"], "done")
        self.assertEqual(old["predictions"][1]["error"], "interrupted")
        self.assertEqual([p["error"] for p in new["predictions"]], ["not_run", "not_run"])

    @unittest.skipUnless(os.name == "posix", "The fake executable uses a shebang.")
    def test_only_rendered_questions_reach_isolated_cli_and_results_replay(self):
        summary = self.invoke(*self.execute, "--baseline", "old", "--candidate", "new", "--max-requests", "4")
        self.assertIn("Fixed", summary)
        audit = (self.root / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("private-key", audit)
        records = [json.loads(line) for line in audit.splitlines()]
        self.assertEqual([r["prompt"] for r in records],
                         [self.items[0]["prompt"], "Pick the second.\nA. First\nB. Second\nAnswer with one letter only."] * 2)
        self.assertEqual(len({r["cwd"] for r in records}), 4)
        for row in records:
            args = row["args"]
            self.assertEqual((args[0], args[-1]), ("exec", "-"))
            self.assertNotIn(row["prompt"], args)
            self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
            for option in ("--ephemeral", "--ignore-user-config", "--ignore-rules", "--json", "--strict-config",
                           'web_search="disabled"', 'approval_policy="never"', "mcp_servers={}"):
                self.assertIn(option, args)
            flags = {args[i + 1] for i, flag in enumerate(args) if flag == "--disable"}
            self.assertTrue({"shell_tool", "apps", "plugins", "multi_agent", "hooks", "computer_use"} <= flags)
            self.assertEqual(row["files"], [])
            self.assertEqual(Path(row["home"]).resolve(), Path(row["cwd"]))
            self.assertFalse(Path(row["cwd"]).exists())
            self.assertFalse({"EVAL_MODEL_KEY", "OPENAI_API_KEY"} & set(row["keys"]))
        raw = json.loads(self.output.read_bytes())
        self.assertNotIn("private-", json.dumps(raw["runs"]))
        for run in raw["runs"]:
            self.assertEqual(run["protocol"], "offline")
            self.assertIn("0.144.5", run["version"])
            self.assertIn("tool use rejected", run["version"])
            usage = run["predictions"][0]["usage"]
            self.assertEqual((usage["input_tokens"], usage["output_tokens"]), (65, 7))
            self.assertEqual(run["settings"]["timeout"], 120)
            self.assertIn("duration_ms", run["predictions"][0]["usage"])
        report = model_report(raw, web=True)
        self.assertEqual(report["runs"][1]["paired"]["fixed"], 1)
        with redirect_stdout(StringIO()) as scored:
            self.assertEqual(studio(["model", "score", str(self.output)]), 0)
        self.assertEqual(json.loads(scored.getvalue()), report)

    @unittest.skipUnless(os.name == "posix", "The fake executable uses a shebang.")
    def test_separate_captures_pair_offline_and_preserve_previous_output(self):
        self.invoke(*self.execute, "--baseline", "old")
        previous = self.output.read_bytes()
        self.invoke(*self.execute, "--candidate", "new", expected=2)
        self.assertEqual(self.output.read_bytes(), previous)
        new = self.root / "new.json"
        self.invoke("--dataset", self.data, "--execute", "--output", new, "--candidate", "new")
        with redirect_stdout(StringIO()) as scored:
            self.assertEqual(studio(["model", "score", str(self.output), str(new)]), 0)
        self.assertEqual(json.loads(scored.getvalue())["runs"][1]["paired"]["fixed"], 1)

    @unittest.skipUnless(os.name == "posix", "The fake executable uses a shebang.")
    def test_errors_remain_in_denominator_without_logs_or_partial_text(self):
        for model, code in [("broken", "cli_error"), ("tool", "tool_event"), ("partial", "invalid_response"),
                            ("unknown-id", "model_metadata"), ("diagnostic", "cli_error"),
                            ("malformed", "invalid_response"), ("no-final", "invalid_response"),
                            ("timeout", "timeout")]:
            with self.subTest(model=model):
                path = self.root / (model + ".json")
                self.invoke("--dataset", self.data, "--limit", "1", "--candidate", model, "--execute", "--output",
                            path, "--timeout", "0.1" if model == "timeout" else "5", expected=1)
                raw = json.loads(path.read_bytes())
                self.assertNotIn("private-", json.dumps(raw["runs"]))
                row, = raw["runs"][0]["predictions"]
                self.assertEqual(row["error"], code)
                self.assertNotIn("text", row)
                self.assertEqual(model_report(raw)["runs"][0]["summary"]["coverage"], 0)

    @unittest.skipUnless(os.name == "posix", "The fake executable uses a shebang.")
    def test_recover_replaced_output_without_overwriting_other_writer(self):
        result = self.invoke(*self.execute, "--limit", "1", "--candidate", "race", expected=2)
        self.assertEqual(self.output.read_bytes(), b"other writer")
        saved, = self.root.glob("model-recovery-*.json")
        self.assertIn(saved.name, result)
        self.assertEqual(model_report(json.loads(saved.read_bytes()))["runs"][0]["summary"]["total"], 1)
