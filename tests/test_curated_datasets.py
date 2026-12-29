"""Offline checks on the two source fixtures. No provider, CLI subprocess or SVG rendering."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from agent_eval.inputs import InputError
from agent_eval.model_capture import capture_model
from agent_eval.model_data import fingerprint, load_dataset, read_json, render_prompt
from agent_eval.model_eval import from_predictions, model_report

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "agent_eval" / "datasets"
TASKS = DATA / "cli-regression.json"
CREATIVE = DATA / "creative-prompts.json"

# Independent replies in ID order. Include valid alternative spellings and plausible near misses.
REPLIES = [
    ("48.0", "59", "wrong"),
    ("src/web/styles/main.css", "./src/web/styles/main.css", "wrong"),
    ('["cache", "web"]', '["web", "cache"]', "wrong"),
    ("c", "A", "wrong"),
    ("14", "14 rows", "invalid"),
    ("70|ax", "70|ac", "wrong"),
    ('{"port":8000,"debug":false,"limit":0}', '{"limit":0,"debug":0,"port":8000}', "wrong"),
    ("D", "C", "wrong"),
    ("1,700", "1000", "wrong"),
    ("R,S,P", "R, S, P", "wrong"),
    ("[0,3,10,13]", "[0,3,12,13]", "wrong"),
    ("B", "B or D", "invalid"),
]


class CuratedDatasetTests(unittest.TestCase):
    def test_versioned_content_and_stable_ids(self):
        for path, prefix, count, digest in (
            (TASKS, "cli", 12, "e702ac425148f8d62a47e7e759f2ab213bc56536cd6f27e16b81bd2d576b27ae"),
            (CREATIVE, "creative", 6, "a5600dbfb41359a1b033e8a6a01a0d5fd2e206fe91034d26c679ca634d6f48a3"),
        ):
            with self.subTest(path=path):
                data = read_json(path)
                self.assertEqual((data["name"], data["version"], data["license"]), (path.stem, "1", "MIT"))
                items = data["items"]
                self.assertEqual([r["id"] for r in items], [f"{prefix}-{n:02}" for n in range(1, count + 1)])
                self.assertEqual(len({r["prompt"].strip() for r in items}), count)
                self.assertEqual(fingerprint(data), digest, "Check the new tasks and bump their version.")

    def test_capture_and_score_without_sending_keys(self):
        data = load_dataset(TASKS)
        self.assertEqual(data["split"], "test")
        for group in ("build", "data", "runtime"):
            metrics = [r["metric"] for r in data["items"] if r["category"] == group]
            self.assertCountEqual(metrics, ["number", "exact", "json", "choice"])
        replies = [dict(text=correct, usage={}) for correct, _, _ in REPLIES]
        with patch("agent_eval.model_capture.chat", side_effect=replies) as chat:
            raw = capture_model(data, endpoint="http://localhost:8080/v1/chat/completions", model="fixture")
        for call, item in zip(chat.call_args_list, data["items"], strict=True):
            prompt = render_prompt(item)
            self.assertEqual(call.args[0], [dict(role="user", content=prompt)])
            if item["metric"] == "choice":
                choices = item["choices"]
                self.assertEqual(len({s.strip().casefold() for s in choices}), len(choices))
                self.assertEqual(prompt, render_prompt(dict(item, answer="A")))
            else:
                key = json.dumps(item["answer"]) if item["metric"] == "json" else item["answer"]
                self.assertNotIn(key, prompt)
        run, = model_report(raw)["runs"]
        self.assertEqual(run["summary"]["correct"], 12)

    def test_near_misses_and_missing_evidence(self):
        data = load_dataset(TASKS)
        misses = [dict(id=f"cli-{i:02}", text=reply) for i, (_, reply, _) in enumerate(REPLIES, 1)]
        base = from_predictions(data, misses, name="misses")
        # The guide's worked example combines one timeout with one malformed reply.
        rows = [dict(id=f"cli-{i:02}", text=reply) for i, (reply, _, _) in enumerate(REPLIES, 1)]
        rows[8] = dict(id="cli-09", error="timeout")
        rows[-1] = misses[-1]
        example = from_predictions(data, rows, name="example")
        first, second = model_report([base, example])["runs"]
        self.assertEqual([r["status"] for r in first["rows"]], [status for _, _, status in REPLIES])
        self.assertEqual(second["summary"]["accuracy"], 10 / 12)
        self.assertEqual(second["summary"]["coverage"], 11 / 12)
        self.assertEqual(second["paired"]["inconclusive"], 1)

    def test_creative_prompts_require_human_review(self):
        data = read_json(CREATIVE)
        self.assertEqual(data["review"], "human-blind")
        with self.assertRaises(InputError):
            load_dataset(CREATIVE)
        guide = (ROOT / "examples/datasets/README.md").read_text(encoding="utf-8")
        for item in data["items"]:
            with self.subTest(item=item["id"]):
                self.assertEqual(set(item), {"id", "category", "prompt", "source", "rubric"})
                self.assertTrue(item["category"].strip() and item["prompt"].strip())
                self.assertTrue(item["source"]["title"].strip())
                url = item["source"]["url"]
                parsed = urlsplit(url)
                self.assertEqual(parsed.scheme, "https")
                self.assertTrue(parsed.hostname and parsed.path)
                self.assertIn(f"]({url})", guide)
                self.assertEqual(len(item["rubric"]), 3)
                self.assertEqual(len({s.strip() for s in item["rubric"] if s.strip()}), 3)
