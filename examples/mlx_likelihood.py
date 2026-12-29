"""Score short raw texts with a local MLX causal model. No downloads or generation."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from agent_eval.inputs import loads
from agent_eval.likelihood import perplexity


def _fingerprint(files):
    digest = hashlib.sha256()
    for path in sorted(files):
        part = hashlib.sha256()
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                part.update(chunk)
        digest.update(f"{part.hexdigest()}  {path.name}\n".encode())
    return digest.hexdigest()


def load_local(folder):
    """Load existing MLX files offline and identify the model and tokenizer independently."""
    folder = folder.resolve()
    weights = list(folder.glob("model*.safetensors"))
    config = folder / "config.json"
    if not weights or not config.is_file() or not (folder / "tokenizer.json").is_file():
        raise ValueError("Provide a local MLX directory with weights, config.json and tokenizer.json.")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    from mlx_lm import load

    model, tokenizer, settings = load(
        str(folder), return_config=True, trust_remote_code=False,
        tokenizer_config={"trust_remote_code": False, "local_files_only": True},
    )
    limit = settings.get("max_position_embeddings")
    if type(limit) is not int or limit < 2:
        raise ValueError("Expected a causal model with a declared context length.")
    assets = ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt",
              "added_tokens.json", "special_tokens_map.json")
    tokenizer_sha = _fingerprint(folder / f for f in assets if (folder / f).is_file())
    return model, tokenizer, limit, _fingerprint([config, *weights]), tokenizer_sha


def collect(folder, raw):
    """Collect one log probability per observed token after each segment's first."""
    items = loads(raw, lang="en")
    if (not isinstance(items, list) or not items
            or any(not isinstance(row, dict) or row.keys() != {"id", "group", "text"}
                   or not all(isinstance(v, str) and v.strip() for v in row.values())
                   or any(row[k] != row[k].strip() for k in ("id", "group")) for row in items)
            or len({row["id"] for row in items}) != len(items)):
        raise ValueError("Provide a nonempty JSON array of unique id, group and text strings.")
    model, tokenizer, limit, model_sha, tokenizer_sha = load_local(folder)
    import mlx.core as mx
    import mlx.nn as nn

    limit = min(512, limit)
    segments = []
    for row in items:
        ids = tokenizer.encode(row["text"], add_special_tokens=False)
        if not 2 <= len(ids) <= limit:
            raise ValueError(f"Each segment needs 2 to {limit} tokens. No truncation is applied.")
        logits = model(mx.array([ids[:-1]])).astype(mx.float32)
        nll = nn.losses.cross_entropy(logits, mx.array([ids[1:]]), reduction="none")
        segments.append({"id": row["id"], "group": row["group"], "logprobs": (-nll[0]).tolist()})
    data = {
        "model": f"{folder.resolve().name}@sha256:{model_sha}",
        "tokenizer": "sha256:" + tokenizer_sha,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "context": (f"Independent raw segments of 2–{limit} tokens. No chat template, added special "
                    "tokens or truncation. Score tokens 2 through N given their full preceding prefix."),
        "segments": segments,
    }
    perplexity(data, lang="en")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Existing local MLX model directory")
    parser.add_argument("--corpus", type=Path, required=True, help="JSON array of id, group and text")
    args = parser.parse_args(argv)
    try:
        result = collect(args.model, args.corpus.read_bytes())
    except ImportError:
        parser.error("Use an MLX environment with mlx-lm and an accessible device.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
