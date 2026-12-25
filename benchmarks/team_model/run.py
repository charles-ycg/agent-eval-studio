"""Audit both option orders and re-score all three workflows without MLX."""

import argparse
from collections import Counter
from itertools import islice, product
from pathlib import Path

from agent_eval import experiment, lineage
from agent_eval.inputs import equal, loads

from .collect import MODEL, ORDERS, READERS, case, variant_name
from .tasks import PAIRS, TASKS

TRACES = Path(__file__).resolve().parents[2] / "agent_eval/team.json"


def audit_case(task, mode, order, recorded):
    """Rebuild routing, prompts, selected labels and usage from recorded logits and lengths."""
    events = iter(recorded["events"][1:])

    def replay(prompts, labels):
        batch = [event["data"] for event in islice(events, len(prompts))]
        for row in batch:
            logits = row["logits"]
            if not isinstance(logits, list) or any(type(v) not in (int, float) for v in logits):
                raise ValueError("Invalid score vector")
        return [(d["input_tokens"], d["logits"]) for d in batch]

    try:
        if equal(case(task, mode, order, replay), recorded):
            return
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError(f"Inconsistent evidence for {mode} / {task[0]}")


def summarize(data):
    result = experiment(data, lang="en")
    rows = []
    configs = product(ORDERS, READERS)
    for (order, mode), variant, report in zip(configs, data["variants"], result["reports"], strict=True):
        name = variant_name(mode, order)
        if (variant["name"], variant["model"], variant["prompt"], variant["version"]) != (
            name,
            MODEL,
            order,
            mode,
        ):
            raise ValueError(f"Expected {name} using {MODEL}")
        count = Counter()
        for task, recorded, scored in zip(TASKS, variant["cases"], report["rows"], strict=True):
            audit_case(task, mode, order, recorded)
            graph = lineage(scored["candidate"])
            if graph["issues"] or len(graph["edges"]) != 1 + 2 * READERS[mode]:
                raise ValueError(f"Inconsistent dependencies for {name} / {task[0]}")
            *readers, editor = [e["data"] for e in recorded["events"][1:]]
            reference = PAIRS[task[-1]]
            answer = PAIRS[editor["text"]]
            count["correct"] += sum(a == b for a, b in zip(answer, reference, strict=True))
            count["batches"] += editor["batch"]
            for i, reader in enumerate(readers):
                agreed = reader["text"] == reference[i]
                count["suggestions"] += 1
                count["valid"] += agreed
                count["overruled"] += agreed and answer[i] != reference[i]
                count["recovered"] += not agreed and answer[i] == reference[i]
        usage = report["breakdown"]["usage"]
        count.update({name: stat["total"] for name, stat in usage.items()})
        rows.append((name, report["summary"], count))
    return rows


def table(data):
    lines = [
        "| Mode | Pairs | Statements | Reader accuracy | Right to wrong | Wrong to right | Requests | Batches | Input tokens | Output tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, totals, n in summarize(data):
        notes = (
            f"{n['valid']}/{n['suggestions']} | {n['overruled']} | {n['recovered']}"
            if n["suggestions"]
            else "– | – | –"
        )
        lines.append(
            f"| {mode} | {totals['pass']}/{totals['total']} | {n['correct']}/{2 * totals['total']} | "
            f"{notes} | {n['model_calls']} | {n['batches']} | {n['input_tokens']} | {n['output_tokens']} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default=TRACES, type=Path)
    print(table(loads(parser.parse_args().input.read_bytes())))
