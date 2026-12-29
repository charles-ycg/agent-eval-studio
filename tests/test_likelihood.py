"""Offline likelihood replay and the optional local collector contract."""

import hashlib
import json
import math
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from agent_eval.inputs import InputError
from agent_eval.likelihood import perplexity
from examples.mlx_likelihood import collect

META = {"model": "m", "tokenizer": "t", "sha256": "f" * 64, "context": "independent documents"}
ONE = {"id": "1", "group": "a", "tokens": 1, "nll_nats": 2}


class LikelihoodTests(unittest.TestCase):
    def test_recorded_pretraining_sample_matches_source_and_weighted_loss(self):
        root = Path(__file__).resolve().parents[1]
        raw = (root / "examples/language_sample.json").read_bytes().replace(b"\r\n", b"\n")
        data = json.loads((root / "agent_eval/language_demo.json").read_bytes())
        self.assertEqual(data["sha256"], hashlib.sha256(raw).hexdigest())
        pairs = [(row["id"], row["group"]) for row in json.loads(raw)]
        self.assertEqual([(s["id"], s["group"]) for s in data["segments"]], pairs)
        report = perplexity(data)
        self.assertEqual([len(s["logprobs"]) for s in data["segments"]], [40, 39, 16, 16])
        self.assertAlmostEqual(report["loss_nats"], 3.03961909134, places=10)
        self.assertAlmostEqual(report["perplexity"], 20.8972817633, places=9)

    def test_weighted_nll_not_mean_of_segment_scores(self):
        data = {**META, "segments": [
            ONE, {"id": "2", "group": "b", "logprobs": [0]},
            {"id": "3", "group": "a", "logprobs": [-1, -1, -1]},
        ]}
        original = json.dumps(data)
        self.assertEqual(perplexity(data), {
            **META, "segments": 3, "tokens": 5, "nll_nats": 5, "loss_nats": 1, "perplexity": math.e,
            "groups": [
                {"name": "a", "segments": 2, "tokens": 4, "nll_nats": 5,
                 "loss_nats": 1.25, "perplexity": math.exp(1.25)},
                {"name": "b", "segments": 1, "tokens": 1, "nll_nats": 0,
                 "loss_nats": 0, "perplexity": 1},
            ],
        })
        self.assertEqual(json.dumps(data), original)

    def test_per_token_matches_summed_nats(self):
        segment = {"id": "1", "group": "a"}
        self.assertEqual(perplexity({**META, "segments": [{**segment, "logprobs": [-0.5, -1.5]}]}),
                         perplexity({**META, "segments": [{**ONE, "tokens": 2}]}))

    def test_requires_provenance_unique_segments_and_scored_positions(self):
        data = {**META, "segments": [ONE]}
        for obj in [None, [], {}, {**data, "extra": 1}, {**data, "sha256": "g" * 64},
                    {**data, "sha256": "abc"}, {**data, "model": None}, {**data, "tokenizer": " "},
                    {**data, "context": []}, {**data, "segments": None}, {**data, "segments": []},
                    {**data, "segments": [ONE, {**ONE, "group": "b"}]}]:
            with self.subTest(obj=obj), self.assertRaises(InputError):
                perplexity(obj, lang="en")

    def test_invalid_loss_or_evidence_never_drops_a_segment(self):
        bad = [None, "", {}, {**ONE, "id": 1}, {**ONE, "id": " 1"}, {**ONE, "group": []},
               {**ONE, "extra": False}, {**ONE, "logprobs": [-2]}, {"id": "1", "group": "a", "tokens": 1}]
        bad.extend({**ONE, "tokens": n} for n in (0, -1, 1.0, True, "2", None))
        bad.extend({**ONE, "nll_nats": n} for n in (-1, False, math.inf, math.nan, "1"))
        bad.extend({"id": "1", "group": "a", "logprobs": values}
                   for values in ([], None, 1, [-1, 0.1], [True], [None], ["0"], [-math.inf]))
        for row in bad:
            with self.subTest(row=row), self.assertRaises(ValueError):
                perplexity({**META, "segments": [{**ONE, "id": "other"}, row]})

    def test_overflow_in_total_or_single_group(self):
        for row in [{**ONE, "nll_nats": 800},
                    {"id": "1", "group": "a", "logprobs": [-1e308, -1e308]}]:
            with self.subTest(row=row), self.assertRaisesRegex(InputError, "numeric range"):
                perplexity({**META, "segments": [row, {**ONE, "id": "2", "group": "b"}]}, lang="en")

    def test_corpus_and_local_model_required_before_importing_mlx(self):
        sample = (Path(__file__).resolve().parents[1] / "examples/language_sample.json").read_bytes()
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "local MLX"):
                collect(Path(folder), sample)
            for raw in [b"[]", b"[{}]", json.dumps(json.loads(sample) * 2).encode()]:
                with self.assertRaises(ValueError):
                    collect(Path(folder), raw)

    def test_raw_token_shift_offline_loader_and_length_boundaries(self):
        raw = b'[{"id":"s","group":"en","text":" raw text "}]'
        mlx, loader, model, tokenizer = (MagicMock() for _ in range(4))
        modules = {"mlx": mlx, "mlx.core": mlx.core, "mlx.nn": mlx.nn, "mlx_lm": loader}
        loader.load.return_value = model, tokenizer, {"max_position_embeddings": 3}
        mlx.core.array.side_effect = lambda batch: batch
        loss = mlx.nn.losses.cross_entropy
        loss.return_value[0].__neg__.return_value.tolist.return_value = [-0.25, -1.5]
        with TemporaryDirectory() as tmp, patch.dict(sys.modules, modules), patch.dict(os.environ):
            folder = Path(tmp)
            for name in ("model.safetensors", "config.json", "tokenizer.json"):
                (folder / name).touch()
            tokenizer.encode.return_value = [7, 3, 5]
            data = collect(folder, raw)
            loader.load.assert_called_once_with(
                str(folder.resolve()), return_config=True, trust_remote_code=False,
                tokenizer_config={"trust_remote_code": False, "local_files_only": True})
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
            tokenizer.encode.assert_called_once_with(" raw text ", add_special_tokens=False)
            tokenizer.apply_chat_template.assert_not_called()
            model.assert_called_once_with([[7, 3]])
            self.assertEqual(loss.call_args.args[1], [[3, 5]])
            self.assertEqual(data["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(data["segments"], [{"id": "s", "group": "en", "logprobs": [-0.25, -1.5]}])
            for ids in ([], [7], [1, 2, 3, 4]):
                tokenizer.encode.return_value = ids
                with self.assertRaisesRegex(ValueError, "2 to 3"):
                    collect(folder, raw)
            self.assertEqual(model.call_count, 1)
