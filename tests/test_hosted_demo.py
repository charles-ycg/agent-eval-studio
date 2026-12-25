"""End-to-end checks for the seven offline GitHub Actions examples."""

import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval.summary import markdown
from scripts import demo


class HostedDemoTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def demo(self, name, *extra, code=0):
        output = self.root / "reports" / name
        result = subprocess.run(
            [sys.executable, demo.__file__, name, "--output", output, *extra],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, code, result.stderr)
        return output

    def test_summary_matches_scored_examples(self):
        # Pass and regression counts in CLI order, including each matrix baseline.
        expected = {
            "handoff": [(2, 2)],
            "order": [(9, 0), (4, 5), (12, 1), (13, 3)],
            "retry": [(2, 0), (2, 1), (2, 0), (3, 0)],
            "swarm": [(4, 0)] * 6 + [(6, 0), (7, 0)],
            "support": [(0, 1)],
            "demo": [(5, 2)],
            "team": [(2, 0), (3, 0), (2, 1), (2, 0), (3, 0), (3, 0)],
        }
        for name, outcomes in expected.items():
            with self.subTest(example=name):
                output = self.demo(name)
                self.assertEqual(
                    {p.name for p in output.iterdir()}, {"summary.md", "report.json"}
                )
                report = json.loads(
                    (output / "report.json").read_text(encoding="utf-8")
                )
                summary = (output / "summary.md").read_text(encoding="utf-8")
                self.assertIn(markdown(report), summary)
                self.assertNotRegex(summary.lower(), r"[<>\[\]:@]|www\.")
                stats = [r["summary"] for r in report.get("reports", [report])]
                self.assertEqual([(s["pass"], s["regressed"]) for s in stats], outcomes)
                if name == "handoff":
                    self.assertIn("2/5 passed · 2 regressed · 1 fixed", summary)
                    self.assertIn("binding (fail) #2 #4", summary)

    def test_only_built_in_names_and_no_extra_cli_flags(self):
        (self.root / "private.json").write_text("[]", encoding="utf-8")
        for args in [
            ("private.json",),
            ("handoff", "--judge"),
            ("handoff", "private.json"),
        ]:
            with self.subTest(args=args):
                self.assertFalse(self.demo(*args, code=2).exists())

    def test_summary_rejects_html_and_external_links(self):
        output = self.root / "rejected"
        for unsafe in [
            "<script>alert(1)</script>",
            "[click](//example.org)",
            "https://example.org",
            "www.example.org",
        ]:
            with (
                self.subTest(unsafe=unsafe),
                patch.object(sys, "argv", ["demo", "order", "--output", str(output)]),
                patch.object(subprocess, "check_output", side_effect=["{}", unsafe]),
                redirect_stderr(StringIO()) as error,
                self.assertRaises(SystemExit),
            ):
                demo.main()
            self.assertIn("Unexpected markup", error.getvalue())
            self.assertFalse(output.exists())

    def test_existing_directory_is_preserved(self):
        output = self.root / "reports/handoff"
        output.mkdir(parents=True)
        report = output / "report.json"
        report.write_bytes(b"keep")
        self.demo("handoff", code=2)
        self.assertEqual(report.read_bytes(), b"keep")
        self.assertFalse((output / "summary.md").exists())
