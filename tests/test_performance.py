"""Exercise the gate with deterministic timings, independently of machine load."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from benchmarks.performance import run


class PerformanceGateTests(unittest.TestCase):
    def invoke(self, *args, timings=(100, 100), prior=b""):
        with (patch.object(run, "measure", side_effect=timings),
              patch.object(Path, "read_bytes", return_value=prior),
              patch.object(run, "workloads", return_value={"swarm": {}, "chain": {}}),
              redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
            try:
                code = run.main(args)
            except SystemExit as exc:
                code = exc.code
            return code, out.getvalue().encode(), err.getvalue()

    def test_boundary_and_single_regression(self):
        _, prior, _ = self.invoke()
        args = ("--baseline", "before.json", "--max-slowdown-pct", "10")
        self.assertEqual(self.invoke(*args, prior=prior, timings=(110, 90))[0], 0)
        code, _, err = self.invoke(*args, prior=prior, timings=(90, 111))
        self.assertEqual(code, 1)
        self.assertIn("REGRESSION", err)

    def test_invalid_comparisons(self):
        _, prior, _ = self.invoke()
        bad = json.loads(prior)
        bad["p50_ns"]["chain"] = False
        for data in (b"{", b"{}", json.dumps(bad).encode()):
            self.assertEqual(self.invoke("--baseline", "before.json", prior=data)[0], 2)
        self.assertEqual(self.invoke("--baseline", "before.json", "--max-slowdown-pct", "-1")[0], 2)
        self.assertEqual(self.invoke("--max-slowdown-pct", "10")[0], 2)
