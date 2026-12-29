"""Direct model benchmarks. Only run calls a model, only prepare --download fetches data."""

import getpass
import json
import os
import sys
import warnings
from contextlib import nullcontext, suppress
from pathlib import Path
from tempfile import NamedTemporaryFile

from .inputs import InputError
from .likelihood import perplexity
from .model_capture import capture_model
from .model_data import load_dataset, load_demo, read_json, select_items
from .model_eval import from_predictions, model_experiment, model_report
from .models import _model_url
from .public_benchmarks import catalog, load_public
from .summary import _table


def add_parser(modes):
    parser = modes.add_parser("model", help="Evaluate models directly, without an agent")
    jobs = parser.add_subparsers(dest="job", required=True)

    def command(name, help_text):
        sub = jobs.add_parser(name, help=help_text, description=help_text)
        sub.add_argument("--output", type=Path, help="New file only (default: standard output)")
        sub.add_argument("--lang", choices=("zh", "en"), default="en")
        return sub

    command("list", "List pinned public datasets and their sources. No download.")
    command("demo", "Export two bundled local Qwen recordings, including all 12 original questions.")
    prepare = command("prepare", "Prepare studio-mini, a public dataset ID, or custom --source FILE.")
    prepare.add_argument("dataset", nargs="?", default="studio-mini")
    sources = prepare.add_mutually_exclusive_group()
    sources.add_argument("--download", action="store_true", help="Fetch the pinned public file over HTTPS")
    sources.add_argument("--source", type=Path, help="Local original, or JSON/JSONL for custom")
    prepare.add_argument("--name", help="Name for bare custom rows")
    prepare.add_argument("--version", help="Version for bare custom rows")
    prepare.add_argument("--split", help="Split for bare custom rows")
    prepare.add_argument("--category", help="Only this subject or category")
    prepare.add_argument("--seed", type=int, help="Order by SHA-256(seed:id) before slicing")
    prepare.add_argument("--offset", type=int, default=0)
    prepare.add_argument("--limit", type=int, help="Keep at most this many questions")

    run = command("run", "Send each question to EVAL_MODEL_URL. Hosted requests may incur charges.")
    run.add_argument("dataset", help="Prepared JSON or studio-mini")
    run.add_argument("--ask-key", action="store_true", help="Prompt once in a terminal instead of using EVAL_MODEL_KEY")
    run.add_argument("--limit", type=int, help="Use the first N questions before checking --max-requests")
    run.add_argument("--name", help="Unique run label, defaults to EVAL_MODEL_NAME")
    run.add_argument("--version", default="", help="Model version or weights digest")
    run.add_argument("--system", help="Optional shared instruction, saved with the answers")
    run.add_argument("--max-tokens", type=int, default=256)
    run.add_argument("--temperature", type=float)
    run.add_argument("--top-p", type=float)
    run.add_argument("--timeout", type=float, default=60)
    run.add_argument("--workers", type=int, default=1, help="Concurrent requests, 1–32")
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--retries", type=int, default=0, help="0–3 transient retries. May incur extra charges.")
    run.add_argument("--max-requests", type=int, help="Refuse the entire plan above this worst-case request count")
    run.add_argument("--input-price", type=float, help="USD per million input tokens")
    run.add_argument("--output-price", type=float, help="USD per million output tokens")

    attach = command("attach", "Attach existing predictions by question ID. No model calls.")
    attach.add_argument("dataset", help="Prepared JSON or studio-mini")
    attach.add_argument("predictions", type=Path, help="JSON array or JSONL with id and text, option_logprobs or error")
    attach.add_argument("--protocol", choices=("offline", "choice-likelihood"), default="offline")
    attach.add_argument("--name", required=True)
    attach.add_argument("--model", default="")
    attach.add_argument("--version", default="")

    score = command("score", "Recompute raw runs offline. The first run is the reference. Defaults to the demo.")
    score.add_argument("files", nargs="*", type=Path)
    view = score.add_mutually_exclusive_group()
    view.add_argument("--summary", action="store_true", help="Compact Markdown")
    view.add_argument("--export-traces", action="store_true", help="Native input for compare, analyze and serve")
    score.add_argument("--independent", action="store_true", help="Assume independent questions for exact McNemar")
    score.add_argument("--gate", action="store_true", help="Require no capture errors and the minimum accuracy")
    score.add_argument("--min-accuracy", type=float, help="Planned success fraction for --gate (default 1)")
    command("ppl", "Pool natural-log likelihoods of reference tokens. No model calls.").add_argument(
        "file", type=Path, nargs="?", help="Teacher-forced scores, default: packaged local MLX example")


