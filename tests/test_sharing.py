"""Only the fixed schema and verified counts can leave an experiment."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent_eval import experiment, load_example, report
from agent_eval.sharing import aggregate, main

PRIVATE = "DO_NOT_EXPORT_PRIVATE_SENTINEL"
BASE = {"total": 1, "pass": 1, "fail": 0, "critical": 0, "unknown": 0,
        "regressed": 0, "fixed": 0, "baseline_pass": None, "gate": True}
NEW = {**BASE, "pass": 0, "fail": 1, "regressed": 1, "baseline_pass": 1, "gate": False}


class SharingTests(unittest.TestCase):
    def test_allowlist_and_unchanged_source(self):
        source = experiment(load_example("support"))
        source[PRIVATE] = PRIVATE
        for config, run in zip(source["variants"], source["reports"]):
            config.update(name=PRIVATE, prompt=PRIVATE, model=PRIVATE, version=PRIVATE)
            run["summary"][PRIVATE] = PRIVATE
            run["breakdown"]["groups"][0]["name"] = PRIVATE
            row, = run["rows"]
            row.update(id=PRIVATE, title=PRIVATE, group=PRIVATE)
            row["candidate"]["checks"][0].update(label=PRIVATE, reason=PRIVATE, owner=PRIVATE)
            row["candidate"]["events"][0]["data"]["text"] = PRIVATE
        snapshot = deepcopy(source)
        result = aggregate(source)
        self.assertEqual(result, {"schema": "agent-eval.aggregate.v1", "runs": [BASE, NEW]})
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertEqual(snapshot, source)

    def test_single_and_paired_score_reports(self):
        pair = load_example("support")
        self.assertEqual(aggregate(report(pair["baseline"]))["runs"], [BASE])
        self.assertEqual(aggregate(report(pair))["runs"], [NEW])

    def test_reject_malformed_or_inconsistent_reports(self):
        source = experiment(load_example("support"))
        for bad in (None, {}, [], load_example("support"), {"reports": [], "variants": []},
                    {"reports": source["reports"]}, {"summary": BASE, "rows": []}):
            with self.assertRaises(ValueError):
                aggregate(bad)
        for edit in (
            lambda x: x["variants"].pop(),
            lambda x: x["variants"][0].update(summary=NEW),
            lambda x: x["reports"][0]["summary"].update(total=True),
            lambda x: x["reports"][0]["summary"].update(gate=1),
            lambda x: x["reports"][1]["summary"].update(baseline_pass=PRIVATE),
            lambda x: x["reports"][1]["summary"].update(fixed=-1),
            lambda x: x["reports"][1]["rows"][0].update(change=PRIVATE),
            lambda x: x["reports"][1]["rows"][0].update(baseline=None),
            lambda x: x["reports"][1]["rows"][0]["candidate"].update(status=PRIVATE),
        ):
            data = deepcopy(source)
            edit(data)
            with self.assertRaises(ValueError):
                aggregate(data)

    def test_cli_stdin_file_and_private_errors(self):
        def invoke(args, raw=b""):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin") as stdin:
                stdin.buffer = BytesIO(raw)
                code = main(args)
            self.assertNotIn(PRIVATE, out.getvalue() + err.getvalue())
            return code, out.getvalue(), err.getvalue()

        data = report(load_example("support"))
        data["path"] = PRIVATE
        raw = json.dumps(data).encode()
        success = invoke([], raw)
        self.assertEqual(success[0], 0)
        self.assertEqual(json.loads(success[1]), aggregate(data))
        self.assertEqual(success[2], "")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / PRIVATE
            self.assertEqual(invoke([str(path)])[:2], (2, ""))
            path.write_bytes(raw)
            self.assertEqual(invoke([str(path)]), success)
        for bad in (b"not JSON", b'{"x":1,"x":2}', b'{"n":NaN}', b'"\xff"',
                    raw.replace(b'"gate": false', b'"gate": "' + PRIVATE.encode() + b'"')):
            self.assertEqual(invoke([], bad)[:2], (2, ""))
