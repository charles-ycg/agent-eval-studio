"""Preview or capture a fixed question set through a local Codex CLI."""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic_ns

from agent_eval import from_predictions, load_dataset, model_report, select_items
from agent_eval.inputs import InputError, loads
from agent_eval.model_cli import _owns_output, _summary, _write
from agent_eval.model_data import MAX_TRIALS, SCHEMA, fingerprint, render_prompt

DATASET = Path(__file__).resolve().parents[1] / "agent_eval" / "datasets" / "cli-regression.json"
INSTRUCTION = "Answer the question directly. Do not use tools, files or external resources."
DISABLED = ("shell_tool", "unified_exec", "shell_snapshot", "multi_agent", "apps", "plugins",
            "hooks", "browser_use", "computer_use", "image_generation", "skill_mcp_dependency_install",
            "memories")


def _reply(events):
    """Keep only a completed final message. Never export progress, diagnostics or tool output."""
    answer, complete, usage = None, False, {}
    for line in events.splitlines():
        if complete:
            return {"error": "invalid_response"}
        try:
            event = loads(line, lang="en")
        except (ValueError, RecursionError):
            return {"error": "invalid_response"}
        kind = event.get("type") if isinstance(event, dict) else None
        if kind in ("turn.failed", "error"):
            return {"error": "cli_error"}
        if kind in ("item.started", "item.updated", "item.completed"):
            item = event.get("item")
            if not isinstance(item, dict) or not item.get("type"):
                return {"error": "invalid_response"}
            if item["type"] == "error":
                # New model IDs may have no local metadata. Do not compare a fallback configuration.
                message = item.get("message")
                if isinstance(message, str) and message.startswith("Model metadata for "):
                    return {"error": "model_metadata"}
                return {"error": "cli_error"}
            if item["type"] not in ("agent_message", "reasoning"):
                return {"error": "tool_event"}
            if (kind == "item.completed" and item["type"] == "agent_message"
                    and item.get("phase") in (None, "final_answer")):
                answer = item.get("text")
        elif kind == "turn.completed":
            complete = True
            counts = event.get("usage")
            if isinstance(counts, dict):
                for key in ("input_tokens", "output_tokens"):
                    value = counts.get(key)
                    if type(value) is int and 0 <= value < 2**63:
                        usage[key] = value
        elif kind not in ("thread.started", "turn.started"):
            return {"error": "invalid_response"}
    if not complete or not isinstance(answer, str) or not answer.strip():
        return {"error": "invalid_response"}
    return {"text": answer, "usage": usage} if usage else {"text": answer}


