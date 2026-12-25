"""Replay or collect Qwen3 judgments of first and last positions in two BBH tasks."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import experiment
from agent_eval.inputs import compact_json, equal, loads
from benchmarks.team_model.collect import (
    MODEL,
    ORDERS,
    READERS,
    case,
    classifier,
    variant_name,
    verified_files,
)
from benchmarks.team_model.tasks import PAIRS

from .run import CLOSE, DIGESTS, REVISION, load, reduce_brackets

STUDY = Path(__file__).with_name("study.json")
SIZE = 32


def questions(archives):
    for task in DIGESTS:
        rows = {
            f"{task}-{i:03d}": row
            for i, row in enumerate(archives[task]["examples"], 1)
            if len(row["target"].split()) >= 2
        }
        if len(rows) < SIZE:
            raise ValueError(f"Too few eligible examples in {task}")
        for i, key in enumerate(sorted(rows, key=lambda k: sha256(k.encode()).digest())[:SIZE]):
            tokens = rows[key]["input"].rsplit(":", 1)[1].split()
            target = rows[key]["target"].split()
            words = task == "word_sorting"
            if words:
                answer = sorted(tokens)
                source = "Unsorted words: "
                statement = 'After sorting alphabetically, the {} word is "{}".'
            else:
                answer = [CLOSE[t] for t in reversed(reduce_brackets(tokens))]
                source = "Bracket prefix: "
                statement = (
                    'To balance the prefix by adding only closing brackets, the {} bracket added is "{}".'
                )
            if answer != target:
                raise ValueError(f"Reference mismatch for {key}")
            label = "ABCD"[i % 4]
            claims = []
            for end, seq, truth in zip(
                ("first", "last"), (answer, answer[::-1]), PAIRS[label], strict=True
            ):
                value = seq[0]
                if truth == "N":
                    if words:
                        value = next((x for x in seq if x != value), None)
                        if value is None:
                            raise ValueError(f"No distinct distractor for {key}")
                    else:
                        closers = list(CLOSE.values())
                        value = closers[(closers.index(value) + 1) % len(closers)]
                claims.append(statement.format(end, value))
            yield key, key, source + " ".join(tokens), *claims, label


def matrix(archives, predict, files, environment):
    tasks = list(questions(archives))
    variants = []
    for order in ORDERS:
        for mode in READERS:
            cases = [case(task, mode, order, predict) for task in tasks]
            variants.append(
                {
                    "name": variant_name(mode, order),
                    "model": MODEL,
                    "prompt": order,
                    "version": mode,
                    "cases": cases,
                }
            )
    return {
        "variants": variants,
        "canary": {t: a["canary"] for t, a in archives.items()},
        "files": files,
        "environment": environment,
    }


def compress(data):
    rows = []
    for i, item in enumerate(data["variants"][0]["cases"]):
        row = {"id": item["id"], "key": item["checks"][1]["value"]}
        for variant in data["variants"]:
            calls = [e["data"] for e in variant["cases"][i]["events"][1:]]
            row[variant["name"]] = [[c["input_tokens"], c["text"], *c["logits"]] for c in calls]
        rows.append(row)
    return {
        "revision": REVISION,
        "sha256": DIGESTS,
        "model": MODEL,
        "files": data["files"],
        "environment": data["environment"],
        "traces_sha256": sha256(compact_json(data).encode()).hexdigest(),
        "rows": rows,
    }


def replay(archives, record):
    """Restore full prompts and dependency links, then check the capture fingerprint."""
    calls = iter(
        call
        for order in ORDERS
        for mode in READERS
        for row in record["rows"]
        for call in row[variant_name(mode, order)]
    )

    def predict(prompts, labels):
        batch = []
        for call in islice(calls, len(prompts)):
            scores = call[2:]
            if len(scores) != len(labels) or any(type(x) not in (float, int) for x in scores):
                raise ValueError("Invalid model scores")
            batch.append((call[0], scores))
        return batch

    data = matrix(archives, predict, record["files"], record["environment"])
    if not equal(record, compress(data)):
        raise ValueError("Replay differs from the captured questions, calls or trace fingerprint")
    return data


def table(data):
    reports = experiment(data, lang="en")["reports"]
    outcomes = [
        "| Mode | Words | Brackets | Pairs | Fixed | Regressed | Statements | Direct join |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    usage = [
        "| Mode | Readers | Right to wrong | Wrong to right | Requests | Batches | Input | Output |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant, report in zip(data["variants"], reports, strict=True):
        c = Counter()
        for row in report["rows"]:
            run = row["candidate"]
            if not run["complete"] or run["status"] not in ("pass", "fail") or run["lineage"]["issues"]:
                raise ValueError(f"Incomplete evidence for {row['id']}")
            *readers, editor = [e["data"] for e in run["events"][1:]]
            key = PAIRS[run["checks"][1]["value"]]
            answer = PAIRS[editor["text"]]
            passed = run["status"] == "pass"
            c[row["group"]] += passed
            c.update(run["usage"])
            c["batches"] += editor["batch"]
            c["correct"] += sum(a == b for a, b in zip(answer, key, strict=True))
            c["direct"] += "".join(r["text"] for r in readers) == key
            for i, reader in enumerate(readers):
                right = reader["text"] == key[i]
                c["readers"] += 1
                c["right"] += right
                c["lost"] += right and answer[i] != key[i]
                c["gained"] += not right and answer[i] == key[i]
        passed_ids = {row["id"] for row in report["rows"] if row["candidate"]["status"] == "pass"}
        if variant["version"] == "single":
            baseline = passed_ids
            fixed = regressed = "–"
        else:
            fixed, regressed = len(passed_ids - baseline), len(baseline - passed_ids)
        n = len(report["rows"])
        suggestions = (
            f"{c['right']}/{c['readers']} | {c['lost']} | {c['gained']}" if c["readers"] else "– | – | –"
        )
        direct = f"{c['direct']}/{n}" if variant["version"] == "parallel" else "–"
        outcomes.append(
            f"| {variant['name']} | {c['word_sorting']}/{SIZE} | {c['dyck_languages']}/{SIZE} | "
            f"{len(passed_ids)}/{n} | {fixed} | {regressed} | {c['correct']}/{2 * n} | {direct} |"
        )
        usage.append(
            f"| {variant['name']} | {suggestions} | {c['model_calls']} | {c['batches']} | {c['input_tokens']} | {c['output_tokens']} |"
        )
    return "\n".join(outcomes + [""] + usage)


def collect(archives, weights, output):
    with TemporaryDirectory() as directory:
        files = verified_files(weights, Path(directory))
        predict, environment = classifier(Path(directory))
        import mlx.core as mx

        # Many prompt lengths would otherwise retain large, differently sized buffers.
        previous = mx.set_cache_limit(128 * 1024**2)
        try:
            record = compress(matrix(archives, predict, files, environment))
        finally:
            mx.clear_cache()
            mx.set_cache_limit(previous)
    rows = record.pop("rows")
    with output.open("x", encoding="utf-8") as stream:
        header = json.dumps(record, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write(header[:-2] + ',\n  "rows": [\n')
        stream.write("    " + ",\n    ".join(map(compact_json, rows)) + "\n  ]\n}\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="Directory with both pinned JSON files")
    cli.add_argument("--record", type=Path, default=STUDY, help="Compact record to replay or create")
    cli.add_argument(
        "--weights", type=Path, help="Collect with verified local weights into a new --record"
    )
    cli.add_argument("--traces", type=Path, help="Write a new local Studio input containing BBH text")
    args = cli.parse_args()
    try:
        archives = load(args.directory)
        if args.weights:
            if args.record.exists():
                cli.error("Choose a new --record for collection")
            collect(archives, args.weights, args.record)
        data = replay(archives, loads(args.record.read_bytes()))
        print(table(data))
        if args.traces:
            with args.traces.open("x", encoding="utf-8") as stream:
                stream.write(compact_json(data))
    except (KeyError, IndexError, TypeError, ValueError, OSError) as error:
        cli.error(str(error))
