"""Run the optional, fully local Qwen3 experiment. No generated text is executed."""

import argparse
import hashlib
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import experiment

from .tasks import TASKS, final_prompt, reader_prompt, user_prompt

MODEL = "Qwen3-0.6B-4bit"
READERS = {"single": 0, "serial": 1, "parallel": 2}
ORDERS = ("ABCD", "DCBA")
MANIFEST = Path(__file__).resolve().parents[2] / "integrations/swarm/models.sha256"


def verified_files(weights, folder):
    """Give the loader exactly the nine pinned files, even in a shared cache."""
    files = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, path = line.split()
        if Path(path).parent.name != MODEL:
            continue
        name = Path(path).name
        with (weights / MODEL / name).open("rb") as source, (folder / name).open("xb") as target:
            hasher = hashlib.sha256()
            while chunk := source.read(1024 * 1024):
                hasher.update(chunk)
                target.write(chunk)
        if hasher.hexdigest() != digest:
            raise ValueError(f"Fingerprint mismatch for {name}")
        files[name] = digest
    if len(files) != 9 or "model.safetensors" not in files:
        raise ValueError("Incomplete Qwen3 fingerprint list")
    return [f"{digest}  {name}" for name, digest in files.items()]


def classifier(folder):
    os.environ["HF_HUB_OFFLINE"] = "1"
    import mlx.core as mx
    from mlx_lm import load

    model, tok = load(
        str(folder.resolve()),
        trust_remote_code=False,
        tokenizer_config={"trust_remote_code": False, "local_files_only": True},
    )
    tokens = {c: tok.encode(c, add_special_tokens=False) for c in "YNABCD"}
    if any(len(ids) != 1 for ids in tokens.values()):
        raise ValueError("Each output option must be one token")

    def predict(prompts, labels):
        inputs = []
        for prompt in prompts:
            chat = tok.apply_chat_template(
                [{"role": "user", "content": prompt}],
                add_generation_prompt=True,
                tokenize=False,
                enable_thinking=False,
            )
            inputs.append(tok.encode(chat, add_special_tokens=False))
        lengths = list(map(len, inputs))
        # Causal attention keeps right padding out of the last real token's logits.
        padded = [ids + [0] * (max(lengths) - len(ids)) for ids in inputs]
        logits = model(mx.array(padded))[mx.arange(len(inputs)), mx.array(lengths) - 1]
        logits = logits[:, mx.array([tokens[c][0] for c in labels])].astype(mx.float32)
        return list(zip(lengths, logits.tolist(), strict=True))

    env = {
        "os": platform.system(),
        "release": platform.mac_ver()[0],
        "arch": platform.machine(),
        "device": mx.device_info()["device_name"],
        "backend": str(mx.default_device()),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("mlx", "mlx-lm", "transformers", "tokenizers")},
    }
    return predict, env


def case(task, mode, order, predict):
    key, title, source, first, second, expected = task
    question = user_prompt(source, first, second)
    events = [
        {"type": "user", "agent": "User", "name": "Question", "turn": 1, "data": {"text": question}}
    ]
    readers = READERS[mode]

    def batch(prompts, labels, index, kind):
        predictions = predict(prompts, labels)
        for row, (prompt, (length, logits)) in enumerate(zip(prompts, predictions, strict=True), 1):
            if len(labels) != len(logits) or type(length) is not int or length < 1:
                raise ValueError("Unexpected prediction shape")
            choice = labels[max(range(len(labels)), key=logits.__getitem__)]
            data = {
                "batch": index,
                "row": row,
                "size": len(prompts),
                "prompt": prompt,
                "input_tokens": length,
                "labels": labels,
                "logits": logits,
                "text": choice,
            }
            reader = kind == "handoff"
            events.append(
                {
                    "type": kind,
                    "agent": f"Reader {row}" if reader else "Editor",
                    "name": "Suggest" if reader else "Decide",
                    "turn": 1,
                    "parents": [1] if reader else list(range(1, len(events) + 1)),
                    "data": data,
                }
            )

    if readers:
        batch([reader_prompt(source, s) for s in (first, second)[:readers]], "YN", 1, "handoff")
    suggestions = [e["data"]["text"] for e in events[1:]]
    batch([final_prompt(question, suggestions, order)], "ABCD", 2 if readers else 1, "answer")
    usage = {
        "input_tokens": sum(e["data"]["input_tokens"] for e in events[1:]),
        "output_tokens": len(events) - 1,
        "model_calls": len(events) - 1,
    }
    checks = [
        {
            "id": "once",
            "label": "One final answer",
            "kind": "count",
            "where": {"type": "answer"},
            "value": 1,
        },
        {
            "id": "pair",
            "label": "Both statements correct",
            "kind": "equals",
            "owner": "Editor",
            "where": {"type": "answer", "agent": "Editor"},
            "path": "data.text",
            "value": expected,
        },
    ]
    return {
        "id": key,
        "title": title,
        "group": key.split("-")[0],
        "checks": checks,
        "events": events,
        "usage": usage,
    }


def variant_name(mode, order):
    return mode if order == "ABCD" else mode + "-reversed"


def collect(weights):
    with TemporaryDirectory() as directory:
        files = verified_files(weights, Path(directory))
        predict, env = classifier(Path(directory))
        variants = []
        for order in ORDERS:
            for mode in READERS:
                cases = [case(task, mode, order, predict) for task in TASKS]
                variants.append(
                    {
                        "name": variant_name(mode, order),
                        "model": MODEL,
                        "prompt": order,
                        "version": mode,
                        "cases": cases,
                    }
                )
    data = {"variants": variants, "environment": env, "sha256": files}
    for variant in experiment(data, lang="en")["variants"]:
        print(variant["name"], variant["summary"])
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--weights", type=Path, required=True, help="Local parent of the model directory"
    )
    parser.add_argument("--output", type=Path, required=True, help="New replay file")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output already exists")
    recorded = collect(args.weights)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(recorded, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
