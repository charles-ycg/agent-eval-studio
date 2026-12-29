"""Offline model captures. All network responses are synthetic."""

import json
import unittest
from socket import EAI_AGAIN, EAI_NONAME, gaierror
from ssl import SSLCertVerificationError
from threading import Barrier, Lock
from unittest.mock import patch

from agent_eval.model_capture import capture_model
from agent_eval.model_data import fingerprint
from agent_eval.model_eval import from_predictions, model_report
from agent_eval.models import chat, model_error_code

URL = "https://example.invalid/v1/chat/completions"
MODEL = {"endpoint": URL, "model": "fixture", "api_key": "fixture-key"}
ITEM = dict(id="one", category="hidden", prompt="Which?", metric="choice", choices=["red", "blue"], answer="B")
DATA = dict(name="offline", version="1", split="test", items=[ITEM])


def completion(value="B", **counts):
    return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": value}}],
                       "usage": counts}).encode()


class SamplingTests(unittest.TestCase):
    @patch("agent_eval.models._post")
    def test_capture_extracts_final_text_while_import_grades_the_supplied_text(self, post):
        for value, expected in ((" ", "error"), ("<think>draft</think>B", "correct")):
            with self.subTest(value=value):
                post.return_value = completion(value)
                captured = model_report(capture_model(DATA, **MODEL))["runs"][0]
                self.assertEqual(captured["rows"][0]["status"], expected)
                self.assertEqual(captured["summary"]["coverage"], int(expected != "error"))
                raw = from_predictions(DATA, [dict(id="one", text=value)], name="saved")
                imported = model_report(raw)["runs"][0]
                self.assertEqual(imported["rows"][0]["status"], "invalid")
                self.assertEqual(imported["summary"]["coverage"], 1)

    @patch("agent_eval.models._post")
    def test_sampling_fields_by_protocol(self, post):
        both = {"temperature": 0, "top_p": 0.75}
        replies = {
            "openai": completion(),
            "responses": json.dumps({"status": "completed", "output": [
                dict(type="message", role="assistant", status="completed", content=[dict(type="output_text", text="B")])
            ]}).encode(),
            "anthropic": b'{"stop_reason":"end_turn","content":[{"type":"text","text":"B"}]}',
            "gemini": b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"B"}]}}]}',
        }
        for protocol, path, settings in (
            ("openai", "/chat/completions", both), ("responses", "/responses", both),
            ("anthropic", "/messages", {"temperature": 1}), ("anthropic", "/messages", {"top_p": 0.99}),
            ("gemini", "/models/fixture:generateContent", both),
        ):
            with self.subTest(protocol=protocol, settings=settings):
                post.return_value = replies[protocol]
                raw = capture_model(DATA, protocol=protocol, model="fixture",
                                    endpoint="https://example.invalid" + path, **settings)
                self.assertEqual(raw["runs"][0]["predictions"][0]["text"], "B")
                body = post.call_args.args[2]
                if protocol == "gemini":
                    self.assertEqual(body["generationConfig"], dict(maxOutputTokens=256, temperature=0, topP=0.75))
                    self.assertNotIn("temperature", body)
                    self.assertNotIn("top_p", body)
                else:
                    self.assertEqual({k: body[k] for k in both if k in body}, settings)

    @patch("agent_eval.models._post")
    def test_invalid_sampling_is_configuration_error(self, post):
        for settings in (dict(temperature=True), dict(temperature=-0.01), dict(temperature=2.01),
                         dict(temperature=float("nan")), dict(top_p=0), dict(top_p=True), dict(top_p=1.01),
                         dict(top_p=float("inf")), dict(protocol="anthropic", temperature=1.5),
                         dict(protocol="anthropic", temperature=0, top_p=1)):
            options = dict(MODEL, **settings)
            if "protocol" in settings:
                options["endpoint"] = "https://example.invalid/messages"
            with self.subTest(settings=settings), self.assertRaises(ValueError) as failure:
                chat([dict(role="user", content="test")], **options)
            self.assertEqual(model_error_code(failure.exception), "configuration")
        post.assert_not_called()