def _prepare(args):
    identifiers = {"name": args.name, "version": args.version, "split": args.split}
    if args.dataset == "custom":
        if args.source is None:
            raise InputError("Use model prepare custom --source FILE.")
        data = load_dataset(args.source, **{k: v for k, v in identifiers.items() if v is not None})
        if any(v is not None and v != data[k] for k, v in identifiers.items()):
            raise InputError("Set custom dataset metadata in the file or on bare rows, not both.")
    elif any(value is not None for value in identifiers.values()):
        raise InputError("Use --name, --version and --split with custom data only.")
    elif args.dataset == "studio-mini":
        if args.download or args.source is not None:
            raise InputError("studio-mini is bundled. Omit --source and --download.")
        data = load_demo()["dataset"]
    else:
        data = load_public(args.dataset, source=args.source, download=args.download)
    return select_items(data, limit=args.limit, offset=args.offset, seed=args.seed, category=args.category)


def _ask_key():
    if sys.stdin is None or not sys.stdin.isatty():
        raise InputError("--ask-key requires an interactive terminal. For automation, inject EVAL_MODEL_KEY.")
    try:
        with warnings.catch_warnings():
            # Abort before getpass falls back to reading visible input.
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("API key (hidden): ")
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt, OSError):
        raise InputError("Could not read the API key securely. No requests sent.") from None
    if not key.strip():
        raise InputError("An API key is required with --ask-key.")
    return key


def _run(args, dataset):
    url, model = os.getenv("EVAL_MODEL_URL"), os.getenv("EVAL_MODEL_NAME")
    if not url or not model:
        raise InputError("Set EVAL_MODEL_URL and EVAL_MODEL_NAME for model run.")
    if args.limit is not None:
        dataset = select_items(dataset, limit=args.limit)
    requests = len(dataset["items"]) * args.repeats * (1 + args.retries)
    if args.max_requests is not None and (args.max_requests < 1 or requests > args.max_requests):
        raise InputError(f"Plan needs up to {requests} requests. Reduce the sample, repeats or retries.")
    options = dict(endpoint=url, model=model, protocol=os.getenv("EVAL_MODEL_PROTOCOL") or "openai",
                   max_tokens=args.max_tokens, timeout=args.timeout, temperature=args.temperature, top_p=args.top_p)
    if args.ask_key:
        _model_url(**options, api_key=None)
        key = _ask_key()
    else:
        key = os.getenv("EVAL_MODEL_KEY") or None
    return capture_model(dataset, **options, api_key=key, name=args.name, version=args.version,
                         system=args.system, workers=args.workers, repeats=args.repeats, retries=args.retries,
                         input_price=args.input_price, output_price=args.output_price)


def _summary(result, lang):
    rows = []
    for run in result["runs"]:
        s, p = run["summary"], run["paired"]
        rows.append([run["name"], f"{s['correct']}/{s['total']}", f"{s['accuracy']:.1%}", s["wrong"],
                     s["invalid"], s["errors"], f"{s['coverage']:.1%}", p["fixed"] if p else "-",
                     p["regressed"] if p else "-", p["inconclusive"] if p else "-"])
    headers = (["配置", "答对", "全量正确率", "答错", "格式无效", "请求错误", "覆盖率", "修复", "退化", "不可比"]
               if lang == "zh" else
               ["Run", "Correct", "Accuracy", "Wrong", "Invalid", "Errors", "Coverage", "Fixed", "Regressed", "Unpaired"])
    if result["runs"][0]["protocol"] == "choice-likelihood":
        headers[5] = "未判定" if lang == "zh" else "Unscored"
    return _table(headers, rows)


