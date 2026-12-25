"""Measure when exact answers hide a misplaced result on two pinned BBH tasks."""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from heapq import merge
from pathlib import Path
from threading import Barrier

from agent_eval import experiment, run_cases
from agent_eval.inputs import compact_json, loads

REVISION = "9ee07bd481feebf959a6b59d61ea57bdcf30964d"
DIGESTS = {
    "word_sorting": "2a6132d2c99f00d0d2eb1113ac6b4a918bd969d863c48749210d969713db8d43",
    "dyck_languages": "3f9badedf15c2be1ce53d94fdf016299bb30ba231ef087ab9f51a7ed6d0bdc25",
}
MODES = ("single", "serial", "parallel", "parallel-positional")
SLOTS = ("left", "right")
CLOSE = {"(": ")", "[": "]", "{": "}", "<": ">"}


def load(directory):
    archives = {}
    for task, digest in DIGESTS.items():
        raw = (directory / f"{task}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"{task}.json differs from BBH revision {REVISION}")
        archives[task] = loads(raw)
    return archives


def split(text):
    tokens = text.rsplit(":", 1)[1].split()
    middle = len(tokens) // 2
    return tokens[:middle], tokens[middle:]


def scenario(task, index, example):
    key = f"{task}-{index:03d}"
    jobs = [dict(id=slot, label=f"Assign the {slot} half once", kind="count", value=1,
                 where={"type": "job", "data.slot": slot, "data.tokens": tokens})
            for slot, tokens in zip(SLOTS, split(example["input"]), strict=True)]
    checks = [
        *jobs,
        dict(id="jobs", label="Exactly two jobs", kind="count", where={"type": "job"}, value=2),
        dict(id="worker", label="Match worker and half by call ID", kind="chain", key="data.call_id",
             same_fields=["agent", "data.slot"],
             steps=[{"where": {"type": "job"}}, {"where": {"type": "result"}}]),
        dict(id="placement", label="Use each returned payload in its assigned half", kind="chain",
             key="data.call_id", same_fields=["data.slot", "data.partial"], owner="main",
             steps=[{"where": {"type": "result"}},
                    {"where": {"type": "consume"}, "expect": {"agent": "main"}}]),
        dict(id="ready", label="Consume both halves before replying", kind="before", all=True,
             where={"type": "consume"}, then={"type": "answer"}),
        dict(id="once", label="One answer", kind="count", where={"type": "answer"}, value=1),
        dict(id="exact", label="Match the published target", kind="equals", owner="main",
             where={"type": "answer", "agent": "main"}, path="data.text", value=example["target"]),
    ]
    return dict(id=key, title=key, group=task, checks=checks,
                turns=[{"text": example["input"], "task": task}])


def reduce_brackets(tokens):
    # Keep leading closers. They may match opens in the preceding half.
    stack = []
    for token in tokens:
        if stack and CLOSE.get(stack[-1]) == token:
            stack.pop()
        else:
            stack.append(token)
    return stack


def solve(session, turn, mode, pool):
    words = turn["task"] == "word_sorting"
    start = Barrier(2, timeout=5) if mode.startswith("parallel") else None

    def worker(actor, call_id, slot, tokens):
        if start:
            start.wait()
        items = sorted(tokens) if words else reduce_brackets(tokens)
        return actor, dict(call_id=call_id, slot=slot, partial={"items": items})

    def deliver(sender, receipt):
        session.emit("result", "partial", receipt, agent=sender)
        receipts[receipt["call_id"]] = receipt

    requests, pending, receipts = [], [], {}
    for call_id, (slot, tokens) in enumerate(zip(SLOTS, split(turn["text"]), strict=True), 1):
        actor = "main" if mode == "single" else slot
        requests.append(call_id)
        session.emit("job", "process", dict(call_id=call_id, slot=slot, tokens=tokens), agent=actor)
        if start:
            pending.append(pool.submit(worker, actor, call_id, slot, tokens))
        else:
            deliver(*worker(actor, call_id, slot, tokens))

    # Force a reproducible delivery order, independent of CPU scheduling.
    for future in reversed(pending):
        deliver(*future.result())

    order = receipts if mode == "parallel-positional" else requests
    halves = []
    for slot, call_id in zip(SLOTS, order, strict=True):
        receipt = receipts[call_id]
        session.emit("consume", "join", {**receipt, "slot": slot})
        halves.append(receipt["partial"]["items"])
    left, right = halves
    if words:
        return " ".join(merge(left, right))
    stack = reduce_brackets(left + right)
    if any(token not in CLOSE for token in stack):
        return "invalid prefix"
    return " ".join(CLOSE[token] for token in reversed(stack))


def dataset(archives, preview=False):
    scenarios = [scenario(task, i, row)
                 for task, archive in archives.items()
                 for i, row in enumerate(archive["examples"][:3] if preview else archive["examples"], 1)]
    variants = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for mode in MODES:
            cases = run_cases(scenarios, lambda session: lambda turn: solve(session, turn, mode, pool))
            variants.append(dict(name=mode, cases=cases))
    return dict(variants=variants, canary={task: doc["canary"] for task, doc in archives.items()})


def summary(data):
    result = experiment(data, lang="en")
    counts = {}
    for config, report in zip(result["variants"], result["reports"], strict=True):
        tasks = counts[config["name"]] = {}
        for row in report["rows"]:
            run = row["candidate"]
            checks = {check["id"]: check["status"] for check in run["checks"]}
            if not run["complete"] or "unknown" in checks.values():
                raise ValueError(f"Incomplete evidence for {config['name']} / {row['id']}")
            exact = checks["exact"] == "pass"
            misplaced = checks["placement"] == "fail"
            group = tasks.setdefault(row["group"], Counter())
            group.update(cases=1, exact=exact, misplaced=misplaced, hidden=exact and misplaced,
                         passed=run["status"] == "pass",
                         delegated=sum(e["type"] == "job" and e["agent"] != "main" for e in run["events"]))
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="Directory with both pinned JSON files")
    cli.add_argument("--preview", action="store_true", help="Export the first three cases per task for Studio")
    args = cli.parse_args()
    try:
        data = dataset(load(args.directory), args.preview)
        if args.preview:
            print(compact_json(data))
        else:
            print(json.dumps(dict(revision=REVISION, sha256=DIGESTS, results=summary(data)), indent=2))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
