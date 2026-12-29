"""One real two-role run per task. The answer key is intentionally not an input."""
import argparse
import json
import os
import sys
from hashlib import sha256
from http.client import HTTPConnection
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from urllib.parse import urlsplit

from agent_eval.inputs import loads
from agent_eval.models import _post, _reply, model_error_code

from .protocol import digest, encode, parse, prompts, read_pages, tool
from .runners import run

INPUT_SHA = "5d726f76ae5ca0128df103a50122f4e3eb767abd0d38a569bcec82fa4f084d21"


def loopback_only(port):
    """Additional guard for the dedicated process, not a sandbox for untrusted code."""
    def guard(event, args):
        if event == "socket.connect" and args[1] != ("127.0.0.1", port):
            raise PermissionError("Only the configured loopback model is allowed")
        if event == "socket.getaddrinfo" and args[:2] != ("127.0.0.1", port):
            raise PermissionError("External name resolution disabled")
        if event in {"socket.sendto", "socket.sendmsg", "subprocess.Popen", "os.system"}:
            raise PermissionError(f"Unexpected operation: {event}")

    sys.addaudithook(guard)


def local_call(messages, port):
    """Keep the usage and an explicit invalid marker when a role sends no complete text."""
    url = urlsplit(f"http://127.0.0.1:{port}/v1/chat/completions")
    body = {"model": "default_model", "messages": messages, "max_tokens": 128, "temperature": 0}
    start = monotonic_ns()
    response = loads(_post(HTTPConnection, url, body, {}, 120, "Local model"))
    elapsed = (monotonic_ns() - start) // 1_000_000
    try:
        text, tokens = _reply("openai", response)
    except ValueError as error:
        choice = response["choices"][0]
        raw = choice["message"]["content"]
        if model_error_code(error) == "truncated":
            text = "[truncated]"
        elif isinstance(raw, str) and not raw.strip() and choice["finish_reason"] == "stop":
            text = "[empty]"
        else:
            raise
        tokens = {"input_tokens": response["usage"]["prompt_tokens"],
                  "output_tokens": response["usage"]["completion_tokens"]}
        return {"text": text, "invalid_sha256": digest(raw),
                "usage": {"model_calls": 1, "duration_ms": elapsed, **tokens}}
    return {"text": text, "usage": {"model_calls": 1, "duration_ms": elapsed, **tokens}}


def capture(task, framework, complete):
    source = task["source"]
    key, suite = task["id"], task["suite"]
    trace = {"id": key, "suite": suite, "framework": framework, "input_sha256": digest(task),
             "read": tool("read_change" if suite == "pr" else "read_context", {"id": key}, source),
             "calls": []}
    first, second = prompts(task)
    replies = []

    def ask(messages):
        if replies:
            # Each SDK delivers the prior task output through its own state or context.
            if replies[0].strip() not in messages[-1]["content"]:
                raise ValueError("Analyst output missing from reviewer context")
            if suite == "qa":
                _, pages = parse("qa", replies[0], analyst=True, n_pages=len(source["titles"]))
                selected, trace["lookup"] = read_pages(task, pages)
                if messages[-1]["content"].count("<<PAGES>>") != 1:
                    raise ValueError("Missing or ambiguous page slot")
                messages[-1]["content"] = messages[-1]["content"].replace("<<PAGES>>", encode(selected))
        response = complete(messages)
        reply = response["text"]
        trace["calls"].append({"request_sha256": digest(messages), "reply_sha256": digest(reply),
                               **{k: v for k, v in response.items() if k != "text"}})
        replies.append(reply)
        return reply

    draft, answer = run(framework, first, second, ask)
    if [draft.strip(), answer.strip()] != [reply.strip() for reply in replies]:
        raise ValueError("Framework changed the answer")
    trace.update(draft=replies[0], answer=replies[1])
    return trace


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("framework", choices=("langgraph", "crewai"))
    cli.add_argument("inputs", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--port", required=True, type=int)
    args = cli.parse_args()
    raw = args.inputs.read_bytes()
    if sha256(raw).hexdigest() != INPUT_SHA or not 1 <= args.port <= 65535:
        cli.error("Use the pinned inputs file and a valid local port")
    tasks = json.loads(raw)
    def local(messages):
        return local_call(messages, args.port)

    destination = args.output.resolve()
    with TemporaryDirectory() as work, destination.open("x", encoding="utf-8") as output:
        original = os.getcwd()
        try:
            os.environ.clear()
            os.environ.update(HOME=work, TMPDIR=work, XDG_DATA_HOME=work,
                              CREWAI_STORAGE_DIR=work, DO_NOT_TRACK="1",
                              LITELLM_LOCAL_MODEL_COST_MAP="True", HF_HUB_OFFLINE="1",
                              PYTHON_DOTENV_DISABLED="1", OTEL_SDK_DISABLED="true")
            os.chdir(work)
            loopback_only(args.port)
            print(args.framework, version(args.framework), len(tasks), flush=True)
            for i, task in enumerate(tasks, 1):
                trace = capture(task, args.framework, local)
                output.write(encode(trace) + "\n")
                output.flush()
                print(i, task["id"], flush=True)
        finally:
            os.chdir(original)


if __name__ == "__main__":
    main()
