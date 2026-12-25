"""Synthetic loopback and mock transport only. No supplier credentials or model calls."""

import json
import unittest
from http.client import BadStatusLine
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

from agent_eval import chat
from agent_eval.models import model_error_code

MESSAGES = [{"role": "system", "content": "只回位置"},
            {"role": "user", "content": "P7?"}, {"role": "assistant", "content": "A"},
            {"role": "user", "content": "P8?"}]
PATH = "/v1/chat/completions"
URL = "https://example.invalid" + PATH
ANSWER = {"choices": [{"finish_reason": "stop", "message": {"content": "B", "reasoning_content": "private"}}]}


class LoopbackTests(unittest.TestCase):
    def test_text_protocols_on_the_wire(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, self.headers, json.loads(body)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(reply).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            base = f"http://localhost:{server.server_port}"

            def check(protocol, path, body, auth, counts):
                result = chat(MESSAGES, endpoint=base + path, model="fixture", protocol=protocol,
                              api_key="example" if auth else None, max_tokens=21)
                target, headers, sent = requests.pop()
                self.assertEqual((target, sent), (path, body))
                self.assertEqual(headers["Content-Type"], "application/json")
                for name in ("Authorization", "x-api-key", "anthropic-version", "x-goog-api-key"):
                    self.assertEqual(headers.get(name), auth.get(name))
                self.assertEqual(result["text"], "B8")
                elapsed = result["usage"].pop("duration_ms")
                self.assertIs(type(elapsed), int)
                self.assertGreaterEqual(elapsed, 0)
                self.assertEqual(result["usage"], {"model_calls": 1, **counts})

            try:
                reply = {"choices": [{"finish_reason": "stop",
                                      "message": {"content": "B8", "reasoning_content": "private"}}],
                         "usage": {"prompt_tokens": 9, "completion_tokens": 0}}
                check("openai", PATH, {"model": "fixture", "messages": MESSAGES, "max_tokens": 21},
                      {}, {"input_tokens": 9, "output_tokens": 0})
                message = {"type": "message", "role": "assistant", "status": "completed"}
                reply = {"status": "completed", "output": [
                    {"type": "reasoning", "summary": []},
                    {**message, "phase": "commentary", "content": [{"type": "output_text", "text": "checking"}]},
                    {**message, "phase": "final_answer",
                     "content": [{"type": "output_text", "text": "B"}, {"type": "output_text", "text": "8"}]}],
                    "usage": {"input_tokens": 9, "output_tokens": 8, "output_tokens_details": {"reasoning_tokens": 5}}}
                history = [*MESSAGES[:2], {**MESSAGES[2], "phase": "final_answer"}, MESSAGES[3]]
                check("responses", "/v1/responses",
                      {"model": "fixture", "input": history, "store": False, "max_output_tokens": 21},
                      {"Authorization": "Bearer example"}, {"input_tokens": 9, "output_tokens": 8})
                self.assertNotIn("phase", MESSAGES[2])
                reply = {"stop_reason": "stop_sequence", "stop_sequence": "END",
                         "content": [{"type": "thinking", "thinking": "private"},
                                     {"type": "text", "text": "B"}, {"type": "text", "text": "8"}],
                         "usage": {"input_tokens": 4, "cache_creation_input_tokens": 2,
                                   "cache_read_input_tokens": 3, "output_tokens": 1}}
                check("anthropic", "/v1/messages",
                      {"model": "fixture", "messages": MESSAGES[1:], "system": "只回位置", "max_tokens": 21},
                      {"x-api-key": "example", "anthropic-version": "2023-06-01"},
                      {"input_tokens": 9, "output_tokens": 1})
                reply = {"candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [
                    {"text": "private", "thought": True}, {"text": "B"}, {"text": "8"}]}}],
                    "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 1, "thoughtsTokenCount": 5}}
                check("gemini", "/v1beta/models/fixture:generateContent",
                      {"systemInstruction": {"parts": [{"text": "只回位置"}]},
                       "contents": [{"role": "user", "parts": [{"text": "P7?"}]},
                                    {"role": "model", "parts": [{"text": "A"}]},
                                    {"role": "user", "parts": [{"text": "P8?"}]}],
                       "generationConfig": {"maxOutputTokens": 21}},
                      {"x-goog-api-key": "example"}, {"input_tokens": 8, "output_tokens": 6})
                self.assertFalse(requests)
            finally:
                server.shutdown()
                thread.join()


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.https = self.enter_patch("HTTPSConnection")
        self.http = self.enter_patch("HTTPConnection")
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps(ANSWER).encode()

    def enter_patch(self, name):
        mocked = patch("agent_eval.models." + name)
        self.addCleanup(mocked.stop)
        return mocked.start()

    def test_bearer_and_limits_without_inventing_usage(self):
        for host in ("api.openai.com", "api.moonshot.cn", "api.moonshot.ai", "api.minimax.cn", "api.minimax.io"):
            result = chat(MESSAGES, endpoint="https://" + host + PATH, model="example", api_key="sample")
            self.https.assert_called_with(host, None, timeout=60)
            method, path, body, headers = self.conn.request.call_args.args
            self.assertEqual((method, path, headers["Authorization"]), ("POST", PATH, "Bearer sample"))
            self.assertEqual(json.loads(body), {"model": "example", "messages": MESSAGES,
                                                "max_completion_tokens": 256})
            self.assertEqual(result["text"], "B")
            self.assertEqual(set(result["usage"]), {"duration_ms", "model_calls"})
        self.response.read.return_value = json.dumps({**ANSWER, "usage": {"prompt_tokens": 3}}).encode()
        result = chat(MESSAGES[1:], endpoint=URL + "?api-version=v1", model="example", timeout=2.5)
        self.https.assert_called_with("example.invalid", None, timeout=2.5)
        self.assertEqual(self.conn.request.call_args.args[1], PATH + "?api-version=v1")
        self.assertEqual(result["usage"]["input_tokens"], 3)
        self.assertNotIn("output_tokens", result["usage"])

    def test_responses_only_accepts_a_complete_final_message(self):
        endpoint = "https://api.openai.com/v1/responses"
        options = dict(endpoint=endpoint, model="fixture", protocol="responses", api_key="sample")
        message = {"type": "message", "role": "assistant", "status": "completed",
                   "content": [{"type": "output_text", "text": "B"}]}
        response = {"status": "completed", "output": [{"type": "reasoning", "status": "completed"}, message]}
        self.response.read.return_value = json.dumps(response).encode()
        self.assertEqual(chat(MESSAGES[:2], **options)["text"], "B")
        self.https.assert_called_with("api.openai.com", None, timeout=60)
        partial = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
        for edit in (
            partial, {"status": "in_progress"}, {"error": {"message": "private"}},
            {"object": "response.output_text.delta"},
            {"incomplete_details": {"reason": "content_filter"}},
            {"output": []}, {"output": [message, message]},
            {"output": [{"type": "function_call"}, message]},
            {"output": [{"type": "reasoning"}]},
            {"output": [{"type": "reasoning", "status": "in_progress"}, message]},
            {"output": [{"type": "reasoning", "status": "incomplete"}, message]},
            {"output": [{"type": "reasoning", "status": None}, message]},
            {"output": [dict(message, phase="commentary")]},
            {"output": [dict(message, role="user")]},
            {"output": [dict(message, phase="progress")]},
            {"output": [{k: v for k, v in message.items() if k != "status"}]},
            {"output": [dict(message, status="incomplete")]},
            {"output": [dict(message, status=None)]},
            {"output": [dict(message, content=message["content"] + [{"type": "refusal"}])]},
        ):
            self.response.read.return_value = json.dumps({**response, **edit}).encode()
            with self.subTest(edit=edit):
                with self.assertRaises(ValueError) as failure:
                    chat(MESSAGES, **options)
                expected = "truncated" if edit is partial else "invalid_response"
                self.assertEqual(model_error_code(failure.exception), expected)
                self.assertNotIn("private", str(failure.exception))

    def test_ipv6_loopback(self):
        conn = self.http.return_value
        conn.getresponse.return_value = self.response
        chat(MESSAGES, endpoint="http://[::1]" + PATH, model="fake")
        self.http.assert_called_once_with("[::1]", None, timeout=60)

    def test_bad_config_rejected_before_connecting(self):
        urls = ["http://example.invalid", "http://127.0.0.1.example.invalid", "http://[::2]",
                "http://localhost:0", "http://localhost:99999", "https://sample@host",
                "ftp://localhost", "https://host\n", "https:///"]
        invalid = [{"endpoint": host + PATH} for host in urls]
        invalid.extend({"endpoint": url} for url in (URL + "#sample", URL + "?key=sample",
                       URL + "?api-version=v1&token=sample", None, "https://host/v1"))
        invalid.extend({"api_key": key} for key in ("", "sample\r\nx", "sample key", "sample\x00", 4))
        invalid.extend({"messages": m} for m in (None, [], [None], MESSAGES[:1], MESSAGES[2:],
                       MESSAGES[1:] + MESSAGES[:1], [{"role": "tool", "content": "ignored"}],
                       [{"role": "user", "content": " "}], [{"role": "user", "content": []}],
                       [{"role": "user", "content": "q", "private": "sample"}]))
        invalid.extend({"model": m} for m in (" x", "x ", "x\ny", "\ud800"))
        invalid.extend([{"protocol": "other"}, {"protocol": "responses"}, {"model": ""}, {"protocol": "anthropic"},
                        {"protocol": "gemini", "endpoint": "https://host/models/other:generateContent"},
                        {"timeout": float("nan")}, {"timeout": float("inf")}, {"timeout": False},
                        {"max_tokens": 0}, {"max_tokens": True}, {"max_tokens": 1.1}])
        for changed in invalid:
            with self.subTest(changed=changed), self.assertRaises(ValueError) as error:
                chat(**{"messages": MESSAGES, "endpoint": URL, "model": "example", **changed})
            self.assertNotIn("sample", str(error.exception))
            self.assertEqual(model_error_code(error.exception), "configuration")
        self.https.assert_not_called()
        self.http.assert_not_called()

    def test_tagged_prefix_is_not_part_of_a_local_reply(self):
        reply = {"choices": [{"finish_reason": "stop", "message": {"content": "<think>\nprivate\n</think>\nB8"}}]}
        self.response.read.return_value = json.dumps(reply).encode()
        self.assertEqual(chat(MESSAGES, endpoint=URL, model="example")["text"], "B8")

    def test_invalid_or_incomplete_output_is_not_an_answer(self):
        for data in (b"not json", b'{"choices":[],"choices":[]}', b"[]", b"\xff",
                     {"error": "private", **ANSWER}, {"choices": []},
                     {"choices": [{"finish_reason": "stop", "message": {"reasoning_content": "private"}}]},
                     {"choices": [{"finish_reason": "stop", "message": {"content": "<think>private"}}]},
                     {"choices": [{"finish_reason": "stop", "message": {"content": "<think>private</think>"}}]},
                     {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]},
                     {"choices": [{"finish_reason": "stop", "message": {"content": "partial", "tool_calls": [{}]}}]},
                     {**ANSWER, "base_resp": {"status_code": 1001}},
                     {**ANSWER, "base_resp": {"status_code": False}},
                     {**ANSWER, "usage": {"prompt_tokens": 10**310}},
                     {**ANSWER, "usage": {"prompt_tokens": False}}, {**ANSWER, "usage": {"completion_tokens": -1}}):
            self.response.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
            with self.subTest(data=data), self.assertRaises(ValueError) as error:
                chat(MESSAGES, endpoint=URL, model="example")
            self.assertNotIn("private", str(error.exception))
        for protocol, path, data in (
            ("anthropic", "/messages", {"stop_reason": "end_turn",
                                        "content": [{"type": "thinking", "text": "private"}]}),
            ("anthropic", "/messages", {"stop_reason": "end_turn",
                                        "content": [{"type": "text", "text": "B"}, {"type": "tool_use"}]}),
            ("gemini", "/models/example:generateContent", {"candidates": [
                {"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "partial"}]}}]}),
            ("gemini", "/models/example:generateContent",
             {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "private", "thought": True}]}}]}),
            ("gemini", "/models/example:generateContent", {"promptFeedback": {"blockReason": "SAFETY"},
             "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "B"}]}}]}),
        ):
            self.response.read.return_value = json.dumps(data).encode()
            with self.subTest(protocol=protocol), self.assertRaises(ValueError):
                chat(MESSAGES[1:], endpoint="https://host" + path, model="example", protocol=protocol)

    def test_no_redirect_retry_or_error_details(self):
        self.response.status = 307
        with self.assertRaises(RuntimeError) as error:
            chat(MESSAGES, endpoint=URL, model="example")
        self.assertEqual(model_error_code(error.exception), "http_307")
        self.response.read.assert_not_called()
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()
        self.conn.request.side_effect = TimeoutError("sample")
        with self.assertRaisesRegex(RuntimeError, "^模型请求失败$") as error:
            chat(MESSAGES, endpoint=URL, model="example", api_key="sample")
        self.assertEqual(model_error_code(error.exception), "timeout")
        self.assertEqual(self.conn.close.call_count, 2)

    def test_minimax_success_envelope_preserves_the_completed_message(self):
        self.response.read.return_value = json.dumps({**ANSWER, "base_resp": {"status_code": 0}}).encode()
        actual = chat(MESSAGES, endpoint="https://api.minimax.io/v1/chat/completions",
                      model="example", api_key="sample")
        self.assertEqual(actual["text"], "B")

    def test_explicit_output_limits_are_distinct_from_other_invalid_responses(self):
        for protocol, path, data, code in (
            ("openai", PATH, {"choices": [{"finish_reason": "length"}]}, "truncated"),
            ("openai", PATH, {"choices": [{"finish_reason": "model_context_window_exceeded"}]}, "truncated"),
            ("anthropic", "/messages",
             {"stop_reason": "end_turn", "type": "message_delta", "role": "assistant",
              "content": [{"type": "text", "text": "done"}]}, "invalid_response"),
            ("anthropic", "/messages", {"stop_reason": "max_tokens"}, "truncated"),
            ("anthropic", "/messages", {"stop_reason": "model_context_window_exceeded"}, "truncated"),
            ("gemini", "/models/example:generateContent",
             {"candidates": [{"finishReason": "MAX_TOKENS"}]}, "truncated"),
            ("openai", PATH, {"error": {"code": "http_401", "message": "private"}}, "invalid_response"),
            ("anthropic", "/messages", {"stop_reason": "private"}, "invalid_response"),
            ("gemini", "/models/example:generateContent",
             {"candidates": [{"finishReason": "private"}]}, "invalid_response"),
        ):
            self.response.read.return_value = json.dumps(data).encode()
            with self.subTest(protocol=protocol, data=data), self.assertRaises(ValueError) as error:
                chat(MESSAGES, endpoint="https://host" + path, model="example", protocol=protocol)
            self.assertEqual(model_error_code(error.exception), code)
            self.assertNotIn("private", str(error.exception))

    def test_malformed_http_and_unexpected_transport_errors_are_sanitized(self):
        for cause, code in ((BadStatusLine("private-status"), "invalid_response"),
                            (RuntimeError("private-exception"), "unknown")):
            self.conn.getresponse.side_effect = cause
            with self.subTest(code=code), self.assertRaises(RuntimeError) as error:
                chat(MESSAGES, endpoint=URL, model="example")
            self.assertEqual(model_error_code(error.exception), code)
            self.assertNotIn("private", str(error.exception))

    def test_bounded_read(self):
        self.response.read.return_value = b" " * 1048577
        with self.assertRaisesRegex(ValueError, "响应过大") as error:
            chat(MESSAGES, endpoint=URL, model="example")
        self.assertEqual(model_error_code(error.exception), "response_too_large")
        self.response.read.assert_called_once_with(1048577)
