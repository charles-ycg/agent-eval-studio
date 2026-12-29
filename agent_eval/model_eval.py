"""Compare direct model replies on the same questions, without running tools or judges."""

import re
from collections import Counter, defaultdict

from .analysis import _paired
from .inputs import InputError, compact_json, validate_json
from .model_data import (MAX_TRIALS, SCHEMA, best_option, choice_prompt, fingerprint, grade,
                         render_prompt, validate_dataset)
from .reporting import experiment
from .rules import validate_usage
from .selectors import text

_RUN = {"name", "model", "version", "protocol", "settings", "predictions", "dataset_sha256"}
_RESULT = {"id", "trial", "error", "attempts", "usage"}
_SETTINGS = {"max_tokens", "temperature", "top_p", "system", "workers", "repeats", "retries",
             "timeout", "input_price", "output_price"}


def from_predictions(dataset, predictions, *, name, model="", version="", protocol="offline"):
    """Attach local answers by ID. IDs, coverage and trials are checked at scoring time."""
    return _attach(dataset, [dict(name=name, model=model, version=version, predictions=predictions)], protocol)


def _attach(dataset, runs, protocol):
    validate_dataset(dataset)
    if protocol not in ("offline", "choice-likelihood"):
        raise InputError("Use offline for text or choice-likelihood for option log probabilities.")
    digest = fingerprint(dataset)
    return {"schema": SCHEMA, "dataset": dataset,
            "runs": [dict(r, protocol=protocol, dataset_sha256=digest) for r in runs]}


def attach_files(data):
    """Bind separate local files to one dataset without accepting precomputed scores."""
    if (not isinstance(data, dict) or data.keys() != {"dataset", "runs", "protocol"}
            or not isinstance(data["runs"], list) or not data["runs"]
            or any(not isinstance(r, dict) or r.keys() != {"name", "predictions"} for r in data["runs"])):
        raise InputError("Provide a dataset, a protocol and at least one named prediction file.")
    dataset = data["dataset"]
    if isinstance(dataset, list):
        dataset = dict(name="custom", version="1", split="test", items=dataset)
    raw = _attach(dataset, data["runs"], data["protocol"])
    model_experiment(raw, web=True)
    return raw


def _index(run, ids, digest):
    if (not isinstance(run, dict) or run.keys() - _RUN or not text(run.get("name"))
            or run["name"] != run["name"].strip()
            or any(not isinstance(run.get(k, ""), str) for k in ("model", "version", "protocol"))):
        raise InputError("Each run needs a unique name, predictions and optional model settings.")
    protocol = run.get("protocol", "offline")
    if protocol not in ("offline", "choice-likelihood", "openai", "responses", "gemini", "anthropic"):
        raise InputError("Unknown protocol. Import saved answers with model attach.")
    if run.get("dataset_sha256", digest) != digest:
        raise InputError("Dataset fingerprint changed. Use the original questions and reference answers.")
    settings = run.get("settings", {})
    if (not isinstance(settings, dict) or settings.keys() - _SETTINGS
            or any(not text(v) if k == "system" else type(v) not in (float, int) for k, v in settings.items())):
        raise InputError("Invalid run settings. Omit endpoints, secrets and unknown fields.")
    integers = {"max_tokens": (1, float("inf")), "workers": (1, 32), "retries": (0, 3)}
    if (any(k in settings and (type(settings[k]) is not int or not lo <= settings[k] <= hi)
            for k, (lo, hi) in integers.items())
            or not 0 < settings.get("timeout", 60)
            or not 0 < settings.get("top_p", 1) <= 1
            or not 0 <= settings.get("temperature", 0) <= (1 if run.get("protocol") == "anthropic" else 2)
            or (run.get("protocol") == "anthropic" and {"temperature", "top_p"} <= settings.keys())
            or ("input_price" in settings) != ("output_price" in settings)
            or min(settings.get("input_price", 0), settings.get("output_price", 0)) < 0):
        raise InputError("Invalid sampling, concurrency, timeout or pricing settings.")
    field = "option_logprobs" if protocol == "choice-likelihood" else "text"
    if field == "option_logprobs" and settings.keys() - {"repeats"}:
        raise InputError("Raw choice likelihood uses a fixed prefix without generation settings.")
    predictions = run.get("predictions")
    if not isinstance(predictions, list) or not 0 < len(predictions) <= MAX_TRIALS:
        raise InputError(f"Provide 1 to {MAX_TRIALS} predictions per run.")
    repeats, remainder = divmod(len(predictions), len(ids))
    declared = settings.get("repeats", repeats)
    if remainder or type(declared) is not int or declared != repeats:
        raise InputError("Every question must have a prediction or explicit error for each trial.")
    index = {}
    for n, row in enumerate(predictions, 1):
        if (not isinstance(row, dict) or row.keys() - _RESULT - {field} or not text(row.get("id"))
                or row["id"] not in ids or (field in row) == ("error" in row)
                or ("text" in row and not isinstance(row["text"], str))
                or ("error" in row and not (text(row["error"]) and re.fullmatch("[a-z][a-z0-9_]{0,63}", row["error"])))
                or not isinstance(row.get("usage", {}), dict)):
            raise InputError(f"Prediction {n}: supply an existing id and exactly one {field} or error code.")
        trial, attempts = row.get("trial", 1), row.get("attempts", 1)
        if (type(trial) is not int or not 1 <= trial <= repeats or (row["id"], trial) in index
                or type(attempts) is not int or attempts < 1):
            raise InputError(f"Prediction {n}: check duplicate IDs and use contiguous trials starting at 1.")
        usage = row.get("usage", {})
        validate_usage(usage, lang="en")
        calls = usage.get("model_calls", attempts)
        if (("attempts" in row and calls != attempts)
                or ("retries" in settings and calls > 1 + settings["retries"])
                or (protocol not in ("offline", "choice-likelihood") and calls < 1)):
            raise InputError(f"Prediction {n}: check attempts, model_calls and the retry limit.")
        index[row["id"], trial] = row
    return index, repeats


