"""Opt-in, single-turn model evaluation. Replaying an artifact needs no model."""

from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from socket import EAI_AGAIN, gaierror
from sys import float_info
from time import monotonic_ns, sleep

from .inputs import InputError, validate_json
from .model_data import MAX_TRIALS, SCHEMA, fingerprint, render_prompt, validate_dataset
from .models import _model_url, chat, model_error_code
from .selectors import text

_TRANSIENT = {"timeout", "http_408", "http_429", "http_500", "http_502",
              "http_503", "http_504", "http_529"}


def _retryable(code, exc):
    if code != "network":
        return code in _TRANSIENT
    # chat hides transport details. TLS and permanent DNS failures also map to network.
    cause = exc.__context__
    return isinstance(cause, ConnectionError) or isinstance(cause, gaierror) and cause.errno == EAI_AGAIN


def capture_model(dataset, *, endpoint, model, api_key=None, protocol="openai", name=None,
                  version="", max_tokens=256, timeout=60, repeats=1, workers=1, retries=0,
                  temperature=None, top_p=None, system=None, input_price=None, output_price=None):
    """Capture one run, keeping answers and errors in item and trial order.

    Prices are USD per million tokens. The artifact includes the system prompt.
    Retries are opt-in because even a timed-out request may incur charges.
    """
    dataset = validate_dataset(dataset)
    options = dict(endpoint=endpoint, model=model, api_key=api_key, protocol=protocol,
                   timeout=timeout, max_tokens=max_tokens, temperature=temperature, top_p=top_p)
    _model_url(**options)
    if name is None:
        name = model
    if (not text(name) or name != name.strip() or not name.isprintable() or not isinstance(version, str)
            or version and (not text(version) or not version.isprintable())):
        raise InputError("Invalid model run name or version")
    if system is not None and not text(system):
        raise InputError("system must be nonempty text")
    if type(repeats) is not int or not 1 <= repeats * len(dataset["items"]) <= MAX_TRIALS:
        raise InputError(f"Use positive repeats with at most {MAX_TRIALS} predictions")
    if type(workers) is not int or not 1 <= workers <= 32:
        raise InputError("workers must be an integer from 1 to 32")
    if type(retries) is not int or not 0 <= retries <= 3:
        raise InputError("retries must be an integer from 0 to 3")
    # Each of the two token counts is bounded by 2**63 in chat().
    if (input_price is not None or output_price is not None) and any(
        type(p) not in (int, float) or not 0 <= p <= float_info.max / 2**64
        for p in (input_price, output_price)
    ):
        raise InputError("Provide both nonnegative USD prices per million tokens within numeric range")

    settings = dict(max_tokens=max_tokens, timeout=timeout, repeats=repeats, workers=workers,
                    retries=retries, temperature=temperature, top_p=top_p, system=system,
                    input_price=input_price, output_price=output_price)
    run = dict(name=name, model=model, version=version, protocol=protocol, dataset_sha256=fingerprint(dataset),
               settings={k: v for k, v in settings.items() if v is not None}, predictions=[])
    validate_json(run, lang="en")
    prompts = [(item["id"], render_prompt(item)) for item in dataset["items"]]

    def sensitive(value):
        # A single character in an answer can coincide with a local server's dummy key.
        return endpoint in value or api_key is not None and (
            f"Bearer {api_key}" in value or len(api_key) > 1 and api_key in value
        )

    if any(sensitive(value) for value in (name, model, version, system or "")):
        raise InputError("Remove endpoint and credentials from model run metadata")

    def predict(job):
        item_id, prompt, trial = job
        messages = [{"role": "user", "content": prompt}]
        if system is not None:
            messages.insert(0, {"role": "system", "content": system})
        usage = {}
        row = dict(id=item_id, trial=trial, usage=usage)
        start = monotonic_ns()
        for attempt in range(1, retries + 2):
            try:
                reply = chat(messages, **options)
            except Exception as exc:
                code = model_error_code(exc)
                if attempt <= retries and _retryable(code, exc):
                    sleep(0.5 * 2**(attempt - 1))
                    continue
                row["error"] = code
                break
            if sensitive(reply["text"]):
                row["error"] = "invalid_response"
            else:
                row["text"] = reply["text"]
            # A successful retry cannot tell us how many tokens earlier attempts used.
            if attempt == 1:
                for key in ("input_tokens", "output_tokens"):
                    if key in reply["usage"]:
                        usage[key] = reply["usage"][key]
                if input_price is not None and {"input_tokens", "output_tokens"} <= usage.keys():
                    usage["cost_usd"] = (input_price * usage["input_tokens"]
                                         + output_price * usage["output_tokens"]) / 1_000_000
            break
        row["attempts"] = attempt
        usage.update(model_calls=attempt, duration_ms=(monotonic_ns() - start) // 1_000_000)
        return row

    jobs = ((item_id, prompt, trial) for item_id, prompt in prompts for trial in range(1, repeats + 1))
    if workers == 1:
        run["predictions"] = list(map(predict, jobs))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            # Avoid queuing a large, possibly billable dataset all at once.
            while batch := list(islice(jobs, workers * 8)):
                run["predictions"].extend(pool.map(predict, batch))
    return {"schema": SCHEMA, "dataset": dataset, "runs": [run]}
