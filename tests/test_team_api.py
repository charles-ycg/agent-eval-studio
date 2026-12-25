"""No model or network required. Check handoffs at the API boundary."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from threading import Event
from unittest.mock import patch

from agent_eval import evaluate, experiment
from benchmarks.team_model.tasks import TASKS
from examples import team_api


def reply(text, **counts):
    return {"text": text, "usage": {"model_calls": 1, "duration_ms": 12, **counts}}


class TeamApiTests(unittest.TestCase):
    def test_recorded_http_runs_reproduce_the_published_table_offline(self):
        samples = Path(__file__).resolve().parents[1] / "examples"
        for model, passed, calls in (("qwen25", [3, 3, 3], [12, 24, 36]), ("qwen3", [3, 2, 3], [12, 21, 34])):
            with self.subTest(model=model):
                data = json.loads((samples / f"team-api-{model}.json").read_bytes())
                reports = experiment(data)["reports"]
                self.assertEqual([r["summary"]["pass"] for r in reports], passed)
                self.assertEqual([len(r["rows"]) for r in reports], [12] * 3)
                self.assertEqual([r["breakdown"]["usage"]["model_calls"]["total"] for r in reports], calls)
                self.assertEqual({e["data"]["text"] for r in reports for row in r["rows"]
                                  for e in row["candidate"]["events"] if e["type"] == "answer"}, {"A"})

    def test_parallel_join_uses_both_readers_in_statement_order(self):
        second_ready = Event()
        prompts = []

        def send(messages):
            prompt = messages[-1]["content"]
            if "Statement: North" in prompt:
                self.assertNotIn("South converted", prompt)
                self.assertTrue(second_ready.wait(3), "Reader requests must overlap")
                return reply("N", input_tokens=10)
            if "Statement: South" in prompt:
                self.assertNotIn("North converted", prompt)
                second_ready.set()
                return reply("Y", input_tokens=20, output_tokens=2)
            prompts.append(prompt)
            return reply(" C\n", input_tokens=30, output_tokens=1)

        with (patch.object(team_api, "chat", side_effect=send),
              patch.object(team_api, "monotonic_ns", side_effect=[0, 25_000_000])):
            row = team_api.case(TASKS[0], "parallel", {})
        self.assertEqual(row["usage"], {"duration_ms": 25, "model_calls": 3, "input_tokens": 60})
        user, first, second, editor = row["events"]
        self.assertEqual([e["parents"] for e in (first, second, editor)], [[1], [1], [1, 2, 3]])
        self.assertEqual([e["agent"] for e in (first, second, editor)], ["Reader 1", "Reader 2", "Editor"])
        self.assertEqual(prompts, [editor["data"]["prompt"]])
        self.assertIn(user["data"]["text"], prompts[0])
        self.assertIn("Statement 1: N\nStatement 2: Y", prompts[0])
        self.assertEqual(evaluate(row)["status"], "pass")
        editor["agent"] = "Reader 1"
        self.assertEqual(evaluate(row)["status"], "fail")
        editor["agent"] = "Editor"
        row["events"].append(editor)
        self.assertEqual(evaluate(row)["status"], "fail")

    @patch.object(team_api, "chat")
    def test_grade_stays_local_and_prose_is_rejected(self, chat):
        chat.side_effect = [reply("C"), reply("C"), reply("C because private explanation")]
        correct = team_api.case(TASKS[0], "single", {})
        changed = team_api.case((*TASKS[0][:-1], "A"), "single", {})
        bad = team_api.case(TASKS[0], "single", {})
        self.assertEqual(chat.call_args_list[0], chat.call_args_list[1])
        self.assertEqual([evaluate(r)["status"] for r in (correct, changed, bad)], ["pass", "fail", "fail"])
        self.assertTrue(bad["complete"])
        self.assertNotIn("private", json.dumps(bad))
        self.assertEqual(bad["events"][-1]["name"], "Invalid label")

    @patch.object(team_api, "chat")
    def test_failed_reader_preserves_sibling_and_skips_editor(self, chat):
        def send(messages):
            if "Statement: North" in messages[-1]["content"]:
                raise RuntimeError("private provider details")
            return reply("Y", input_tokens=7)
        chat.side_effect = send
        row = team_api.case(TASKS[0], "parallel", {})
        self.assertEqual(chat.call_count, 2)
        self.assertEqual([e["type"] for e in row["events"]], ["user", "error", "handoff"])
        self.assertEqual(row["events"][-1]["data"]["usage"]["input_tokens"], 7)
        self.assertEqual(set(row["usage"]), {"duration_ms"})
        self.assertEqual(evaluate(row)["status"], "unknown")
        self.assertNotIn("private", json.dumps(row))

    @patch.object(team_api, "chat", return_value=reply("A", output_tokens=2))
    def test_wrong_reader_alphabet_fails_without_a_fabricated_answer(self, chat):
        row = team_api.case(TASKS[1], "serial", {})
        chat.assert_called_once()
        self.assertEqual(row["usage"]["model_calls"], 1)
        self.assertEqual(row["events"][-1]["type"], "error")
        self.assertEqual(evaluate(row)["status"], "fail")

    @patch("agent_eval.models._post")
    def test_cli_runs_distinct_tasks_with_configured_protocol_and_replays(self, post):
        env = {"EVAL_MODEL_URL": "https://example.invalid/v1/messages",
               "EVAL_MODEL_PROTOCOL": "anthropic", "EVAL_MODEL_KEY": "fake-private-key",
               "EVAL_MODEL_NAME": "private-model"}

        def send(conn, url, body, headers, *args):
            self.assertEqual((url.hostname, headers["x-api-key"]), ("example.invalid", env["EVAL_MODEL_KEY"]))
            self.assertEqual((body["model"], body["max_tokens"]), ("private-model", 80))
            self.assertEqual(body["system"], team_api.SYSTEM)
            prompt = body["messages"][0]["content"]
            if "Statement:" in prompt:
                token = "Y"
            elif "Opening stock" in prompt:
                token = "A"
            else:
                token = "B" if "Reader suggestions" in prompt else "C"
            return json.dumps({"stop_reason": "end_turn",
                               "content": [{"type": "thinking", "thinking": "private"},
                                           {"type": "text", "text": token}]}).encode()

        post.side_effect = send
        with (patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()) as out,
              redirect_stderr(io.StringIO()) as err):
            code = team_api.main(["--limit", "2", "--max-tokens", "80"])
        self.assertEqual((code, err.getvalue(), post.call_count), (0, "", 12))
        self.assertNotIn("private", out.getvalue())
        self.assertNotIn("example.invalid", out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual([v["name"] for v in data["variants"]], ["single", "serial", "parallel"])
        result = experiment(data)
        for report, calls in zip(result["reports"], (2, 4, 6), strict=True):
            self.assertEqual([r["id"] for r in report["rows"]], ["DATA-1", "DATA-2"])
            self.assertEqual(report["breakdown"]["usage"]["model_calls"]["total"], calls)
            self.assertTrue(all(not r["candidate"]["lineage"]["issues"] for r in report["rows"]))
        self.assertEqual([r["summary"]["pass"] for r in result["reports"]], [2, 1, 1])
        self.assertEqual(result["reports"][2]["summary"]["regressed"], 1)

    @patch.object(team_api, "chat")
    def test_cli_exit_codes_and_no_calls_on_invalid_input(self, chat):
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                team_api.main([])
        self.assertEqual(error.exception.code, 2)
        with self.assertRaises(ValueError):
            team_api.collect([TASKS[0], TASKS[0]])
        with self.assertRaises(ValueError):
            team_api.collect([TASKS[0], (*TASKS[1][:-1], "AB")])
        chat.assert_not_called()
        problem = RuntimeError("private error")
        problem.model_error = "http_429"
        chat.side_effect = problem
        env = {"EVAL_MODEL_URL": "https://example.invalid/v1/chat/completions", "EVAL_MODEL_NAME": "fake"}
        with (patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()) as out,
              redirect_stderr(io.StringIO()) as err):
            code = team_api.main(["--limit", "1"])
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue().count("http_429"), 1)
        self.assertIn('"model_error": "http_429"', out.getvalue())
        self.assertNotIn("private", out.getvalue() + err.getvalue())
        result = experiment(json.loads(out.getvalue()))
        self.assertEqual([r["summary"]["unknown"] for r in result["reports"]], [1, 1, 1])
