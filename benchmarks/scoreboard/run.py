"""Compare handoff checkers on the pinned interleaving traces, offline."""
import argparse
import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from agent_eval.inputs import compact_json, loads
from benchmarks.interleaving.corpus import samples
from benchmarks.interleaving.run import METHODS, report


DIGEST = "9cd8a9532ba0f886d88e1d4e3025e0090a5943f35968c6e4feb4613acfda063b"
LABELS = ("pass", "fail", "unknown")


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def corpus():
    # The generator cycles through pass, fail, unknown. Never expose that order.
    rows = sorted((digest(trace), truth, family, trace) for truth, family, trace in samples())
    if digest([row[:3] for row in rows]) != DIGEST:
        raise ValueError("Interleaving v1 fixtures or labels changed. Review the benchmark version.")
    return rows


def predictions(lines, ids):
    votes = {}
    for n, line in enumerate(lines, 1):
        try:
            row = loads(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Line {n}: invalid JSON") from exc
        if not isinstance(row, dict) or row.keys() != {"id", "verdict"}:
            raise ValueError(f"Line {n}: expected only id and verdict")
        key = row["id"]
        if not isinstance(key, str) or key not in ids or key in votes:
            raise ValueError(f"Line {n}: unknown or duplicate id")
        if row["verdict"] not in LABELS:
            raise ValueError(f"Line {n}: expected pass, fail or unknown")
        votes[key] = row["verdict"]
    if len(votes) != len(ids):
        raise ValueError(f"Received {len(votes)} of {len(ids)} predictions")
    return votes


def board(rows, methods):
    totals = Counter(truth for _, truth, _, _ in rows)
    lines = [
        f"Interleaving v1 · Corpus SHA-256 `{DIGEST}`",
        "",
        "| Method | Exact | Fail → pass | Pass → fail | Known → unknown | Unknown → pass | Unknown → fail |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    results = []
    for name, check in methods.items():
        counts = Counter()
        for _, truth, _, trace in rows:
            verdict = check(deepcopy(trace))
            if verdict not in LABELS:
                raise ValueError(f"{name} returned an invalid verdict")
            counts[truth, verdict] += 1
        exact = sum(counts[label, label] for label in LABELS)
        abstained = counts["pass", "unknown"] + counts["fail", "unknown"]
        values = [
            f"{exact}/{len(rows)}",
            f"{counts['fail', 'pass']}/{totals['fail']}",
            f"{counts['pass', 'fail']}/{totals['pass']}",
            f"{abstained}/{totals['pass'] + totals['fail']}",
            f"{counts['unknown', 'pass']}/{totals['unknown']}",
            f"{counts['unknown', 'fail']}/{totals['unknown']}",
        ]
        results.append((-exact, name, values))
    for _, name, values in sorted(results):
        lines.append(f"| {name} | " + " | ".join(values) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--export", action="store_true", help="Print unlabeled JSONL inputs")
    view.add_argument("--families", action="store_true", help="Show verdicts by fault family")
    parser.add_argument("--entry", nargs=2, metavar=("NAME", "JSONL"), action="append", default=[],
                        help="Compare a local prediction file. Repeat for multiple methods.")
    args = parser.parse_args(argv)
    if args.export and args.entry:
        parser.error("--export takes no predictions")
    try:
        rows = corpus()
        if args.export:
            for key, _, _, trace in rows:
                print(compact_json({"id": key, "trace": trace}))
            return
        methods = METHODS.copy()
        ids = {row[0] for row in rows}
        for name, path in args.entry:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,47}", name):
                raise ValueError("Use a short method name, e.g. router-v2")
            if name in METHODS or f"file/{name}" in methods:
                raise ValueError(f"Duplicate method name: {name}")
            with Path(path).open(encoding="utf-8") as source:
                votes = predictions(source, ids)
            methods[f"file/{name}"] = lambda trace, votes=votes: votes[digest(trace)]
        if args.families:
            report(methods)
        else:
            print(board(rows, methods))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
