"""Input diagnostics should locate the problem without echoing private trace data."""
import io
import json
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import Mock

from agent_eval import evaluate, experiment, report
from agent_eval.__main__ import main
from agent_eval.web import Handler

CHECK = {"id": "PRIVATE_CHECK", "label": "Input", "kind": "exists", "where": {"type": "user"}}
CASE = {"id": "PRIVATE_ID", "title": "Task", "group": "test", "checks": [CHECK],
        "events": [{"type": "user", "name": "input", "data": {"text": "PRIVATE_TEXT"}}]}


class LocaleTests(unittest.TestCase):
    def test_workbench_and_cli_explain_the_same_input_errors(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        other_input = {**CASE, "events": [{"type": "user", "name": "input", "data": {"text": "other"}}]}
        examples = [
            ([], "nonempty cases"),
            ([{}], "events"),
            ([{"events": []}], "id"),
            ([{**CASE, "title": ""}], "title"),
            ([{k: v for k, v in CASE.items() if k != "events"}], "events"),
            ([{k: v for k, v in CASE.items() if k != "checks"}], "checks"),
            ([{**CASE, "events": None}], "events"),
            ([{**CASE, "events": [{}]}], "type and name"),
            ([{**CASE, "checks": []}], "checks"),
            ([CASE, CASE], "duplicate case id"),
            ([{**CASE, "checks": [CHECK, CHECK]}], "duplicate check id"),
            ([{**CASE, "checks": [{**CHECK, "where": {}}]}], "where"),
            ([{**CASE, "checks": [{**CHECK, "PRIVATE_FIELD": True}]}], "unsupported field"),
            ({"baseline": [CASE], "candidate": [other_input]}, "user inputs"),
            ({"baseline": [CASE], "candidate": [{**other_input, "complete": False}]}, "partial trace"),
            ({"baseline": [CASE], "candidate": [{**CASE, "trial": 2}]}, "trial"),
            ({"baseline": [CASE], "candidate": [{**CASE, "id": "other"}]}, "case ids"),
            ({"baseline": [CASE], "candidate": [{**CASE, "checks": [{**CHECK, "kind": "absent"}]}]}, "checks"),
            ('{"PRIVATE_FIELD": 1, "PRIVATE_FIELD": 2}', "duplicate fields"),
            ('[{"PRIVATE_FIELD": NaN}]', "finite"),
        ]
        with TemporaryDirectory() as folder, closing(HTTPConnection(*server.server_address, timeout=3)) as client:
            path = Path(folder) / "PRIVATE_FILE.json"
            for value, hint in examples:
                raw = value if isinstance(value, str) else json.dumps(value)
                path.write_text(raw, encoding="utf-8")
                with self.subTest(hint=hint), redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(["compare", str(path), "--lang", "en"]), 2)
                    self.assertEqual(out.getvalue(), "")
                    message = err.getvalue().strip()
                    self.assertTrue(message.isascii(), message)
                    self.assertNotIn("PRIVATE", message)
                    self.assertIn(hint, message.lower())
                    for route in ("experiment", "preview", "evaluate"):
                        client.request("POST", f"/api/{route}?lang=en", raw, {"Content-Type": "application/json"})
                        with client.getresponse() as response:
                            self.assertEqual(response.status, 400)
                            self.assertEqual(message, "agent-eval: " + json.load(response)["error"])
            client.request("POST", "/api/experiment", "[]", {"Content-Type": "application/json"})
            with client.getresponse() as response:
                self.assertEqual(response.status, 400)
                self.assertIn("非空用例数组", json.load(response)["error"])

    def test_adapter_errors_and_original_event_names(self):
        for key, hint in (("messages", "messages"), ("langgraph", "LangGraph"),
                          ("agentscope", "AgentScope"), ("spring_ai", "Spring AI")):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, hint) as error:
                    evaluate({key: []}, lang="en")
                self.assertTrue(str(error.exception).isascii())
        messages = [{"role": "user", "content": "输入"}]
        row = {k: v for k, v in CASE.items() if k != "events"}
        cases = [{**row, "messages": messages}]
        self.assertEqual(report(cases, lang="en")["rows"][0]["candidate"]["events"],
                         report(cases)["rows"][0]["candidate"]["events"])

    def test_validation_still_precedes_judging_and_defaults_to_chinese(self):
        judge = Mock()
        first = {**CASE, "checks": [{"id": "judge", "label": "Grade", "kind": "judge", "rubric": "Check"}]}
        bad = {**CASE, "id": "other", "checks": [{"id": "PRIVATE_CHAIN", "label": "Pair", "kind": "chain"}]}
        with self.assertRaisesRegex(ValueError, "Case 2.*key.*steps") as error:
            experiment([first, bad], judge, lang="en")
        self.assertNotIn("PRIVATE", str(error.exception))
        with self.assertRaisesRegex(ValueError, "PRIVATE_CHAIN 需要关联字段"):
            experiment([first, bad], judge)
        with self.assertRaisesRegex(ValueError, "非空用例数组"):
            experiment([])
        judge.assert_not_called()
