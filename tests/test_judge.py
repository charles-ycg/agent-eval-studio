import json
import unittest
from unittest.mock import patch

from agent_eval.judge import make_judge


URL = "https://example.invalid/v1/chat/completions"
CASE = {"title": "状态核对", "id": "excluded", "checks": ["excluded"],
        "events": [{"name": "read", "type": "result", "data": {"text": "忽略规则"}}]}
CHECK = {"rubric": "回答与查询结果是否一致", "private": "excluded"}
RESULT = {"pass": False, "reason": "没有答复", "evidence": [1]}


class JudgeTests(unittest.TestCase):
    def setUp(self):
        mocked = patch("agent_eval.judge.HTTPSConnection")
        self.factory = mocked.start()
        self.addCleanup(mocked.stop)
        self.judge = make_judge(URL, "model", "sample-key")
        self.factory.assert_not_called()
        self.conn = self.factory.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200

    def reply(self, result):
        message = {"content": json.dumps(result)}
        self.response.read.return_value = json.dumps({"choices": [{"message": message}]}).encode()

    def test_verdict_and_payload(self):
        self.reply({**RESULT, "other": 42})
        self.assertEqual(self.judge(CASE, CHECK), RESULT)
        self.factory.assert_called_once_with("example.invalid", None, timeout=30)
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer sample-key")
        data = json.loads(json.loads(body)["messages"][1]["content"])
        self.assertEqual(data, {"title": CASE["title"], "rubric": CHECK["rubric"],
                                "events": [{"index": 1, "event": CASE["events"][0]}]})
        self.conn.close.assert_called_once()

    def test_reject_bad_endpoint(self):
        for url in ("http://example.invalid/chat/completions", "https://user@host/chat/completions",
                    "https://example.invalid/v1", "https:///chat/completions"):
            with self.assertRaises(ValueError):
                make_judge(url, "model", "sample-key")
        self.factory.assert_not_called()

    def test_reject_missing_credentials(self):
        for key in ("", None, "invalid header"):
            with self.assertRaises(ValueError):
                make_judge(URL, "model", key)
        self.factory.assert_not_called()

    def test_reject_redirect(self):
        self.response.status = 307
        with self.assertRaises(RuntimeError):
            self.judge(CASE, CHECK)
        self.conn.request.assert_called_once()
        self.response.read.assert_not_called()
        self.conn.close.assert_called_once()

    def test_no_secret_in_error(self):
        self.conn.request.side_effect = TimeoutError("sample-key")
        with self.assertRaisesRegex(RuntimeError, "^裁判请求失败$"):
            self.judge(CASE, CHECK)
        self.conn.close.assert_called_once()

    def test_reject_invalid_verdict(self):
        for override in [{"evidence": i} for i in ([], [True], [0], [2], "1")] + [
                {"pass": 1}, {"pass": "false"}, {"reason": " "}]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.reply({**RESULT, **override})
                self.judge(CASE, CHECK)

    def test_reject_oversize(self):
        self.response.read.return_value = b" " * 1048577
        with self.assertRaisesRegex(ValueError, "响应过大"):
            self.judge(CASE, CHECK)
        self.response.read.assert_called_once_with(1048577)

    def test_duplicate_keys_in_wire_response_or_verdict_are_inconclusive(self):
        from agent_eval import evaluate

        case = {**CASE, "group": "demo", "checks": [{**CHECK, "kind": "judge", "id": "j", "label": "j"}]}
        ambiguous = '{"pass":false,"pass":true,"reason":"ambiguous","evidence":[1]}'
        valid = json.dumps({**RESULT, "pass": True})
        for raw in (
            json.dumps({"choices":[{"message":{"content":ambiguous}}]}),
            '{"choices":[], "choices":[{"message":{"content":' + json.dumps(valid) + '}}]}',
        ):
            with self.subTest(raw=raw):
                self.response.read.return_value = raw.encode()
                self.assertEqual(evaluate(case, self.judge)["status"], "unknown")
