"""CLI entry point and CI exit codes."""
import argparse
import json
import os
import sys
from pathlib import Path

from .analysis import analyze
from .examples import EXAMPLES, load_example
from .inputs import loads
from .reporting import InputError, candidates, compare_reports, experiment, report

_SCORE_EXAMPLES = ("handoff", "demo", "support")


def _diagnostic(exc, args):
    """Do not copy paths, user-supplied identifiers or configuration values into CI logs."""
    en = args.lang == "en"
    if isinstance(exc, InputError):
        return str(exc)
    if isinstance(exc, json.JSONDecodeError):
        return (f"Invalid JSON at line {exc.lineno}, column {exc.colno}." if en
                else f"JSON 格式有误，请检查第 {exc.lineno} 行第 {exc.colno} 列。")
    if isinstance(exc, (FileNotFoundError, IsADirectoryError, PermissionError)):
        return ("Check the file path and access permissions." if en else "请检查文件路径和读写权限。")
    if args.command == "serve" and isinstance(exc, (OSError, OverflowError)):
        return ("Cannot start the workbench. Check --port and --db." if en else "无法启动工作台，请检查 --port 和 --db。")
    if isinstance(exc, OSError):
        return "Could not read or write the file." if en else "文件读写失败。"
    if isinstance(exc, UnicodeError):
        return "Use UTF-8 encoded JSON." if en else "请使用 UTF-8 编码的 JSON。"
    if isinstance(exc, RecursionError):
        return "Reduce the nesting depth of the input JSON." if en else "请减少输入 JSON 的嵌套层数。"
    return ("Check for an empty cases array, duplicate IDs, missing traces or checks, and mismatched inputs."
            if en else "请检查用例数组是否为空、编号是否重复、轨迹或检查项是否缺失，并核对各组输入是否一致。")


def _analysis(dataset, args):
    result = experiment(dataset, lang=args.lang)
    configs = result["variants"]
    runs = result["reports"]
    by_name = {cfg["name"]: run for cfg, run in zip(configs, runs, strict=True)}
    old = args.baseline if args.baseline is not None else configs[0]["name"] if len(runs) > 1 else None
    new = args.candidate if args.candidate is not None else configs[-1]["name"]
    if new not in by_name or (old is not None and old not in by_name):
        if args.file is None:
            choices = ", ".join(by_name)
            raise InputError(f"Choose --baseline and --candidate from {choices}."
                             if args.lang == "en" else f"请从 {choices} 中选择 --baseline 和 --candidate。")
        raise InputError("Use compare --summary to find valid --baseline and --candidate names."
                         if args.lang == "en" else "请用 compare --summary 查看可用的 --baseline 和 --candidate 名称。")
    if old == new:
        raise InputError("Select two different configurations." if args.lang == "en" else "请选两个不同的配置。")
    view = by_name[new] if old is None else compare_reports(by_name[old], by_name[new])
    return {"baseline": old, "candidate": new, **analyze(view, independent=args.independent)}


def main(argv=None):
    cli = argparse.ArgumentParser(prog="agent-eval", description="Replay and compare agent traces")
    modes = cli.add_subparsers(dest="command", required=True)
    web = modes.add_parser("serve", help="Open a local evaluation workbench")
    web.add_argument("file", nargs="?", type=Path, help="Open a local trace JSON input (up to 2 MiB)")
    web.add_argument("--lang", choices=("zh", "en"), default="zh", help="Language of the workbench link")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--db", type=Path, help="Local SQLite history file")
    for name, help_text in [("score", "Score traces"), ("compare", "Compare all configurations"),
                            ("analyze", "Inspect one pair, groups and roles without a remote judge")]:
        run = modes.add_parser(name, help=help_text)
        run.add_argument("--lang", choices=("zh", "en"), default="zh",
                         help="Language of local explanations, diagnostics and the handoff example")
        source = run.add_mutually_exclusive_group()
        source.add_argument("file", nargs="?", type=Path, help="Input trace JSON (defaults to the built-in demo)")
        if name == "score":
            source.add_argument("--example", metavar="{" + ",".join(_SCORE_EXAMPLES) + "}",
                                help="For multiple configurations, use compare or analyze")
        else:
            source.add_argument("--example", choices=EXAMPLES)
        if name == "analyze":
            run.add_argument("--baseline", help="Reference configuration name (default: first)")
            run.add_argument("--candidate", help="Current configuration name (default: last)")
            run.add_argument("--independent", action="store_true",
                             help="Run exact McNemar's test only if paired tasks are independent")
            continue
        run.add_argument("--summary", action="store_true",
                         help="Print a Markdown table instead of the full JSON report")
        run.add_argument("--gate", action="store_true", help="Exit 1 unless all candidate cases pass")
        run.add_argument("--judge", action="store_true",
                         help="Send title, rubric and events to EVAL_JUDGE_URL for judge checks only")
    args = cli.parse_args(argv)
    try:
        if args.command == "serve":
            from .web import serve
            serve(args.port, args.db, path=args.file, lang=args.lang)
            return 0
        if args.command == "score" and args.example is not None and args.example not in _SCORE_EXAMPLES:
            if args.example in EXAMPLES:
                command = f"compare --example {args.example}"
                raise InputError(f"Use {command} for this multi-configuration example."
                                 if args.lang == "en" else f"这是多配置示例，请使用 {command}。")
            choices = ", ".join(_SCORE_EXAMPLES)
            raise InputError(f"Choose one of {choices} for score." if args.lang == "en" else f"score 支持 {choices}。")
        dataset = loads(args.file.read_bytes()) if args.file else load_example(args.example or "demo", lang=args.lang)
        if args.command == "analyze":
            print(json.dumps(_analysis(dataset, args), indent=2, ensure_ascii=False, allow_nan=False))
            return 0
        judge = None
        if args.judge:
            from .judge import make_judge
            try:
                judge = make_judge(*(os.environ.get("EVAL_JUDGE_" + field, "")
                                     for field in ("URL", "MODEL", "KEY")))
            except ValueError:
                raise InputError("Set EVAL_JUDGE_URL (HTTPS /chat/completions), EVAL_JUDGE_MODEL and "
                                 "EVAL_JUDGE_KEY (no whitespace)." if args.lang == "en" else
                                 "请设置 EVAL_JUDGE_URL（HTTPS /chat/completions）、EVAL_JUDGE_MODEL 和 "
                                 "EVAL_JUDGE_KEY（不能含空白）。") from None
        if args.command == "compare":
            result = experiment(dataset, judge, lang=args.lang)
            gate = all(r["summary"]["gate"] for _, r in candidates(result))
        else:
            result = report(dataset, judge, lang=args.lang)
            gate = result["summary"]["gate"]
        if args.summary:
            from .summary import markdown
            print(markdown(result))
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return int(args.gate and not gate)
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(f"agent-eval: {_diagnostic(exc, args)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