def _ask(cli, model, prompt, timeout):
    command = [cli, "exec", "--model", model, "--json", "--strict-config", "--ignore-user-config",
               "--ignore-rules", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
               "-c", 'approval_policy="never"', "-c", 'web_search="disabled"', "-c", "mcp_servers={}",
               "-c", "project_doc_max_bytes=0", "-c", f"developer_instructions={json.dumps(INSTRUCTION)}"]
    for feature in DISABLED:
        command.extend(["--disable", feature])
    with TemporaryDirectory() as folder:
        # Keep CLI-managed sign-in without passing the caller's other environment or working tree.
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute()
        env = dict(PATH=os.getenv("PATH", os.defpath), HOME=folder, TMPDIR=folder, CODEX_HOME=str(home))
        with subprocess.Popen([*command, "-"], cwd=folder, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                events, _ = process.communicate(prompt.encode(), timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                # A launcher may have spawned a native child. Stop both before removing the workspace.
                with suppress(ProcessLookupError):
                    if os.name == "posix":
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                if isinstance(exc, KeyboardInterrupt):
                    raise
                return {"error": "timeout"}
            return {"error": "cli_error"} if process.returncode else _reply(events)


def _capture(cli, version, models, dataset, timeout):
    raw = {"schema": SCHEMA, "dataset": dataset, "runs": []}
    interrupted = False
    for role, model in models:
        rows = []
        for item in dataset["items"]:
            if interrupted:
                rows.append(dict(id=item["id"], error="not_run"))
                continue
            start = monotonic_ns()
            try:
                reply = _ask(cli, model, render_prompt(item), timeout)
            except KeyboardInterrupt:
                interrupted = True
                reply = {"error": "interrupted"}
            except OSError:
                reply = {"error": "cli_error"}
            duration = (monotonic_ns() - start) // 1_000_000
            usage = {**reply.pop("usage", {}), "duration_ms": duration}
            rows.append(dict(id=item["id"], usage=usage, **reply))
        run, = from_predictions(dataset, rows, name=f"{role} {model}", model=model,
                                version=f"{version} / read-only / tool use rejected")["runs"]
        run["settings"] = dict(timeout=timeout, workers=1, repeats=1, system=INSTRUCTION)
        raw["runs"].append(run)
    return raw


def _execute(models, dataset, args):
    path = args.output
    if (path is None or path.suffix.lower() != ".json" or path.exists() or path.is_symlink()
            or not path.parent.is_dir()):
        raise InputError("Use --output with a new .json filename in an existing directory.")
    cli = shutil.which("codex")
    if not cli:
        raise InputError("Install Codex CLI and check PATH before using --execute.")
    cli = os.path.abspath(cli)
    with TemporaryDirectory() as folder:
        env = dict(PATH=os.getenv("PATH", os.defpath), HOME=folder)
        probe = subprocess.run([cli, "--version"], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    if probe.returncode or not re.fullmatch(rb"codex-cli [0-9]+(?:\.[0-9]+){2}[a-zA-Z0-9.+-]*", probe.stdout.strip()):
        raise InputError("Could not verify the Codex CLI version.")
    with path.open("x", encoding="utf-8") as output:
        raw = _capture(cli, probe.stdout.strip().decode(), models, dataset, args.timeout)
        if _owns_output(path, output, empty=True):
            _write(output, raw)
            output.flush()
            if _owns_output(path, output):
                return raw
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False,
                            prefix="model-recovery-", suffix=".json") as recovery:
        _write(recovery, raw)
    raise InputError(f"Output changed. Run saved as {Path(recovery.name).name} in the output directory.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("--baseline", help="Reference model ID")
    parser.add_argument("--candidate", help="New model ID. Either ID can be captured separately.")
    parser.add_argument("--dataset", type=Path, default=DATASET, help="Local JSON or JSONL question set")
    parser.add_argument("--limit", type=int, help="Use the first N questions for each model")
    parser.add_argument("--max-requests", type=int, default=64, help="Cap total CLI turns (default 64)")
    parser.add_argument("--timeout", type=float, default=120, help="Seconds per question (default 120)")
    parser.add_argument("--execute", action="store_true", help="Send prompts through the CLI. Charges may apply.")
    parser.add_argument("--output", type=Path, help="New .json file, required for --execute")
    try:
        args, extra = parser.parse_known_args(argv)
    except argparse.ArgumentError:
        parser.error("Check option values with --help. Use integers for question and request limits.")
    if extra:
        parser.error("Unknown arguments. See --help. Configure credentials in the CLI, not here.")
    models = [(role, model) for role, model in (("baseline", args.baseline), ("candidate", args.candidate))
              if model is not None]
    if not models or any(m.startswith("sk-") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", m)
                         for _, m in models):
        parser.error("Provide a model ID with --baseline, --candidate or both.")
    if args.baseline == args.candidate:
        parser.error("Choose two distinct model IDs or capture one run.")
    if not 0 < args.timeout <= 86400:
        parser.error("Use a positive timeout up to 86400 seconds.")
    try:
        dataset = select_items(load_dataset(args.dataset), limit=args.limit)
        count = len(dataset["items"])
        turns = count * len(models)
        if not turns <= args.max_requests <= MAX_TRIALS:
            parser.error(f"Plan needs {turns} CLI turns. Reduce --limit or set --max-requests up to {MAX_TRIALS}.")
        if not args.execute:
            print(f"Preview only. {count} questions × {len(models)} models = {turns} CLI turns. "
                  "No requests sent.\n" + ", ".join(f"{role}={model}" for role, model in models))
            print(f"Dataset SHA-256 {fingerprint(dataset)}\n"
                  "Use --execute --output FILE.json to send prompts. Charges may apply.")
            return 0
        raw = _execute(models, dataset, args)
        report = model_report(raw)
        print(_summary(report, "en"))
        return int(any(run["summary"]["errors"] for run in report["runs"]))
    except InputError as exc:
        parser.error(str(exc))
    except (ValueError, OSError, RecursionError, subprocess.TimeoutExpired):
        parser.error("Check the dataset, CLI installation and output path.")


if __name__ == "__main__":
    raise SystemExit(main())