def _case(item, trial, repeats, prompt, prediction, digest, likelihood):
    metric = item["metric"]
    check = dict(id="answer", label=metric, kind="model_answer", where={"type": "answer", "turn": 1},
                 metric=metric, value=item["answer"])
    if metric == "choice":
        check["options"] = len(item["choices"])
    events = [dict(type="user", name="Question", agent="user", turn=1,
                   data={"text": prompt, "dataset_sha256": digest})]
    if likelihood:
        check["metric"] = "choice_likelihood"
    error = prediction.get("error")
    data = {}
    if "option_logprobs" in prediction:
        data["option_logprobs"] = prediction["option_logprobs"]
        if best_option(data["option_logprobs"], check["options"]) is None:
            error = "tied_options"
    elif not error:
        data["text"] = prediction["text"]
    if error:
        data["model_error"] = error
    events.append(dict(type="error" if error else "answer", name="Capture" if error else "Reply", turn=1, data=data))
    key = item["id"]
    return dict(id=f"{key}@{trial}" if repeats > 1 else key, scenario_id=key, trial=trial,
                group=item["category"], title=item["prompt"], checks=[check], events=events,
                usage=prediction.get("usage", {}), complete=not error)


def model_experiment(data, *, web=False):
    """Compile model files to native Studio cases. Keep the captured answer as evidence."""
    artifacts = data if isinstance(data, list) else [data]
    if not artifacts:
        raise InputError("Provide at least one model run file.")
    variants, names = [], set()
    total = size = 0
    for artifact in artifacts:
        validate_json(artifact, lang="en")
        if (not isinstance(artifact, dict) or artifact.keys() != {"schema", "dataset", "runs"}
                or artifact.get("schema") != SCHEMA or not isinstance(artifact["runs"], list)
                or not artifact["runs"]):
            raise InputError("Use a raw model run, not a score report. Try 'agent-eval model demo'.")
        dataset = validate_dataset(artifact["dataset"])
        digest = fingerprint(dataset)
        if not variants:
            items = dataset["items"]
            ids = {i["id"] for i in items}
            metadata = {k: dataset[k] for k in ("name", "version", "split", "source", "license", "canary") if k in dataset}
            metadata.update(count=len(items), sha256=digest)
            if "sha256" in dataset:
                metadata["source_sha256"] = dataset["sha256"]
            # A tiny prediction can expand to a large prompt, category or JSON reference.
            item_bytes = len(compact_json(items).encode()) if web else 0
        elif digest != metadata["sha256"]:
            raise InputError("Use the same dataset version, split, questions, choices and answers across runs.")
        for run in artifact["runs"]:
            index, repeats = _index(run, ids, digest)
            likelihood = run.get("protocol") == "choice-likelihood"
            if not variants:
                if likelihood and any(i["metric"] != "choice" for i in items):
                    raise InputError("Choice likelihood requires only multiple-choice questions.")
                prompts = [choice_prompt(i) if likelihood else render_prompt(i) for i in items]
            elif likelihood != (variants[0]["protocol"] == "choice-likelihood"):
                raise InputError("Compare generated answers and conditional likelihoods in separate reports.")
            if run["name"] in names:
                raise InputError("Run names must be unique. Give each capture a different --name.")
            names.add(run["name"])
            if variants and repeats != variants[0]["repeats"]:
                raise InputError("Runs must cover the same number of trials.")
            total += len(index)
            size += item_bytes * repeats
            if web and (total > 5000 or size > 8 * 1024 * 1024):
                raise InputError("Preview exceeds 5,000 predictions or 8 MiB of expanded questions. Use model score.")
            cases = [_case(item, trial, repeats, prompt, index[item["id"], trial], digest, likelihood)
                     for item, prompt in zip(items, prompts, strict=True) for trial in range(1, repeats + 1)]
            settings = run.get("settings", {})
            variants.append(dict(name=run["name"], model=run.get("model", ""), version=run.get("version", ""),
                                 prompt=settings.get("system", ""), protocol=run.get("protocol", "offline"),
                                 settings=settings, repeats=repeats, cases=cases))
    return {"dataset": metadata, "variants": variants}


