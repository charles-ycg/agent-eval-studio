"""Versioned, answer-keyed language-model tasks. No data or model I/O on import."""

import hashlib
import json
import math
import re
from pathlib import Path
from string import ascii_uppercase

from .inputs import InputError, equal, loads, validate_json
from .selectors import text

SCHEMA = "agent-eval.model.v1"
MAX_TRIALS = 100_000
_DATASET = {"name", "version", "split", "items", "source", "sha256", "canary", "license"}
_ITEM = {"id", "category", "prompt", "metric", "answer"}
_NUMBER = re.compile(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?")


def _number(value):
    if not _NUMBER.fullmatch(value):
        return None
    sign = "-" if value.startswith("-") else ""
    integer, _, fraction = value.lstrip("+-").replace(",", "").partition(".")
    integer, fraction = integer.lstrip("0") or "0", fraction.rstrip("0")
    if integer == "0" and not fraction:
        return "0"
    return sign + integer + ("." + fraction if fraction else "")


def validate_answer(metric, answer, options=None):
    if metric == "json":
        return isinstance(answer, (dict, list)) and options is None
    if not text(answer):
        return False
    if metric == "choice":
        return (type(options) is int and 2 <= options <= 26
                and len(answer) == 1 and answer in ascii_uppercase[:options])
    if options is not None:
        return False
    return metric == "exact" or (metric == "number" and _number(answer) is not None)


def grade(metric, answer, reply, options=None):
    """Return (status, normalized output). Parse only a complete, unambiguous answer."""
    value = reply.strip()
    if not value:
        return "invalid", None
    if metric == "choice":
        if not re.fullmatch("[a-zA-Z]", value) or value.upper() not in ascii_uppercase[:options]:
            return "invalid", None
        value = value.upper()
    elif metric == "number":
        if "####" in value:
            last = value.splitlines()[-1].strip()
            if value.count("####") != 1 or not last.startswith("####"):
                return "invalid", None
            value = last[4:].strip()
        value, answer = _number(value), _number(answer)
        if value is None:
            return "invalid", None
    elif metric == "json":
        try:
            value = loads(value)
        except (ValueError, RecursionError, OverflowError):
            return "invalid", None
        if not isinstance(value, (dict, list)):
            return "invalid", None
    elif metric == "exact":
        answer = answer.strip()
    else:
        raise InputError("Unsupported answer metric.")
    return ("correct" if equal(value, answer) else "wrong"), value


def validate_dataset(dataset):
    """Check the full question plan before sampling or contacting a provider."""
    validate_json(dataset, lang="en")
    if (not isinstance(dataset, dict) or dataset.keys() - _DATASET
            or not all(text(dataset.get(k)) for k in ("name", "version", "split"))
            or not isinstance(dataset.get("items"), list) or not dataset["items"]
            or any(not text(v) for k, v in dataset.items() if k != "items")
            or ("sha256" in dataset and not re.fullmatch("[0-9a-f]{64}", dataset["sha256"]))):
        raise InputError("Provide name, version, split and a nonempty items array. Check dataset metadata.")
    seen = set()
    for i, item in enumerate(dataset["items"], 1):
        if (not isinstance(item, dict)
                or item.keys() != (_ITEM | {"choices"} if item.get("metric") == "choice" else _ITEM)
                or not all(text(item[k]) for k in ("id", "category", "prompt", "metric"))
                or item["id"] != item["id"].strip() or item["id"] in seen):
            raise InputError(f"Item {i}: check the unique id, category, prompt, metric, answer and choices.")
        seen.add(item["id"])
        choices = item.get("choices")
        if item["metric"] == "choice" and (
                not isinstance(choices, list) or not all(map(text, choices))):
            raise InputError(f"Item {i}: provide a list of nonempty choices.")
        size = len(choices) if choices is not None else None
        if not validate_answer(item["metric"], item["answer"], size):
            raise InputError(f"Item {i}: check the answer for exact, choice, number or json.")
    return dataset


def render_prompt(item):
    """The only per-question content sent to a model. Never include the key."""
    if item["metric"] != "choice":
        return item["prompt"]
    instruction = ("只输出一个选项字母。" if re.search(r"[\u3400-\u9fff]", item["prompt"])
                   else "Answer with one letter only.")
    return choice_prompt(item, instruction)


def choice_prompt(item, suffix="Answer:"):
    """The raw prefix for scoring ' A', ' B', ... without a chat template."""
    choices = [f"{letter}. {v}" for letter, v in zip(ascii_uppercase, item["choices"])]
    return "\n".join([item["prompt"], *choices, suffix])


def best_option(scores, options):
    """Select the unique maximum of the complete label log probabilities (nats)."""
    if (not isinstance(scores, list) or len(scores) != options
            or any(type(v) not in (float, int) or not -1e308 <= v <= 0 for v in scores)
            or math.fsum(math.exp(v) for v in scores) > 1 + 1e-5):
        raise InputError("Check the number of options and the total probability mass of option_logprobs.")
    best = max(scores)
    return ascii_uppercase[scores.index(best)] if scores.count(best) == 1 else None


def fingerprint(dataset):
    """Comparable across file formatting and item order, sensitive to versions and keys."""
    normalized = dict(dataset, items=sorted(dataset["items"], key=lambda item: item["id"]))
    raw = json.dumps(normalized, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def load_demo():
    return loads(Path(__file__).with_name("model_demo.json").read_bytes())


def read_json(path):
    """Read one JSON value or one object per line in a .jsonl file."""
    path = Path(path)
    if path.suffix.lower() != ".jsonl":
        return loads(path.read_bytes(), lang="en")
    with path.open(encoding="utf-8-sig") as source:
        return [loads(line, lang="en") for line in source if line.strip()]


def load_dataset(path, *, name="custom", version="1", split="test"):
    """Read a versioned dataset, or wrap a local array / JSONL of individual questions."""
    data = read_json(path)
    if isinstance(data, list):
        data = dict(name=name, version=version, split=split, items=data)
    return validate_dataset(data)


def select_items(dataset, *, limit=None, offset=0, seed=None, category=None):
    """A stable, optionally shuffled slice. Preserve upstream identity and source hash."""
    validate_dataset(dataset)
    if (type(offset) is not int or offset < 0 or (limit is not None and (type(limit) is not int or limit < 1))
            or (seed is not None and type(seed) is not int)):
        raise InputError("Use a positive limit, a nonnegative offset and an integer seed.")
    items = [i for i in dataset["items"] if category is None or i["category"] == category]
    if seed is not None:
        items.sort(key=lambda i: hashlib.sha256(f"{seed}:{i['id']}".encode()).digest())
    selected = items[offset:None if limit is None else offset + limit]
    if not selected:
        raise InputError("No questions selected. Check the category and offset.")
    return dict(dataset, items=selected)
