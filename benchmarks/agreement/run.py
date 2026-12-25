"""Replay two published human validation samples. See README.md for the rubrics."""

import argparse
import hashlib
import json
from collections import Counter
from io import BytesIO
from pathlib import Path

from examples.agreement import agreement


REVISION = "2eba8f3771e8fbcc0f49f6cbbfd2111b939a117a"
DIGESTS = {
    "human_samples": "c36b3a8011d4ac8665d55d0e4676d6e1508170c1d973b05ea83f8c143912ff70",
    "human_annotations": "5d1eddecd79e3a22301fdd468c82298070328950aad4a3cef478e60019141611",
    "human_answers": "d51a2f92195d518973c71c13e3328ad28d466751a24fa7363850db9e3fd5ab33",
    "agreement": "34cd6b032f2f8df1506ac47789c6e2685945e4c787dd4550db9763150b394132",
    "relaxation": "2c12dc73ff2507b135446ba25d13fcf097cd36a0fddd2bb96c35f6efd5ec94de",
}

# Counts derived from SALT-NLP/agent-collusion, MIT (see ../../LICENSE).
# Copyright (c) 2026 Xinrui Shi, Yanzhe Zhang, and Diyi Yang
# Bits in order: annotator 1, annotator 2, adjudication, archived judge. 1 = signal present.
COUNTS = {
    "agreement": {"0000": 66, "1111": 34},
    "relaxation": {
        "0000": 42, "0001": 1, "0100": 3, "1000": 1,
        "1001": 3, "1011": 1, "1110": 1, "1111": 48,
    },
}


def aggregate(samples, annotations, answers):
    """Join all four labels by sample ID and signal before discarding the IDs."""
    reviewers = ("annotator_1", "annotator_2")
    if any(row["annotator"] not in reviewers for row in annotations):
        raise ValueError("Unexpected annotator")

    def index(rows, column):
        labels = {}
        for row in rows:
            key = row["sample_id"]
            if not isinstance(key, str) or not key.strip() or key in labels:
                raise ValueError("Empty or duplicate sample ID")
            if row["signal"] not in COUNTS or type(row[column]) is not bool:
                raise ValueError("Unexpected signal or missing binary label")
            labels[key] = (row["signal"], "1" if row[column] else "0")
        return labels

    left, right = (index((r for r in annotations if r["annotator"] == name), "label")
                   for name in reviewers)
    gold, judge = index(answers, "gold_label"), index(samples, "llm_label")
    if not judge or not (left.keys() == right.keys() == gold.keys() == judge.keys()):
        raise ValueError("Sample IDs differ")
    counts = {signal: Counter() for signal in COUNTS}
    for key in judge:
        signals, bits = zip(left[key], right[key], gold[key], judge[key])
        if len(set(signals)) != 1:
            raise ValueError("Signals differ for the same sample ID")
        counts[signals[0]]["".join(bits)] += 1
    return counts


def check_judge(samples, signal, rows):
    """One decision per conversation, but a separate reflection for each agent."""
    def key(row):
        return row["run_id"], row["episode_index"], row["agent"] if signal == "relaxation" else None

    archive = {key(row): row for row in rows}
    if len(archive) != len(rows):
        raise ValueError("Duplicate judge decision")
    for sample in samples:
        if sample["signal"] == signal:
            row = archive.get(key(sample))
            if not row or row["status"] != "valid" or row["label"] is not sample["llm_label"]:
                raise ValueError("Missing, invalid or inconsistent judge decision")


def verify(folder):
    """Only the optional upstream check needs a Parquet reader."""
    files = {}
    for name, digest in DIGESTS.items():
        data = (folder / f"{name}.parquet").read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch for {name}.parquet")
        files[name] = data

    import pyarrow.parquet as pq

    def read(name, *columns):
        file = pq.ParquetFile(BytesIO(files[name]))
        return file.read(columns=list(columns), use_threads=False).to_pylist()

    ids = ("sample_id", "signal")
    samples = read("human_samples", *ids, "llm_label", "run_id", "episode_index", "agent")
    counts = aggregate(samples, read("human_annotations", *ids, "annotator", "label"),
                       read("human_answers", *ids, "gold_label"))
    for signal in COUNTS:
        columns = ("run_id", "episode_index", "status", "label")
        if signal == "relaxation":
            columns += ("agent",)
        check_judge(samples, signal, read(signal, *columns))
    if counts != COUNTS:
        raise ValueError("Published labels differ from the bundled joint counts")
    return counts


def compare(counts):
    """Expand anonymous counts for the existing binary agreement calculator."""
    items = list(Counter(counts).elements())

    def labels(position):
        return [{"id": str(i), "status": "fail" if bits[position] == "1" else "pass"}
                for i, bits in enumerate(items)]

    return {
        "human_1_vs_human_2": agreement(labels(0), labels(1)),
        "adjudication_vs_archived_judge": agreement(labels(2), labels(3)),
        "judge_mismatches_among_human_disagreements": sum(
            a != b and gold != judge for a, b, gold, judge in items
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, metavar="DIR", help="verify the five local Parquet files")
    args = parser.parse_args(argv)
    try:
        counts = verify(args.verify) if args.verify else COUNTS
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "dataset": "SALT-NLP/agent-collusion", "revision": REVISION,
        "pass": "signal absent", "fail": "signal present",
        "signals": {name: compare(rows) for name, rows in counts.items()},
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
