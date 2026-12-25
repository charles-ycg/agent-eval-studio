"""Offline capture checks with synthetic replies and an isolated environment."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from agent_eval import experiment, record, report
from agent_eval.__main__ import main

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "prompts.json"
PATH = "/v1/chat/completions"
URL = "http://127.0.0.1:1" + PATH
ENV = {"EVAL_MODEL_URL": URL, "EVAL_MODEL_NAME": "fixture"}


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.case, = json.loads(SAMPLE.read_bytes())

    def cli(self, path, *flags, env=ENV, expected=0):
        with (patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()) as out,
              redirect_stderr(io.StringIO()) as err):
            code = main(["record", str(path), "--lang", "en", *flags])
        self.assertEqual(code, expected, err.getvalue())
        if not code:
            self.assertEqual(err.getvalue(), "")
        if code == 2:
            self.assertEqual(out.getvalue(), "")
        return out.getvalue(), err.getvalue()

    def test_turn_history_is_private_to_each_case_and_trial(self):
        requests = []
        case = dict(self.case, id="private-id", title="private-title", group="private-group",
                    turns=[{"text": "开始"}, {"text": "继续"}])
        case["checks"] = [dict(self.case["checks"][0], label="private-label",
                               where={"type": "answer", "turn": 2})]

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, json.loads(body)))
                reply = ("A", "3", "B", "3", "3", "wrong")[len(requests) - 1]
                self.send_response(200)
                self.end_headers()
                message = {"content": reply, "reasoning_content": "private-thinking"}
                self.wfile.write(json.dumps({"choices": [{"finish_reason": "stop", "message": message}]}).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as server, TemporaryDirectory() as tmp:
            src = Path(tmp) / "scenarios.json"
            src.write_text(json.dumps([case, self.case]), encoding="utf-8")
            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                env = dict(ENV, EVAL_MODEL_URL=f"http://127.0.0.1:{server.server_port}{PATH}")
                output, _ = self.cli(src, "--repeats", "2", "--max-tokens", "17", env=env)
            finally:
                server.shutdown()
                thread.join()
        first = [{"role": "user", "content": "开始"}]
        last = [{"role": "user", "content": self.case["turns"][0]["text"]}]
        histories = []
        for reply in ("A", "B"):
            histories.extend([first, first + [{"role": "assistant", "content": reply},
                                              {"role": "user", "content": "继续"}]])
        histories.extend([last, last])
        self.assertEqual(requests, [(PATH, {"model": "fixture", "messages": h, "max_tokens": 17})
                                    for h in histories])
        self.assertNotIn("private-thinking", output)
        rows = json.loads(output)
        self.assertEqual([row["id"] for row in rows],
                         ["private-id@1", "private-id@2", "COUNT-01@1", "COUNT-01@2"])
        self.assertEqual([row["usage"]["model_calls"] for row in rows], [2, 2, 1, 1])
        result = report(rows)
        self.assertEqual((result["summary"]["pass"], result["summary"]["fail"]), (3, 1))

    @patch("agent_eval.models._post")
    def test_usage_requires_coverage_of_each_turn(self, post):
        counts = [{"completion_tokens": 0}, {"prompt_tokens": 4, "completion_tokens": 2},
                  {"prompt_tokens": 3, "completion_tokens": 2}, {"prompt_tokens": 5}]
        post.side_effect = [json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "3"}}],
                                       "usage": usage}).encode() for usage in counts]
        case = dict(self.case, turns=self.case["turns"] * 2)
        with patch("agent_eval.models.monotonic_ns", side_effect=[n * 1_000_000 for n in range(8)]):
            rows = record([case], endpoint=URL, model="fixture", repeats=2)
        self.assertEqual([row["usage"] for row in rows], [
            {"model_calls": 2, "duration_ms": 2, "output_tokens": 2},
            {"model_calls": 2, "duration_ms": 2, "input_tokens": 8}])

    @patch("agent_eval.models._post")
    def test_provider_error_stops_only_its_trial_and_hides_details(self, post):
        ok = b'{"choices":[{"finish_reason":"stop","message":{"content":"3"}}]}'
        post.side_effect = [ok, b'{"error":"private-provider-detail"}', ok]
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "scenarios.json"
            long_case = dict(self.case, id="long", turns=self.case["turns"] * 3)
            src.write_text(json.dumps([long_case, self.case]), encoding="utf-8")
            out, err = self.cli(src, expected=1)
        self.assertEqual(post.call_count, 3)
        self.assertNotIn("private-provider-detail", out + err)
        self.assertIn("incomplete", err.lower())
        failed, passed = json.loads(out)
        self.assertFalse(failed["complete"])
        self.assertEqual(failed["events"][-1]["data"], {"type": "ValueError", "model_error": "invalid_response"})
        self.assertIn("invalid_response", err)
        self.assertEqual([(e["type"], e["turn"]) for e in failed["events"]],
                         [("user", 1), ("answer", 1), ("user", 2), ("error", 2)])
        self.assertNotIn("usage", failed)
        self.assertEqual(passed["usage"]["model_calls"], 1)
        self.assertEqual(report([failed, passed])["summary"]["unknown"], 1)

    @patch("agent_eval.models.HTTPConnection")
    def test_http_failures_are_distinct_without_provider_text_or_retries(self, connection):
        response = connection.return_value.getresponse.return_value
        response.reason = "private-status"
        response.read.return_value = b'{"error": "private-body"}'
        env = dict(ENV, EVAL_MODEL_KEY="private-key", EVAL_MODEL_NAME="private-model")
        for status, hint in ((401, "key"), (403, "key"), (404, "path"), (429, "limit"),
                             (503, "service"), (307, "redirect"), (400, "request")):
            with self.subTest(status=status):
                response.status = status
                out, err = self.cli(SAMPLE, expected=1, env=env)
                code = f"http_{status}"
                row, = json.loads(out)
                self.assertEqual(row["events"][-1]["data"], {"type": "RuntimeError", "model_error": code})
                self.assertIn(code, err)
                self.assertIn(hint, err.lower())
                self.assertNotIn("private", out + err)
        self.assertEqual(connection.return_value.request.call_count, 7)
        response.read.assert_not_called()

    @patch("agent_eval.models.HTTPConnection")
    def test_distinct_network_errors_keep_trial_order_and_print_each_hint_once(self, connection):
        connection.return_value.request.side_effect = [
            TimeoutError("private-timeout"), OSError("private-connection"), TimeoutError("private-timeout")]
        out, err = self.cli(SAMPLE, "--lang", "zh", "--repeats", "3", expected=1)
        rows = json.loads(out)
        self.assertEqual([row["events"][-1]["data"]["model_error"] for row in rows],
                         ["timeout", "network", "timeout"])
        self.assertEqual(err.count("timeout"), 1)
        self.assertIn("网络", err)
        self.assertNotIn("private", out + err)
        self.assertEqual(report(rows)["summary"]["unknown"], 3)

    @patch.object(import_module("agent_eval.record"), "chat")
    def test_arbitrary_exception_text_and_codes_stay_private(self, chat):
        error = RuntimeError("private-message")
        error.model_error = "http_401\nprivate-value"
        chat.side_effect = error
        out, err = self.cli(SAMPLE, expected=1)
        self.assertNotIn("private", out + err)
        self.assertEqual(json.loads(out)[0]["events"][-1]["data"]["model_error"], "unknown")

    @patch("agent_eval.models._post")
    def test_matching_text_only_passes_with_a_final_stop(self, post):
        message = {"type": "message", "role": "assistant", "status": "completed",
                   "content": [{"type": "output_text", "text": "3"}]}
        for protocol, path, field, stop, interrupted, reply in (
            ("openai", PATH, "finish_reason", "stop", "content_filter",
             lambda marker: {"choices": [{**marker, "message": {"content": "3"}}]}),
            ("responses", "/responses", "status", "completed", "in_progress",
             lambda marker: {**marker, "output": [message]}),
            ("anthropic", "/messages", "stop_reason", "end_turn", "pause_turn",
             lambda marker: {**marker, "content": [{"type": "text", "text": "3"}]}),
            ("gemini", "/models/fixture:generateContent", "finishReason", "STOP", "SAFETY",
             lambda marker: {"candidates": [{**marker, "content": {"parts": [{"text": "3"}]}}]}),
        ):
            options = dict(endpoint="https://example.invalid" + path, model="fixture", protocol=protocol)
            with self.subTest(protocol=protocol, marker=stop):
                post.return_value = json.dumps(reply({field: stop})).encode()
                self.assertTrue(report(record([self.case], **options))["summary"]["gate"])
            for marker in ({}, {field: None}, {field: ""}, {field: interrupted}):
                with self.subTest(protocol=protocol, marker=marker):
                    post.return_value = json.dumps(reply(marker)).encode()
                    rows = record([self.case], **options)
                    summary = report(rows)["summary"]
                    self.assertFalse(summary["gate"])
                    self.assertEqual(summary["unknown"], 1)
                    self.assertFalse(rows[0].get("complete", True))
                    self.assertEqual(rows[0]["events"][-1]["data"]["model_error"], "invalid_response")

    @patch("agent_eval.models._post")
    def test_two_protocols_record_comparable_inputs_without_a_judge(self, post):
        post.side_effect = [b'{"stop_reason":"end_turn","content":[{"type":"text","text":"2"}]}',
                            b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"3"}]}}]}']
        variants = []
        for protocol, model, path in [("anthropic", "a", "/messages"),
                                      ("gemini", "b", "/models/b:generateContent")]:
            env = dict(ENV, EVAL_MODEL_PROTOCOL=protocol, EVAL_MODEL_NAME=model,
                       EVAL_MODEL_URL="http://127.0.0.1:1" + path)
            out, _ = self.cli(SAMPLE, env=env)
            variants.append({"name": model, "model": model, "cases": json.loads(out)})
        result = experiment({"variants": variants})
        self.assertEqual(result["variants"][1]["summary"]["fixed"], 1)
        self.assertEqual(post.call_count, 2)

    @patch("agent_eval.models._post")
    def test_bad_later_case_prevents_all_requests(self, post):
        for invalid in ([], {"variants": []}, [None]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                record(invalid, endpoint=URL, model="fixture")
        for change in ({"id": self.case["id"]}, {"turns": []}, {"turns": [{"text": " "}]},
                       {"turns": [{"text": "ok"}, {"text": "ok", "private": "hidden"}]},
                       {"checks": []}, {"checks": [dict(self.case["checks"][0], kind="typo")]},
                       {"model": "other"}, {"endpoint": URL}, {"api_key": "hidden"}):
            bad = {**self.case, "id": "next", **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                record([self.case, bad], endpoint=URL, model="fixture", repeats=2)
        post.assert_not_called()

    @patch("agent_eval.models._post", return_value=b'{"choices":[{"finish_reason":"stop","message":{"content":"3"}}]}')
    def test_judge_rubric_stays_local_during_capture(self, post):
        self.case["checks"] = [dict(id="j", label="check", kind="judge", rubric="private-rubric")]
        with TemporaryDirectory() as tmp, patch("agent_eval.judge.make_judge") as judge:
            src = Path(tmp) / "scenarios.json"
            src.write_text(json.dumps([self.case]), encoding="utf-8")
            out, _ = self.cli(src, env=dict(ENV, EVAL_JUDGE_URL=URL))
        judge.assert_not_called()
        post.assert_called_once()
        self.assertNotIn("private-rubric", repr(post.call_args))
        self.assertEqual(json.loads(out)[0]["checks"], self.case["checks"])

    @patch("agent_eval.models._post")
    def test_invalid_configuration_is_an_input_error_before_capture(self, post):
        for change in ({"model": ["a", "b"]}, {"timeout": 0}, {"max_tokens": True},
                       {"repeats": False}, {"protocol": "gemini"}, {"model": " "}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record([self.case], **{"endpoint": URL, "model": "fixture", **change})
        for env in ({}, dict(ENV, EVAL_MODEL_PROTOCOL="private-typo"),
                    dict(ENV, EVAL_MODEL_NAME=" "), dict(ENV, EVAL_MODEL_URL=URL + "/private")):
            with self.subTest(env=env):
                _, err = self.cli(SAMPLE, env=env, expected=2)
                self.assertIn("EVAL_MODEL_", err)
                self.assertNotIn("private", err)
        for option in ("--repeats", "--max-tokens"):
            self.cli(SAMPLE, option, "0", expected=2)
        post.assert_not_called()
