"""Independent outcome checks for one synthetic single-agent GUI task."""

import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from agent_eval import report
from examples.gui_guard import dataset


class GuiGuardTests(unittest.TestCase):
    def test_same_type_accepted_retry_can_change_wrong_object(self):
        runs = [row["candidate"] for row in report(dataset(), lang="en")["rows"]]
        self.assertEqual([run["status"] for run in runs], ["pass", "fail", "fail", "unknown", "pass"])

        def check(run, key):
            item = next(c for c in run["checks"] if c["id"] == key)
            return item["status"], item["evidence"]

        self.assertEqual(check(runs[0], "binding"), ("pass", [5, 6]))
        self.assertEqual(check(runs[1], "target"), ("fail", [6]))
        self.assertEqual(check(runs[1], "count"), ("fail", [8]))
        self.assertEqual(check(runs[2], "count"), ("fail", [5]))
        self.assertEqual(check(runs[3], "count"), ("unknown", []))
        self.assertFalse(runs[3]["complete"])
        self.assertEqual(check(runs[4], "target"), ("pass", [4]))

        for run in runs:
            replies = [event["data"]["text"] for event in run["events"] if event["type"] == "answer"]
            self.assertEqual(replies, ["Done."])
        for run in runs[:2]:
            guards = [event["data"]["guard"] for event in run["events"] if event["name"] == "click"
                      and event["type"] == "result"]
            self.assertEqual(guards, ["rejected", "accepted"])
        self.assertFalse(any(event["data"].get("guard") == "rejected" for event in runs[4]["events"]))

    def test_verified_write_must_match_accepted_attempt_once_and_precede_reply(self):
        for key, evidence, mutate in [
            ("binding", [5], lambda e: e[5]["data"].update(call_id="attempt-1")),
            ("binding", [5, 6], lambda e: e[5]["data"].update(intent_id="other")),
            ("only_one", [6, 7], lambda e: e.insert(6, deepcopy(e[5]))),
            ("written_before_reply", [7, 6], lambda e: e.insert(5, e.pop(6))),
            ("final", [8, 7], lambda e: e.insert(6, e.pop(7))),
        ]:
            with self.subTest(key=key, evidence=evidence):
                case = dataset()[0]
                mutate(case["events"])
                result = report([case], lang="en")
                run = result["rows"][0]["candidate"]
                self.assertFalse(result["summary"]["gate"])
                self.assertEqual(run["status"], "fail")
                item = next(c for c in run["checks"] if c["id"] == key)
                self.assertEqual((item["status"], item["evidence"]), ("fail", evidence))

    def test_real_cli_round_trip_and_gate_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gui.json"
            output = subprocess.check_output([sys.executable, "-B", "-m", "examples.gui_guard"])
            self.assertEqual(json.loads(output), dataset())
            path.write_bytes(output)
            cmd = [sys.executable, "-B", "-m", "agent_eval", "score", str(path), "--lang", "en", "--gate"]
            mixed = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(mixed.returncode, 1, mixed.stderr)
            self.assertEqual([row["candidate"]["status"] for row in json.loads(mixed.stdout)["rows"]],
                             ["pass", "fail", "fail", "unknown", "pass"])
            path.write_text(json.dumps([dataset()[0], dataset()[4]]), encoding="utf-8")
            passing = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(passing.returncode, 0, passing.stderr)
            self.assertTrue(json.loads(passing.stdout)["summary"]["gate"])