def _execute(args):
    if args.job == "demo":
        return load_demo(), 0
    if args.job == "list":
        return catalog(), 0
    if args.job == "prepare":
        return _prepare(args), 0
    if args.job == "ppl":
        data = read_json(args.file or Path(__file__).with_name("language_demo.json"))
        return perplexity(data, lang=args.lang), 0
    if args.job in ("attach", "run"):
        dataset = load_demo()["dataset"] if args.dataset == "studio-mini" else load_dataset(args.dataset)
        if args.job == "attach":
            raw = from_predictions(dataset, read_json(args.predictions), name=args.name,
                                   model=args.model, version=args.version, protocol=args.protocol)
            model_experiment(raw)
            return raw, 0
        raw = _run(args, dataset)
        missing = sum("error" in p for p in raw["runs"][0]["predictions"])
        if missing:
            print(f"{missing} incomplete predictions. Inspect error codes with model score.", file=sys.stderr)
        return raw, int(bool(missing))

    if args.min_accuracy is not None and (not args.gate or not 0 <= args.min_accuracy <= 1):
        raise InputError("Use --gate with --min-accuracy between 0 and 1.")
    data = [] if args.files else [load_demo()]
    for path in args.files:
        raw = read_json(path)
        if raw == []:
            raise InputError("Provide a nonempty list of model runs.")
        data.extend(raw if isinstance(raw, list) else [raw])
    if args.export_traces:
        if args.gate or args.independent:
            raise InputError("Use --gate and --independent when scoring, not with --export-traces.")
        return model_experiment(data), 0
    result = model_report(data, lang=args.lang, independent=args.independent)
    threshold = 1 if args.min_accuracy is None else args.min_accuracy
    runs = result["runs"]
    failed = any(r["summary"]["errors"] or r["summary"]["accuracy"] < threshold for r in runs[1:] or runs)
    return (_summary(result, args.lang) if args.summary else result), int(args.gate and failed)


def _owns_output(path, output, *, empty=False):
    with suppress(FileNotFoundError):
        current = path.lstat()
        return (not empty or not current.st_size) and os.path.samestat(current, os.fstat(output.fileno()))
    return False


def _write(output, result):
    if isinstance(result, str):
        output.write(result)
    else:
        json.dump(result, output, indent=2, ensure_ascii=False, allow_nan=False)
    output.write("\n")


def execute(args):
    path = args.output
    if path is not None and path.suffix.lower() == ".jsonl":
        raise InputError("Output is a single document. Use .json or .md for a summary.")
    if path is not None and (path.exists() or path.is_symlink() or not path.parent.is_dir()):
        raise InputError("Choose a new output filename in an existing directory.")
    # Reserve the destination before any billable requests, including a race with another run.
    with (path.open("x", encoding="utf-8") if path else nullcontext(sys.stdout)) as output:
        try:
            result, status = _execute(args)
        except BaseException:
            if path is not None and _owns_output(path, output, empty=True):
                with suppress(FileNotFoundError):
                    path.unlink()
            raise
        if path is None:
            _write(output, result)
            return status
        if _owns_output(path, output, empty=True):
            _write(output, result)
            output.flush()
            if _owns_output(path, output):
                return status

    # A different process removed or replaced the reservation. Keep completed calls replayable.
    message = "Output file changed." if args.lang == "en" else "输出文件已发生变化。"
    if args.job == "run":
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False,
                                prefix="model-recovery-", suffix=".json") as recovery:
            _write(recovery, result)
        name = Path(recovery.name).name
        message += (f" Run saved as {name} in the output directory." if args.lang == "en"
                    else f"采集结果已保存到同目录的 {name}。")
    raise InputError(message)
