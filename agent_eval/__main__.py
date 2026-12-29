"""CLI entry point and CI exit codes."""
import argparse
import json
import os
import sys
from pathlib import Path

from .analysis import analyze
from .examples import EXAMPLES, load_example
from .inputs import InputError, loads
from . import model_cli
from .record import record
from .reporting import candidates, compare_reports, experiment, report
from .review import review
from .value import team_value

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
    if args.command == "model":
        return ("Check the dataset, model settings and sampling limits. See agent-eval model --help."
                if en else "请检查题集、模型接口和采样参数，见 agent-eval model --help。")
    if args.command == "record":
        return ("Check EVAL_MODEL_URL, EVAL_MODEL_NAME, EVAL_MODEL_PROTOCOL and EVAL_MODEL_KEY. "
                "Use a nonempty scenario list with id, title, group, checks and text-only turns." if en else
                "请检查 EVAL_MODEL_URL、EVAL_MODEL_NAME、EVAL_MODEL_PROTOCOL、EVAL_MODEL_KEY。"
                "输入为场景数组，须提供 id、title、group、checks 以及仅含 text 的 turns。")
    if isinstance(exc, RecursionError):
        return "Reduce the nesting depth of the input JSON." if en else "请减少输入 JSON 的嵌套层数。"
    return ("Check for an empty cases array, duplicate IDs, missing traces or checks, and mismatched inputs."
            if en else "请检查用例数组是否为空、编号是否重复、轨迹或检查项是否缺失，并核对各组输入是否一致。")


def _capture_hint(code, en):
    if code in ("http_401", "http_403"):
        return "Check the API key and model permissions." if en else "请检查密钥和模型访问权限。"
    if code in ("http_404", "http_405"):
        return "Check the POST path and model ID." if en else "请核对 POST 路径和模型 ID。"
    if code == "http_429":
        return "Check rate limits and quota." if en else "请检查限流与可用额度。"
    if code.startswith("http_5"):
        return "Check the provider's service status." if en else "请检查模型服务状态。"
    if code.startswith("http_3"):
        return "Use the final URL. Redirects are disabled." if en else "请提供最终接口地址，客户端不跟随重定向。"
    if code in ("timeout", "http_408"):
        return "Request timed out. Check usage before retrying." if en else "请求超时，重发前请确认用量。"
    if code == "network":
        return "Check network access and TLS." if en else "请检查网络连接和 TLS 配置。"
    if code == "truncated":
        return "Check context and output token limits." if en else "输出被截断，请核对上下文与输出上限。"
    if code == "response_too_large":
        return "Response exceeds 1 MiB." if en else "响应超过 1 MiB。"
    if code == "invalid_response":
        return "Check the response format, final text and usage." if en else "请核对响应格式、最终文本和用量。"
    return "Check the model request and protocol." if en else "请核对模型请求和协议。"


def _analysis(dataset, args):
    result = (review if args.report else experiment)(dataset, lang=args.lang)
    configs = result["variants"]
    runs = result["reports"]
    by_name = {cfg["name"]: run for cfg, run in zip(configs, runs, strict=True)}
    old = args.baseline if args.baseline is not None else configs[0]["name"] if len(runs) > 1 else None
    new = args.candidate if args.candidate is not None else configs[-1]["name"]
    if new not in by_name or (old is not None and old not in by_name):
        if args.report:
            raise InputError("Use configuration names from the saved report or omit both selectors."
                             if args.lang == "en" else "请使用报告中的配置名，或省略两个选择参数。")
        if args.file is None:
            choices = ", ".join(by_name)
            raise InputError(f"Choose --baseline and --candidate from {choices}."
                             if args.lang == "en" else f"请从 {choices} 中选择 --baseline 和 --candidate。")
        raise InputError("Use compare --summary to find valid --baseline and --candidate names."
                         if args.lang == "en" else "请用 compare --summary 查看可用的 --baseline 和 --candidate 名称。")
    if old == new:
        raise InputError("Select two different configurations." if args.lang == "en" else "请选两个不同的配置。")
    # Both readers pair every candidate with the first variant.
    view = by_name[new] if old is None or old == configs[0]["name"] else compare_reports(by_name[old], by_name[new])
    result = analyze(view, independent=args.independent)
    if old is not None:
        result["team_value"] = team_value(view)
    return {"baseline": old, "candidate": new, **result}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes invalid values and unknown flags, including accidental secrets.
        if self.prog.startswith("agent-eval serve") or getattr(self, "serve_mode", False):
            message = "Check agent-eval serve --help. Use environment variables for model settings."
        elif self.prog.startswith("agent-eval model") or getattr(self, "model_mode", False):
            message = f"Check model options with {self.prog} --help. Use environment variables for credentials."
        super().error(message)


