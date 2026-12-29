import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.field import compare
from benchmarks.tool_handoff.compare import ROOT


class FieldComparisonTests(unittest.TestCase):
    def setUp(self):
        reference = json.loads((ROOT / "cases.json").read_bytes())["reference"]
        reference.insert(3, {"role": "assistant", "content": "T17"})
        self.pair = {"id": "fixture", "messages": deepcopy(reference), "reference": reference}

    def test_handoff_and_final_are_separate_and_full_messages_remain_intact(self):
        actual = self.pair["messages"]
        actual[3]["content"] = " T18 "
        actual[-1]["content"] = ""
        row, = compare.pairs(json.dumps([self.pair]))
        self.assertEqual(row[:3], ("fixture", actual, self.pair["reference"]))
        self.assertEqual(row[3:], ("T18", "T17", "", self.pair["reference"][-1]["content"]))

    def test_misaligned_or_ambiguous_comparisons_fail(self):
        for invalid in ([], self.pair, [self.pair, self.pair], [dict(self.pair, id=" ")]):
            with self.assertRaises(ValueError):
                list(compare.pairs(json.dumps(invalid)))
        messages = self.pair["messages"]
        for malformed in (
            [{"role": "user", "content": "another question"}, *messages[1:]],
            messages[:1] + messages,
            messages[:3] + messages[4:],
            messages + messages[-1:],
            messages + messages[2:3],
        ):
            with self.assertRaises(ValueError):
                list(compare.pairs(json.dumps([dict(self.pair, messages=malformed)])))

    def test_cli_never_logs_an_invalid_input(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            source.write_text('{"private-issue-body":', encoding="utf-8")
            result = subprocess.run([sys.executable, "-IB", compare.__file__, str(source)],
                                    cwd=folder, capture_output=True, timeout=30, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"Comparison failed (JSONDecodeError)", result.stderr)
        self.assertNotIn(b"private-issue-body", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
