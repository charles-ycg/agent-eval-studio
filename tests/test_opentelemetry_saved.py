import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_eval import experiment
from integrations.opentelemetry.replay import replay
from integrations.opentelemetry.run import capture, case

try:
    import opentelemetry.sdk.trace  # noqa: F401
    HAS_OTEL = True
except ImportError:
    HAS_OTEL = False

FIXTURE = Path(__file__).resolve().parents[1] / "integrations/opentelemetry/saved_review.json"


@unittest.skipUnless(HAS_OTEL, "optional OpenTelemetry SDK not installed")
class TestSavedOpenTelemetry(unittest.TestCase):
    def test_saved_variants(self):
        with patch("integrations.opentelemetry.run.capture", side_effect=AssertionError("recapture")):
            data = replay(FIXTURE)
        cases = [v["cases"][0] for v in data["variants"]]
        self.assertEqual([c["complete"] for c in cases], [True, True, False, False])
        reports = experiment(data, lang="en")["reports"]
        runs = [r["rows"][0]["candidate"] for r in reports]
        expected = ["pass", "fail", "unknown", "unknown"]
        self.assertEqual([r["checks"][0]["status"] for r in runs], expected)
        self.assertEqual([r["status"] for r in runs], expected)
        self.assertEqual(runs[1]["lineage"]["failure_evidence"], [1, 3])
        self.assertTrue(all(c["events"][-1]["data"]["text"] == "hold" for c in cases))
        self.assertTrue(all(r["checks"][-1]["status"] == "pass" for r in runs))
        results = [e for e in cases[3]["events"] if e["type"] == "result"]
        self.assertEqual([e["data"]["reader"] for e in results if "call_id" not in e["data"]], ["Reader 2"])
        self.assertEqual([(e["source"], e["target"]) for e in runs[0]["lineage"]["edges"]], [(2, 3), (1, 4), (3, 5), (4, 5)])

    def test_order_and_trace_identity(self):
        saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for variant in saved["variants"]:
            variant["spans"].reverse()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "saved.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            self.assertEqual(replay(path), replay(FIXTURE))
            edit = next(s for s in saved["variants"][0]["spans"] if s["name"] == "edit")
            edit["links"][1]["trace_id"] = 43
            path.write_text(json.dumps(saved), encoding="utf-8")
            projected = replay(path)["variants"][0]["cases"][0]
            self.assertFalse(projected["complete"])
            results = [e for e in projected["events"] if e["type"] == "result"]
            self.assertNotIn("call_id", results[1]["data"])
            self.assertIn("call_id", results[0]["data"])

    def test_capture_and_replay_share_projection(self):
        # Synthetic local spans only; do not inherit ambient sampling settings.
        with patch.dict(os.environ, {"OTEL_TRACES_SAMPLER": "always_on"}):
            captured = {"variants": [
                {"name": name, "cases": [case(asyncio.run(capture(name)))]}
                for name in ("matched", "crossed", "missing", "unresolved")
            ]}
        self.assertEqual(replay(FIXTURE), captured)

    def test_reject_fields_outside_recipe(self):
        saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
        saved["variants"][0]["spans"][0]["attributes"]["extra"] = "synthetic"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "saved.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unexpected synthetic replay fields"):
                replay(path)
