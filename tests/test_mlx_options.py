"""Exercise raw continuation scoring without MLX, network access or model weights."""

import json
import math
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, call, patch

from agent_eval import model_report
from agent_eval.model_data import choice_prompt
from examples.mlx_options import _logprobs, collect, main, option_logprobs


def dataset():
    return {"name": "mini", "version": "1", "split": "test", "items": [
        {"id": "q", "category": "color", "metric": "choice", "prompt": "Pick a color.",
         "choices": ["North", "Red"], "answer": "B"},
    ]}


class OptionTests(unittest.TestCase):
    def test_raw_single_pass_and_replayable_artifact(self):
        data = dataset()
        prompt = choice_prompt(data["items"][0])
        self.assertTrue(prompt.endswith("Answer:"))
        model, tokenizer = MagicMock(), MagicMock()
        tokenizer.encode.side_effect = [[2, 9], [2, 9, 3], [2, 9, 4]]
        local = model, tokenizer, 3, "a" * 64, "b" * 64
        with patch("examples.mlx_options.load_local", return_value=local), \
                patch("examples.mlx_options._logprobs", return_value=[-4.5, -1.0]) as score, \
                patch.object(Path, "read_bytes", return_value=json.dumps(data).encode()), \
                redirect_stdout(StringIO()) as output:
            main(["--model", "private/models/tiny", "--dataset", "mini.json"])
        score.assert_called_once_with(model, [2, 9], 1, [3, 4])
        self.assertEqual(tokenizer.encode.call_args_list, [
            call(prompt + suffix, add_special_tokens=False, truncation=False) for suffix in ("", " A", " B")
        ])
        tokenizer.apply_chat_template.assert_not_called()
        artifact = json.loads(output.getvalue())
        run, = artifact["runs"]
        self.assertEqual(run["protocol"], "choice-likelihood")
        self.assertEqual(run["model"], "tiny")
        self.assertNotIn("private/models", output.getvalue())
        self.assertIn("a" * 64, run["version"])
        self.assertIn("b" * 64, run["version"])
        self.assertEqual(run["predictions"], [{"id": "q", "option_logprobs": [-4.5, -1.0]}])
        self.assertEqual(model_report(artifact)["runs"][0]["summary"]["correct"], 1)

    def test_multi_token_label_uses_each_preceding_position_without_length_average(self):
        tokenizer = MagicMock()
        tokenizer.encode.side_effect = [[2, 9], [2, 9, 4, 5, 6], [2, 9, 7]]
        with patch("examples.mlx_options._logprobs", side_effect=[[-1, -2, -3], [-4]]) as score:
            self.assertEqual(option_logprobs("m", tokenizer, "Q", 2, 5), [-6, -4])
        self.assertEqual(score.call_args_list, [
            call("m", [2, 9, 4, 5], 1, [4, 5, 6]), call("m", [2, 9], 1, [7]),
        ])

    def test_rejects_retokenized_prefix_empty_or_aliased_labels_and_overflow(self):
        for tokens in [[[], [7]], [[2], [3, 4]], [[2], [2]], [[2], [2, 3], [2, 3]],
                       [[2], [2, 3], [2, 4, 5]]]:
            tokenizer = MagicMock()
            tokenizer.encode.side_effect = tokens
            with self.subTest(tokens=tokens), patch("examples.mlx_options._logprobs") as score:
                with self.assertRaises(ValueError):
                    option_logprobs("m", tokenizer, "Q", 2, 2)
                score.assert_not_called()

    def test_non_choice_questions_fail_before_model_load(self):
        data = dataset()
        data["items"].append({"id": "x", "category": "a", "metric": "exact", "prompt": "x", "answer": "x"})
        with patch("examples.mlx_options.load_local") as loader, self.assertRaisesRegex(ValueError, "choice"):
            collect(Path("tiny"), data)
        loader.assert_not_called()

    def test_full_vocabulary_float32_then_gather_valid_logprobs(self):
        model, mlx = MagicMock(), MagicMock()
        modules = {"mlx": mlx, "mlx.core": mlx.core, "mlx.nn": mlx.nn}
        mlx.core.array.side_effect = lambda value: value
        mlx.core.arange.side_effect = lambda n: list(range(n))
        logits = model.return_value.__getitem__.return_value.astype.return_value
        gather = mlx.nn.log_softmax.return_value.__getitem__
        with patch.dict(sys.modules, modules):
            for n, positions in [(1, 0), (2, [0, 1])]:
                logits.shape = (n, 100)
                gather.return_value.tolist.return_value = [-4, -2]
                self.assertEqual(_logprobs(model, [9] * n, 0, [3, 4]), [-4, -2])
                model.return_value.__getitem__.return_value.astype.assert_called_with(mlx.core.float32)
                mlx.nn.log_softmax.assert_called_with(logits, axis=-1)
                gather.assert_called_with((positions, [3, 4]))
            for bad in [[0.1, -1], [math.nan, -1], [-math.inf, 0], [-2]]:
                gather.return_value.tolist.return_value = bad
                with self.assertRaises(ValueError):
                    _logprobs(model, [9, 3], 0, [3, 4])
