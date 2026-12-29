"""Only a loopback stub and synthetic settings. Never call a real model."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from threading import Event, Thread
from unittest.mock import patch

from agent_eval import experiment, models
from agent_eval.__main__ import main
from agent_eval.model_data import load_demo
from agent_eval.playground import Playground
from agent_eval.store import Store
from agent_eval.web import Handler

CONFIG = {"EVAL_MODEL_NAME": "sample", "EVAL_MODEL_KEY": "synthetic-key",
          "EVAL_MODEL_URL": "https://example.invalid/private/chat/completions?api-version=1"}
PROMPT = {"prompt": "你好", "confirm": True}
SESSION = "X-Playground-Session"


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, self.headers["Authorization"] == "Bearer synthetic-key", payload))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "你好！"}}],
                                     "usage": {"prompt_tokens": 0, "total_tokens": 20}}).encode())


class PlaygroundTests(unittest.TestCase):
    @classmethod
    def start(cls, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        return server

    @classmethod
    def setUpClass(cls):
        cls.server = cls.start(Handler)
        cls.model = cls.start(LocalModel)

    def setUp(self):
        self.server.playground = None
        self.headers = {"Origin": f"http://127.0.0.1:{self.server.server_port}", "Content-Type": "application/json"}
        self.server.store = Store(":memory:", experiment)
        self.addCleanup(self.server.store.close)
        self.before = self.server.store.db.total_changes
        guard = patch("agent_eval.models.HTTPSConnection", side_effect=AssertionError("remote connection"))
        remote = guard.start()
        self.addCleanup(guard.stop)
        self.addCleanup(remote.assert_not_called)

    def tearDown(self):
        self.assertEqual(self.server.store.db.total_changes, self.before)

    def request(self, data=None, expected=200, *, headers=None, path="/api/playground"):
        body = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
        fields = {k: v for k, v in {**self.headers, **(headers or {})}.items() if v is not None}
        with closing(HTTPConnection(*self.server.server_address, timeout=4)) as conn:
            conn.request("GET" if data is None else "POST", path, body, fields)
            response = conn.getresponse()
            result = json.load(response)
            self.assertEqual(response.status, expected, result)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            if response.getheader(SESSION):
                self.headers[SESSION] = response.getheader(SESSION)
            return result

    def enable(self, **settings):
        with patch("agent_eval.playground.os") as env:
            env.getenv.side_effect = {**CONFIG, **settings}.get
            self.server.playground = Playground()
        return self.request()

    def test_offline_by_default_even_with_model_settings(self):
        with (patch("agent_eval.playground.os") as env, patch("agent_eval.web.os") as host,
              patch.object(ThreadingHTTPServer, "serve_forever", autospec=True) as run,
              redirect_stdout(StringIO()) as out):
            host.environ = {}
            env.getenv.side_effect = CONFIG.get
            args = ["serve", "--db", ":memory:", "--lang", "en", "--port", "0"]
            self.assertEqual(main(args), 0)
            self.assertIsNone(run.call_args.args[0].playground)
            self.assertEqual(self.request(), dict(enabled=False, host="", protocol="", model=""))
            self.assertNotIn(SESSION, self.headers)
            self.assertIn("--playground", self.request(PROMPT, 403)["error"])
            env.getenv.assert_not_called()
            self.assertEqual(main(args + ["--playground"]), 0)
            started = run.call_args.args[0]
            self.assertEqual(started.server_address[0], "127.0.0.1")
            self.assertIn("/?view=playground&lang=en", out.getvalue())
            self.assertNotIn("private", out.getvalue())
            self.assertNotIn("synthetic-key", out.getvalue())

    def test_configuration_errors_are_private_and_precede_startup(self):
        for values, hint in [({}, "EVAL_MODEL_URL"), (dict(CONFIG, EVAL_MODEL_NAME="synthetic-key"), "EVAL_MODEL_NAME"),
                             (dict(CONFIG, EVAL_MODEL_URL="https://synthetic-key@a/chat/completions"), "EVAL_MODEL_URL"),
                             (dict(CONFIG, EVAL_MODEL_URL="https://a;key=bad/chat/completions"), "EVAL_MODEL_URL"),
                             (dict(CONFIG, AGENT_EVAL_CONTAINER="1"), "AGENT_EVAL_CONTAINER")]:
            with (patch("agent_eval.playground.os") as env, patch("agent_eval.web.os") as host,
                  patch("agent_eval.web.ThreadingHTTPServer") as server, redirect_stderr(StringIO()) as err):
                env.getenv.side_effect = values.get
                host.environ = values
                self.assertEqual(main(["serve", "--playground", "--lang", "en"]), 2)
                server.assert_not_called()
                self.assertIn(hint, err.getvalue())
                self.assertNotIn("synthetic-key", err.getvalue())
        value = CONFIG["EVAL_MODEL_KEY"]
        for flag in ("--play", f"--playground={value}", f"--api-key={value}"):
            with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
                main(["serve", flag])
            self.assertNotIn(value, err.getvalue())

    def test_single_call_to_fixed_destination_preserves_observed_usage(self):
        self.model.calls = []
        host = f"127.0.0.1:{self.model.server_port}"
        path = "/private/chat/completions?api-version=1"
        self.assertEqual(self.enable(EVAL_MODEL_URL=f"http://{host}{path}"),
                         dict(enabled=True, host=host, protocol="openai", model="sample"))
        result = self.request(dict(PROMPT, system="用中文", temperature=0, top_p=0.7, max_tokens=512))
        self.assertEqual(result["text"], "你好！")
        self.assertGreaterEqual(result["usage"].pop("duration_ms"), 0)
        self.assertEqual(result["usage"], {"input_tokens": 0, "model_calls": 1})
        self.assertEqual(self.model.calls, [(path, True, {
            "model": "sample", "max_tokens": 512, "temperature": 0, "top_p": 0.7,
            "messages": [{"role": "system", "content": "用中文"}, {"role": "user", "content": "你好"}]})])
        self.request(load_demo(), path="/api/model/preview")
        self.request(PROMPT, 404, path="/api/model/playground")
        self.assertEqual(len(self.model.calls), 1)

    def test_reject_unknown_destinations_stale_pages_and_bad_http(self):
        self.assertEqual(self.enable(), dict(enabled=True, host="example.invalid", protocol="openai", model="sample"))
        stale = self.headers[SESSION]
        self.enable()
        for fields, expected in [({"Origin": None}, 403), ({"Origin": "https://other.invalid"}, 403),
                                 ({"Host": "other.invalid"}, 403), ({SESSION: None}, 403), ({SESSION: stale}, 403),
                                 ({"Content-Type": "text/plain"}, 415), ({"Transfer-Encoding": "chunked"}, 400),
                                 ({"Content-Length": "-1"}, 400), ({"Content-Length": "98305"}, 413)]:
            with self.subTest(fields=fields):
                self.request(PROMPT, expected, headers=fields)

    def test_check_request_before_sending(self):
        self.enable()
        invalid = [[], {}, b'{"private":', b'{"prompt":"private","prompt":"x","confirm":true}',
                   b'{"private":"\xff"}', b"NaN", {"prompt": "x"}, dict(PROMPT, confirm=1),
                   dict(PROMPT, prompt=" "), dict(PROMPT, prompt="x" * 4097), dict(PROMPT, system="x" * 2049),
                   dict(PROMPT, system=[]), dict(PROMPT, max_tokens=True), dict(PROMPT, max_tokens=513),
                   dict(PROMPT, temperature=2.1), dict(PROMPT, top_p=0), dict(PROMPT, top_p=False),
                   dict(PROMPT, temperature=None), dict(PROMPT, top_p=None)]
        for key in ("model", "endpoint", "api_key", "protocol", "messages", "retries", "timeout"):
            invalid.append(dict(PROMPT, **{key: "private"}))
        for data in invalid:
            error = self.request(data, 400, path="/api/playground?lang=en")["error"]
            self.assertTrue(error.isascii())
            self.assertNotIn("private", error)
        self.enable(EVAL_MODEL_PROTOCOL="anthropic", EVAL_MODEL_URL="https://example.invalid/v1/messages")
        self.assertIn("Anthropic", self.request(dict(PROMPT, top_p=1, temperature=0), 400)["error"])

    def test_no_provider_details_in_errors_or_logs_and_no_retries(self):
        self.enable()
        with (patch.object(models, "chat", side_effect=[RuntimeError("private synthetic-key"),
                                                       {"text": "synthetic-key"}, {"text": CONFIG["EVAL_MODEL_URL"]},
                                                       {"text": "ok", "usage": {}}]) as chat,
              redirect_stderr(StringIO()) as err):
            for _ in range(3):
                error = self.request(PROMPT, 502)["error"]
                self.assertNotIn("private", error)
                self.assertNotIn("synthetic-key", error)
            self.assertEqual(self.request(PROMPT), {"text": "ok", "usage": {}})
            self.assertEqual(chat.call_count, 4)
            self.assertEqual(err.getvalue(), "")

    def test_busy_request_is_rejected_without_queueing(self):
        self.enable()
        started, release = Event(), Event()

        def wait(*args, **kwargs):
            started.set()
            release.wait(3)
            return {"text": "ok", "usage": {}}

        with patch.object(models, "chat", side_effect=wait) as chat, ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.request, PROMPT)
            try:
                self.assertTrue(started.wait(2))
                self.request(PROMPT, 429)
            finally:
                release.set()
            self.assertEqual(first.result()["text"], "ok")
            chat.assert_called_once()
