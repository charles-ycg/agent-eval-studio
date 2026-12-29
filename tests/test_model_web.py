"""Exercise the local model workbench without providers or benchmark downloads."""

import json
import threading
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval import experiment, from_predictions, model_report, perplexity
from agent_eval.__main__ import main
from agent_eval.inputs import compact_json
from agent_eval.model_data import load_demo
from agent_eval.public_benchmarks import catalog
from agent_eval.store import MAX_BYTES, Store
from agent_eval.web import Handler, ROOT


class ModelWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.server.store = Store(":memory:", experiment)
        self.addCleanup(self.server.store.close)
        self.before = self.server.store.db.total_changes
        for target in ("agent_eval.models._post", "agent_eval.judge._post",
                       "agent_eval.public_benchmarks.HTTPSConnection"):
            guard = patch(target, side_effect=AssertionError(target))
            blocked = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(blocked.assert_not_called)

    def tearDown(self):
        self.assertEqual(self.server.store.db.total_changes, self.before)

    def request(self, path, body=None, *, expected=200, **headers):
        with closing(HTTPConnection(*self.server.server_address, timeout=5)) as conn:
            conn.request("GET" if body is None else "POST", path, body,
                         {"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, expected, data[:240])
            if expected == 200:
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return data

    def api(self, path, payload=None, expected=200):
        body = None if payload is None else compact_json(payload).encode()
        return json.loads(self.request("/api/model/" + path, body, expected=expected))

    def test_model_page_assets_and_offline_catalog(self):
        self.assertIn(b'href="/models"', self.request("/"))
        for path in ("/models", "/models?lang=en", "/models?input=1&lang=en"):
            self.assertEqual(self.request(path), (ROOT / "ui/models.html").read_bytes())
        for file in ("models.js", "models.css"):
            self.assertEqual(self.request("/" + file), (ROOT / "ui" / file).read_bytes())
        self.assertEqual(self.api("catalog"), catalog())
        self.assertEqual(self.api("demo"), load_demo())

    def test_attach_separate_files_and_replay(self):
        sample = load_demo()
        inputs = dict(dataset=sample["dataset"], protocol="offline",
                      runs=[dict(name=r["name"], predictions=r["predictions"]) for r in sample["runs"]])
        raw = self.api("attach", inputs)
        runs = self.api("preview", raw)["runs"]
        self.assertEqual([r["summary"]["correct"] for r in runs], [4, 2])
        self.assertEqual(raw["runs"][0]["dataset_sha256"], sample["runs"][0]["dataset_sha256"])
        item = next(i for i in sample["dataset"]["items"] if i["metric"] == "choice")
        labels = dict(dataset=[item], protocol="choice-likelihood", runs=[
            dict(name="test", predictions=[dict(id=item["id"], option_logprobs=[-3, -2, -4, -5])])])
        choice = self.api("attach?lang=en", labels)
        self.assertEqual(choice["dataset"]["name"], "custom")
        self.assertEqual(self.api("preview", choice)["runs"][0]["rows"][0]["prediction"], "B")
        for invalid in ([], dict(labels, token="private"), dict(inputs, protocol="openai"),
                        dict(inputs, runs=[]), dict(inputs, runs=[*inputs["runs"], *inputs["runs"]]),
                        dict(inputs, runs=[{"name": "x", "predictions": []}])):
            self.assertNotIn("private", self.api("attach", invalid, expected=400)["error"])

    def test_single_and_multiple_imports_rescore_replies_and_preserve_pairing(self):
        demo = self.api("demo")
        first, second = [dict(demo, runs=[run]) for run in demo["runs"]]
        self.assertEqual(self.api("preview", first), model_report(first))
        combined = self.api("preview", demo)
        self.assertEqual(self.api("preview?lang=en", [first, second]), combined)
        self.assertEqual([run["summary"]["correct"] for run in combined["runs"]], [4, 2])
        second["runs"][0]["predictions"][0]["text"] = "29"
        second["runs"][0]["predictions"].reverse()
        updated = self.api("preview", [first, second])["runs"][1]
        self.assertEqual(updated["summary"]["correct"], 3)
        self.assertEqual(updated["rows"][0]["change"], "fixed")
        self.api("preview", combined, expected=400)
        self.api("preview", [first, first], expected=400)

    def test_perplexity_replays_reference_scores_only(self):
        demo = self.api("language-demo")
        self.assertEqual(self.api("ppl?lang=en", demo), perplexity(demo))
        demo["segments"][0]["logprobs"][0] = 1
        for suffix in ("", "?lang=en"):
            self.assertIn("logprobs", self.api("ppl" + suffix, demo, expected=400)["error"])

    @patch.dict("os.environ", {"AGENT_EVAL_CONTAINER": "0"})
    def test_serve_opens_model_inputs_as_read_only_snapshots(self):
        demo = load_demo()
        files = [dict(demo, runs=[run]) for run in demo["runs"]]
        for document in (files[0], demo, files):
            raw = json.dumps(document, indent=2).encode()
            with (TemporaryDirectory() as folder, redirect_stdout(StringIO()) as output,
                  patch.object(ThreadingHTTPServer, "serve_forever", autospec=True) as run):
                path = Path(folder) / "raw.json"
                path.write_bytes(raw)
                self.assertEqual(main(["serve", str(path), "--db", ":memory:", "--port", "0", "--lang", "en"]), 0)
                started = run.call_args.args[0]
                self.assertEqual(output.getvalue(), f"http://127.0.0.1:{started.server_port}/models?input=1&lang=en\n")
            with patch.object(self.server, "startup_input", started.startup_input, create=True):
                snapshot = self.request("/input.json")
                self.assertEqual(snapshot, raw)
                self.request("/input.json?path=other", expected=404)
                replay = self.request("/api/model/preview?lang=en", snapshot)
                self.assertEqual(json.loads(replay), model_report(document))

    def test_serve_explains_how_to_replay_when_given_a_model_score_report(self):
        with TemporaryDirectory() as folder, patch("agent_eval.web.ThreadingHTTPServer") as start:
            path = Path(folder) / "score.json"
            path.write_text(compact_json(model_report(load_demo())), encoding="utf-8")
            for language, hint in (("zh", "原始运行文件"), ("en", "raw file")):
                with redirect_stderr(StringIO()) as errors:
                    self.assertEqual(main(["serve", str(path), "--lang", language]), 2)
                self.assertIn(hint, errors.getvalue())
            start.assert_not_called()

    def test_invalid_runs_are_rejected_without_echoing_private_input(self):
        demo = load_demo()
        first, second = [dict(demo, runs=[run]) for run in demo["runs"]]
        second["runs"][0]["settings"]["api_key"] = "PRIVATE_VALUE"
        with (TemporaryDirectory() as folder, redirect_stderr(StringIO()) as errors,
              patch("agent_eval.web.ThreadingHTTPServer") as start):
            path = Path(folder) / "raw.json"
            for invalid in (second, [first, second]):
                for route in ("preview", "preview?lang=en"):
                    self.assertNotIn("PRIVATE_VALUE", self.api(route, invalid, expected=400)["error"])
                path.write_bytes(compact_json(invalid).encode())
                self.assertEqual(main(["serve", str(path), "--db", ":memory:"]), 2)
            start.assert_not_called()
            self.assertNotIn("PRIVATE_VALUE", errors.getvalue())

    def test_local_json_only_and_no_capture_or_download_route(self):
        self.request("/api/model/demo", Host="external.invalid", expected=404)
        self.request("/api/model/preview", b"{}", Origin="https://external.invalid", expected=403)
        self.request("/api/model/ppl", b"{}", expected=415, **{"Content-Type": "text/plain"})
        self.request("/api/model/preview", b"x", expected=413, **{"Content-Length": str(MAX_BYTES + 1)})
        for path in ("capture", "download", "catalog"):
            self.api(path, {}, expected=404)

    def test_preview_caps_prediction_count_and_expanded_prompts_and_answers_before_scoring(self):
        item = dict(id="a", category="test", metric="exact", prompt="Question", answer="yes")
        large = "字" * 350000
        for fields, count in ((dict(prompt=large), 8), (dict(answer=large), 8),
                              (dict(metric="json", answer=[large]), 8), ({}, 5001)):
            with self.subTest(fields=list(fields)), patch("agent_eval.model_eval.experiment") as score:
                dataset = dict(name="tiny", version="1", split="test", items=[dict(item, **fields)])
                predictions = [dict(id="a", text="yes", trial=i + 1) for i in range(count)]
                raw = from_predictions(dataset, predictions, name="one")
                self.assertLess(len(compact_json(raw).encode()), MAX_BYTES)
                error = self.api("preview?lang=en", raw, expected=400)["error"]
                self.assertIn("8 MiB" if fields else "5,000", error)
                score.assert_not_called()