def main(argv=None):
    cli = _Parser(prog="agent-eval", description="Evaluate models and compare agent traces")
    argv = list(sys.argv[1:] if argv is None else argv)
    cli.model_mode = argv[:1] == ["model"]
    cli.serve_mode = argv[:1] == ["serve"]
    modes = cli.add_subparsers(dest="command", required=True)
    model_cli.add_parser(modes)
    web = modes.add_parser("serve", allow_abbrev=False, help="Open a local evaluation workbench")
    web.add_argument("file", nargs="?", type=Path, help="Open raw model runs, agent traces or an agent report (up to 2 MiB)")
    web.add_argument("--lang", choices=("zh", "en"), default="zh", help="Language of the workbench link")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--db", type=Path, help="Local SQLite history file")
    web.add_argument("--playground", action="store_true",
                     help="Allow confirmed prompts to EVAL_MODEL_URL using EVAL_MODEL_NAME. Calls may cost money.")
    capture = modes.add_parser("record", help="Run user turns against EVAL_MODEL_URL and write replay inputs")
    capture.add_argument("file", type=Path, help="JSON array of text scenarios")
    capture.add_argument("--lang", choices=("zh", "en"), default="zh")
    capture.add_argument("--max-tokens", type=int, default=256)
    capture.add_argument("--repeats", type=int, default=1)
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
            source.add_argument("--report", type=Path, metavar="FILE",
                                help="Read saved score/compare JSON verdicts without rescoring")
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
        if args.command == "model":
            return model_cli.execute(args)
        if args.command == "record":
            url, model = os.getenv("EVAL_MODEL_URL"), os.getenv("EVAL_MODEL_NAME")
            if not url or not model or args.max_tokens < 1 or args.repeats < 1:
                raise InputError("Set EVAL_MODEL_URL and EVAL_MODEL_NAME. Use positive limits."
                                 if args.lang == "en" else
                                 "请设置 EVAL_MODEL_URL 和 EVAL_MODEL_NAME，次数和输出上限应为正数。")
            rows = record(loads(args.file.read_bytes(), lang=args.lang), endpoint=url, model=model,
                          protocol=os.getenv("EVAL_MODEL_PROTOCOL") or "openai",
                          api_key=os.getenv("EVAL_MODEL_KEY") or None,
                          max_tokens=args.max_tokens, repeats=args.repeats)
            print(json.dumps(rows, ensure_ascii=False, allow_nan=False))
            failures = {row["events"][-1]["data"].get("model_error", "unknown")
                        for row in rows if not row.get("complete", True)}
            if failures:
                print("Incomplete capture." if args.lang == "en" else "采集不完整。", file=sys.stderr)
                for code in sorted(failures):
                    print(code, _capture_hint(code, args.lang == "en"), file=sys.stderr)
                return 1
            return 0
        if args.command == "serve":
            from .web import serve
            serve(args.port, args.db, path=args.file, lang=args.lang, playground=args.playground)
            return 0
        if args.command == "score" and args.example is not None and args.example not in _SCORE_EXAMPLES:
            if args.example in EXAMPLES:
                command = f"compare --example {args.example}"
                raise InputError(f"Use {command} for this multi-configuration example."
                                 if args.lang == "en" else f"这是多配置示例，请使用 {command}。")
            choices = ", ".join(_SCORE_EXAMPLES)
            raise InputError(f"Choose one of {choices} for score." if args.lang == "en" else f"score 支持 {choices}。")
        path = args.report if args.command == "analyze" and args.report else args.file
        dataset = (loads(path.read_bytes(), lang=args.lang) if path
                   else load_example(args.example or "demo", lang=args.lang))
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
            # A report repeats baseline events for every candidate. Stream the encoded output.
            json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
            print()
        return int(args.gate and not gate)
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        print(f"agent-eval: {_diagnostic(exc, args)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