class CaptureTests(unittest.TestCase):
    @patch("agent_eval.models._post")
    def test_dataset_and_settings_checked_in_full_before_any_calls(self, post):
        bad_data = dict(DATA, items=[ITEM, dict(ITEM, id="two", answer="C")])
        for change in (dict(dataset=bad_data), dict(name=" "), dict(name=" leading"), dict(version=None),
                       dict(endpoint="http://example.invalid/chat/completions"), dict(api_key="a\nb"),
                       dict(max_tokens=False), dict(timeout=float("nan")), dict(temperature=3),
                       dict(top_p=False), dict(repeats=True), dict(repeats=100001), dict(repeats=0),
                       dict(workers=True), dict(workers=33), dict(workers=0),
                       dict(retries=1.0), dict(retries=-1), dict(retries=4),
                       dict(system=" "), dict(system="\ud800"), dict(system=URL), dict(name=MODEL["api_key"]),
                       dict(input_price=0), dict(output_price=0), dict(input_price=0, output_price=-1),
                       dict(input_price=False, output_price=1), dict(input_price=1, output_price=float("inf")),
                       dict(input_price=float("nan"), output_price=1), dict(input_price=1e308, output_price=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                capture_model(**{**MODEL, "dataset": DATA, **change})
        post.assert_not_called()

    @patch("agent_eval.models._post")
    def test_only_prompts_and_options_sent_and_usage_coverage_preserved(self, post):
        data = dict(DATA, items=[ITEM, dict(id="two", prompt="Repeat.", category="hidden",
                                           metric="exact", answer="private target")])
        post.side_effect = [completion(prompt_tokens=10, completion_tokens=2), completion(completion_tokens=0)]
        with patch("agent_eval.model_capture.monotonic_ns", side_effect=[0, 12_000_000, 20_000_000, 31_000_000]):
            raw = capture_model(data, **MODEL, name="baseline", version="v2", system="Be brief.",
                                temperature=0, top_p=1, input_price=0.5, output_price=3)
        self.assertEqual(raw["schema"], "agent-eval.model.v1")
        self.assertEqual(raw["dataset"], data)
        run, = raw["runs"]
        self.assertEqual(run["dataset_sha256"], fingerprint(data))
        self.assertEqual((run["name"], run["version"], run["protocol"]), ("baseline", "v2", "openai"))
        self.assertEqual(run["settings"], dict(system="Be brief.", temperature=0, top_p=1, retries=0,
                                               max_tokens=256, timeout=60, workers=1, repeats=1,
                                               input_price=0.5, output_price=3))
        prompts = ["Which?\nA. red\nB. blue\nAnswer with one letter only.", "Repeat."]
        for call, prompt in zip(post.call_args_list, prompts, strict=True):
            self.assertEqual(call.args[2], dict(model="fixture", max_tokens=256, temperature=0, top_p=1,
                             messages=[dict(role="system", content="Be brief."), dict(role="user", content=prompt)]))
        self.assertEqual(run["predictions"], [
            dict(id="one", trial=1, text="B", attempts=1, usage=dict(duration_ms=12, model_calls=1,
                 input_tokens=10, output_tokens=2, cost_usd=0.000011)),
            dict(id="two", trial=1, text="B", attempts=1, usage=dict(duration_ms=11, model_calls=1, output_tokens=0)),
        ])
        self.assertNotIn(URL, json.dumps(raw))
        self.assertNotIn(MODEL["api_key"], json.dumps(raw))

    @patch("agent_eval.models._post", return_value=completion(prompt_tokens=0, completion_tokens=1))
    def test_single_letter_dummy_key_and_zero_prices(self, post):
        raw = capture_model(DATA, endpoint="http://localhost:8080/v1/chat/completions", model="fixture",
                            api_key="B", system="Brief.", input_price=0, output_price=0)
        run, = raw["runs"]
        self.assertEqual(run["name"], "fixture")
        self.assertEqual(run["predictions"][0]["text"], "B")
        self.assertEqual(run["predictions"][0]["usage"]["cost_usd"], 0)
        for key in ("temperature", "top_p"):
            self.assertNotIn(key, post.call_args.args[2])
            self.assertNotIn(key, run["settings"])

    @patch("agent_eval.model_capture.sleep")
    @patch("agent_eval.models.HTTPSConnection")
    def test_transient_retry_retains_elapsed_time_but_omits_unobserved_totals(self, connection, sleep):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [TimeoutError("provider details"), completion(prompt_tokens=4, completion_tokens=5)]
        with patch("agent_eval.model_capture.monotonic_ns", side_effect=[0, 700_000_000]):
            raw = capture_model(DATA, **MODEL, retries=2, input_price=1, output_price=2)
        row, = raw["runs"][0]["predictions"]
        self.assertEqual(row, dict(id="one", trial=1, text="B", attempts=2, usage=dict(duration_ms=700, model_calls=2)))
        sleep.assert_called_once_with(0.5)
        self.assertEqual(connection.call_count, 2)

    @patch("agent_eval.model_capture.sleep")
    @patch("agent_eval.models.HTTPSConnection")
    def test_only_explicit_bounded_retries_on_transient_http_failures(self, connection, sleep):
        for status, settings, count in ((503, {}, 1), (429, {"retries": 2}, 3), (502, {"retries": 3}, 4),
                                         (401, {"retries": 3}, 1), (400, {"retries": 2}, 1), (301, {"retries": 1}, 1)):
            with self.subTest(status=status, settings=settings):
                connection.reset_mock()
                sleep.reset_mock()
                connection.return_value.getresponse.return_value.status = status
                row, = capture_model(DATA, **MODEL, **settings)["runs"][0]["predictions"]
                self.assertEqual((row["error"], row["attempts"], row["usage"]["model_calls"]),
                                 (f"http_{status}", count, count))
                self.assertEqual((connection.call_count, sleep.call_count), (count, count - 1))
                self.assertNotIn("text", row)
                self.assertGreaterEqual(row["usage"]["duration_ms"], 0)

    @patch("agent_eval.model_capture.sleep")
    @patch("agent_eval.models.HTTPSConnection")
    def test_retry_temporary_connections_but_not_tls_or_permanent_dns(self, connection, sleep):
        for cause, attempts in ((ConnectionResetError(), 2), (gaierror(EAI_AGAIN, "temporary"), 2),
                                (SSLCertVerificationError(), 1), (gaierror(EAI_NONAME, "unknown name"), 1)):
            with self.subTest(cause=cause):
                connection.side_effect = cause
                sleep.reset_mock()
                row, = capture_model(DATA, **MODEL, retries=1)["runs"][0]["predictions"]
                self.assertEqual((row["error"], row["attempts"], sleep.call_count), ("network", attempts, attempts - 1))

    @patch("agent_eval.models._post")
    def test_terminal_failures_are_sanitized_and_later_trials_still_run(self, post):
        post.side_effect = [RuntimeError("private provider error"), b'{"choices":[{"finish_reason":"length"}]}',
                            completion(URL), completion(MODEL["api_key"]), completion()]
        raw = capture_model(DATA, **MODEL, repeats=5, retries=3)
        rows = raw["runs"][0]["predictions"]
        self.assertEqual([r.get("error") for r in rows], ["unknown", "truncated", "invalid_response",
                                                         "invalid_response", None])
        self.assertEqual(rows[-1]["text"], "B")
        self.assertEqual(post.call_count, 5)
        for secret in (URL, MODEL["api_key"], "private provider error"):
            self.assertNotIn(secret, json.dumps(raw))

    def test_bounded_parallelism_preserves_order_and_isolates_trials(self):
        items = [dict(id=str(i), category="math", metric="exact", prompt=f"q{i}", answer="x") for i in range(10)]
        barrier, lock = Barrier(2, timeout=3), Lock()
        active = peak = 0

        def reply(messages, **options):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(active, peak)
            barrier.wait()
            with lock:
                active -= 1
            self.assertEqual(len(messages), 1)
            return dict(text=messages[0]["content"], usage={})

        with patch("agent_eval.model_capture.chat", side_effect=reply):
            raw = capture_model(dict(DATA, items=items), **MODEL, repeats=2, workers=2)
        self.assertEqual(peak, 2)
        rows = raw["runs"][0]["predictions"]
        self.assertEqual([(r["id"], r["trial"], r["text"]) for r in rows],
                         [(str(i), trial, f"q{i}") for i in range(10) for trial in (1, 2)])
