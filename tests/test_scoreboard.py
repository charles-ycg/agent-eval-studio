import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.scoreboard import run


def output(*args):
    text = StringIO()
    with redirect_stdout(text):
        run.main(args)
    return text.getvalue()


class ScoreboardTests(unittest.TestCase):
    def test_published_table_and_corpus_pin(self):
        readme = Path(run.__file__).with_name("README.md").read_text(encoding="utf-8")
        self.assertIn(output(), readme)
        self.assertIn(run.DIGEST, readme)
        rows = list(run.samples())
        rows[0] = ("fail", *rows[0][1:])
        with patch.object(run, "samples", return_value=rows), self.assertRaisesRegex(ValueError, "v1"):
            run.corpus()

    def test_export_contains_only_trace_and_content_id_without_generator_order(self):
        exported = [json.loads(line) for line in output("--export").splitlines()]
        inputs = [trace for _, _, trace in run.samples()]
        expected = {run.digest(trace): trace for trace in inputs}
        self.assertEqual(len(expected), 648)
        self.assertNotEqual(list(expected), sorted(expected))
        self.assertEqual(exported, [{"id": key, "trace": expected[key]} for key in sorted(expected)])
        for item in exported:
            self.assertEqual(item["trace"].keys(), {"events", "complete"})

    def test_multiple_entries_join_by_id_and_keep_abstentions(self):
        rows = [json.loads(line) for line in output("--export").splitlines()]
        with TemporaryDirectory() as folder:
            args = []
            for name, check in [("copy", run.METHODS["global+count"]), ("skip", lambda _: "unknown")]:
                path = Path(folder) / f"{name}.jsonl"
                with path.open("w", encoding="utf-8") as predictions:
                    for row in reversed(rows):
                        print(json.dumps({"id": row["id"], "verdict": check(row["trace"])}), file=predictions)
                args.extend(["--entry", name, str(path)])
            table = output(*args)
            self.assertIn("| file/copy | 468/648 | 12/216 | 72/216 | 0/432 | 48/216 | 48/216 |", table)
            self.assertIn("| file/skip | 216/648 | 0/216 | 0/216 | 432/432 | 0/216 | 0/216 |", table)
            families = output(*args, "--families").splitlines()
            cross = next(line for line in families if line.startswith("| fail | cross-ticket |"))
            self.assertTrue(cross.endswith("| 8/16/0 | 0/0/24 |"), cross)

    def test_rejects_incomplete_or_ambiguous_predictions(self):
        valid = '{"id":"a","verdict":"pass"}'
        for lines in ([], [valid, valid], ['{"id":"x","verdict":"pass"}'],
                      ['{"id":[],"verdict":"pass"}'], ['{"id":"a","verdict":"error"}'],
                      ['{"id":"a","verdict":"pass","expected":"pass"}'],
                      ['{"id":"a","verdict":"fail","verdict":"pass"}'], ["null"], ["{"]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                run.predictions(lines, {"a"})

    def test_rejects_method_shadowing_and_markdown_injection(self):
        for name in ("chain", "a|b"):
            with self.subTest(name=name), redirect_stderr(StringIO()) as message, self.assertRaises(SystemExit):
                output("--entry", name, "unused")
            self.assertIn("method name", message.getvalue())
