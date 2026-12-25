"""Run single, serial and parallel agents against one explicitly configured API."""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from time import monotonic_ns

from agent_eval import chat
from agent_eval.models import model_error_code
from benchmarks.team_model.collect import READERS
from benchmarks.team_model.tasks import TASKS, final_prompt, reader_prompt, user_prompt


SYSTEM = ("You are a classifier. Respond with exactly one uppercase letter. "
          "Never include explanations or punctuation.")


def case(task, mode, config):
    key, title, source, first, second, expected = task
    question = user_prompt(source, first, second)
    events = [
        {"type": "user", "name": "Question", "agent": "User", "turn": 1, "data": {"text": question}}
    ]
    checks = [
        {"id": "once", "label": "One final answer", "kind": "count",
         "where": {"type": "answer"}, "value": 1},
        {"id": "sender", "label": "The editor answered", "kind": "equals",
         "where": {"type": "answer"}, "path": "agent", "value": "Editor"},
        {"id": "pair", "label": "Both statements correct", "kind": "equals", "owner": "Editor",
         "where": {"type": "answer"}, "path": "data.text", "value": expected},
    ]
    group = key.partition("-")[0].strip() or "custom"
    row = {"id": key, "title": title, "group": group, "checks": checks, "events": events}

    def ask(agent, prompt, parents):
        reader = agent != "Editor"
        labels = "YN" if reader else "ABCD"
        prompt += ("\nReply with only one letter from YN. No explanation." if reader
                   else "\nOnly reply with A/B/C/D. Output exactly one character.")
        data = {"system": SYSTEM, "prompt": prompt}
        event = {"agent": agent, "turn": 1, "parents": parents, "data": data}
        try:
            reply = chat([{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": prompt}], **config)
        except (RuntimeError, ValueError, OSError) as exc:
            data["model_error"] = model_error_code(exc)
            return {**event, "type": "error", "name": "Request or response error"}
        data["usage"] = reply["usage"]
        token = reply["text"].strip()
        if len(token) != 1 or token not in labels:
            return {**event, "type": "error", "name": "Invalid label"}
        data["text"] = token
        if reader:
            return {**event, "type": "handoff", "name": "Suggest"}
        return {**event, "type": "answer", "name": "Decide"}

    def read(index):
        prompt = reader_prompt(source, (first, second)[index])
        return ask(f"Reader {index + 1}", prompt, [1])

    start = monotonic_ns()
    readers = READERS[mode]
    if readers == 1:
        events.append(read(0))
    elif readers == 2:
        # Keep statement order even when the second request finishes first.
        with ThreadPoolExecutor(max_workers=2) as pool:
            events.extend(pool.map(read, range(readers)))
    if all(e["type"] == "handoff" for e in events[1:]):
        choices = [e["data"]["text"] for e in events[1:]]
        prompt = final_prompt(question, choices, "ABCD")
        events.append(ask("Editor", prompt, list(range(1, len(events) + 1))))

    usage = {"duration_ms": (monotonic_ns() - start) // 1_000_000}
    counts = [event["data"].get("usage", {}) for event in events[1:]]
    for field in ("model_calls", "input_tokens", "output_tokens"):
        if all(field in item for item in counts):
            usage[field] = sum(item[field] for item in counts)
    row["usage"] = usage
    row["complete"] = all("usage" in event["data"] for event in events[1:])
    return row


def collect(tasks, **config):
    """Use the same tasks and endpoint in each variant, without storing the connection settings."""
    tasks = list(tasks)
    for task in tasks:
        if (not isinstance(task, (list, tuple)) or len(task) != 6
                or not all(isinstance(x, str) and x.strip() for x in task)
                or task[-1] not in ("A", "B", "C", "D")):
            raise ValueError("Expected ID, title, evidence, two statements and an A/B/C/D key.")
    if not tasks or len({task[0] for task in tasks}) != len(tasks):
        raise ValueError("Provide at least one task and use unique IDs.")
    return {"variants": [
        {"name": mode, "prompt": "ABCD", "cases": [case(task, mode, config) for task in tasks]}
        for mode in READERS
    ]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, choices=range(1, len(TASKS) + 1), default=3,
                        help="First N tasks, at most 6 requests each (default 3)")
    parser.add_argument("--max-tokens", type=int, default=256)
    args = parser.parse_args(argv)
    endpoint, model = os.getenv("EVAL_MODEL_URL"), os.getenv("EVAL_MODEL_NAME")
    if not endpoint or not model or args.max_tokens < 1:
        parser.error("Set EVAL_MODEL_URL and EVAL_MODEL_NAME and use a positive token limit.")
    result = collect(TASKS[:args.limit], endpoint=endpoint, model=model,
                     protocol=os.getenv("EVAL_MODEL_PROTOCOL") or "openai",
                     api_key=os.getenv("EVAL_MODEL_KEY") or None, max_tokens=args.max_tokens)
    print(json.dumps(result, allow_nan=False))
    errors = {e["data"]["model_error"] for v in result["variants"] for row in v["cases"]
              for e in row["events"] if "model_error" in e["data"]}
    if errors:
        print("Incomplete capture.", ", ".join(sorted(errors)), "See docs/providers.md.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