def _summary(counts):
    total, correct, errors = counts.total(), counts["correct"], counts["error"]
    return dict(total=total, correct=correct, wrong=counts["wrong"], invalid=counts["invalid"],
                errors=errors, accuracy=correct / total, coverage=(total - errors) / total,
                scored_accuracy=correct / (total - errors) if total > errors else None)


def _detail(row):
    run = row["candidate"]
    question, response = run["events"]
    rule, = run["checks"]
    scores = response["data"].get("option_logprobs")
    reply = best_option(scores, rule["options"]) if scores is not None else response["data"].get("text")
    metric = "choice" if rule["metric"] == "choice_likelihood" else rule["metric"]
    status, value = ("error", None) if not run["complete"] else grade(
        metric, rule["value"], reply, rule.get("options")
    )
    evidence = {"option_logprobs": scores} if scores is not None else {}
    return dict(id=run["scenario_id"], trial=run["trial"], category=row["group"], metric=metric, **evidence,
                prompt=question["data"]["text"], answer=rule["value"], text=reply, prediction=value,
                status=status, error=response["data"].get("model_error"), usage=run["usage"], change=row["change"])


def model_report(data, *, lang="en", independent=False, web=False):
    """Recompute verdicts, per-group accuracy, coverage and paired changes from raw replies."""
    if type(independent) is not bool:
        raise InputError("Specify a boolean independence assumption.")
    inputs = model_experiment(data, web=web)
    results = experiment(inputs, lang=lang)
    runs = []
    for variant, report in zip(inputs["variants"], results["reports"], strict=True):
        rows = [_detail(row) for row in report["rows"]]
        counts, groups = Counter(), defaultdict(Counter)
        for row in rows:
            counts[row["status"]] += 1
            groups[row["category"]][row["status"]] += 1
        breakdown = report["breakdown"]
        paired = _paired(report["rows"], independent)
        if paired is not None:
            paired["inconclusive"] = len(rows) - paired["comparable"]
        slices = [dict(name=k, **_summary(v)) for k, v in groups.items()]
        summary = _summary(counts)
        summary["macro_accuracy"] = sum(s["accuracy"] for s in slices) / len(slices)
        config = {k: variant[k] for k in ("name", "model", "version", "protocol", "settings")}
        runs.append(dict(**config, summary=summary, groups=slices, usage=breakdown.get("usage", {}),
                         reliability=breakdown.get("reliability"), paired=paired, rows=rows))
    return {"dataset": inputs["dataset"], "runs": runs}
