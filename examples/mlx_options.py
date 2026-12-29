"""Score raw answer-label continuations with a local MLX causal model."""

import argparse
import json
import math
from pathlib import Path
from string import ascii_uppercase

from agent_eval import from_predictions, load_dataset
from agent_eval.model_data import MAX_TRIALS, choice_prompt, validate_dataset
from examples.mlx_likelihood import load_local


def _logprobs(model, inputs, start, targets):
    import mlx.core as mx
    import mlx.nn as nn

    logits = model(mx.array([inputs]))[0, start:].astype(mx.float32)
    # Normalize over the full vocabulary before looking up any candidate.
    probs = nn.log_softmax(logits, axis=-1)
    positions = 0 if logits.shape[0] == 1 else mx.arange(len(targets))
    values = probs[positions, mx.array(targets)].tolist()
    if len(values) != len(targets) or any(not math.isfinite(v) or v > 0 for v in values):
        raise ValueError("Expected a finite nonpositive log probability for each target.")
    return values


def option_logprobs(model, tokenizer, prompt, count, limit):
    """Sum natural log probabilities for each space-prefixed label given the same prompt."""
    def encode(text):
        return tokenizer.encode(text, add_special_tokens=False, truncation=False)

    prefix = encode(prompt)
    suffixes = []
    for label in ascii_uppercase[:count]:
        full = encode(prompt + " " + label)
        if not prefix or full[:len(prefix)] != prefix or len(full) == len(prefix):
            raise ValueError("A label changed the prompt tokens or has no distinct continuation.")
        if len(full) > limit:
            raise ValueError("Question with label exceeds the model context. No truncation is applied.")
        suffixes.append(full[len(prefix):])
    if len(set(map(tuple, suffixes))) != count:
        raise ValueError("The tokenizer must distinguish all labels.")
    # The last prompt position predicts the first suffix token.
    start = len(prefix) - 1
    if all(len(s) == 1 for s in suffixes):
        return _logprobs(model, prefix, start, [s[0] for s in suffixes])
    return [math.fsum(_logprobs(model, prefix + s[:-1], start, s)) for s in suffixes]


def collect(folder, dataset):
    validate_dataset(dataset)
    items = dataset["items"]
    if len(items) > MAX_TRIALS or any(item["metric"] != "choice" for item in items):
        raise ValueError(f"Provide at most {MAX_TRIALS} questions, all with metric choice.")
    model, tokenizer, limit, model_sha, tokenizer_sha = load_local(folder)
    rows = []
    for item in items:
        scores = option_logprobs(model, tokenizer, choice_prompt(item), len(item["choices"]), limit)
        rows.append({"id": item["id"], "option_logprobs": scores})
    name = folder.resolve().name
    return from_predictions(dataset, rows, name=name, model=name, protocol="choice-likelihood",
                            version=f"model@sha256:{model_sha} tokenizer@sha256:{tokenizer_sha}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Existing local MLX model directory")
    parser.add_argument("--dataset", type=Path, required=True, help="Prepared choice-only dataset")
    args = parser.parse_args(argv)
    try:
        result = collect(args.model, load_dataset(args.dataset))
    except ImportError:
        parser.error("Use an MLX environment with mlx-lm and an accessible device.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
