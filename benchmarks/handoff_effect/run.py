"""Verify the repeated captures, score the contrasts and export one order to Studio."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from agent_eval import experiment
from agent_eval.inputs import compact_json, equal, loads
from benchmarks.team_model.collect import MODEL, ORDERS
from benchmarks.team_model.tasks import PAIRS, final_prompt

from .collect import CELLS, capture, controls, suggestions

STUDY = Path(__file__).with_name("study.json")
REPEAT_SHA256 = "9cb78b5bdeeb42583a6142603c3288da64a9698a972b7f5c1835644f9ffb49ec"
MODES = ("unchanged", "grid-same", "flip-1", "flip-2", "flip-both")


def read(runs=None):
    if runs:
        first, repeat = runs
        raw = first.read_bytes()
        if first.samefile(repeat) or raw != repeat.read_bytes():
            raise ValueError("Need two separate matching captures")
    else:
        raw = STUDY.read_bytes()
        if sha256(raw).hexdigest() != REPEAT_SHA256:
            raise ValueError("Bundled record differs from the second capture")
    return loads(raw)


def trace(case, order, pair, call):
    question, first, second, editor = case["events"]
    events = [question]
    for reader, value in zip((first, second), pair, strict=True):
        events.append(
            {
                **reader,
                "agent": "Experiment",
                "name": f"Deliver {reader['agent']} suggestion",
                "data": {"observed": reader["data"]["text"], "text": value},
            }
        )
    length, choice, *scores = call
    events.append(
        {
            **editor,
            "data": {
                "text": choice,
                "input_tokens": length,
                "labels": "ABCD",
                "logits": scores,
                "prompt": final_prompt(question["data"]["text"], pair, order),
            },
        }
    )
    usage = {"input_tokens": length, "output_tokens": 1, "model_calls": 1}
    return {**case, "events": events, "usage": usage}


def replay(record):
    _, cases = controls()
    calls = (row[cell] for row in record["rows"] for cell in CELLS)

    def predict(prompts, labels):
        call = next(calls, [])
        if not isinstance(call, list) or len(call) != 6:
            raise ValueError("Missing or malformed call")
        return [(call[0], call[2:])]

    if not equal(record, capture(cases, predict, record["environment"])):
        raise ValueError("Editor calls, prompts or assignments do not match the record")
    rows = iter(record["rows"])
    studies = {}
    for order in ORDERS:
        groups = {name: [] for name in MODES}
        for case in cases[order]:
            row = next(rows)
            observed = suggestions(case)
            old = case["events"][-1]["data"]
            expected = [old["input_tokens"], old["text"], *old["logits"]]
            if not all(equal(row[k], expected) for k in ("unchanged", observed)):
                raise ValueError(f"Unstable control on {order} / {case['id']}")
            a, b = observed
            u, v = observed.translate(str.maketrans("YN", "NY"))
            cells = ("unchanged", observed, u + b, a + v, u + v)
            for mode, cell in zip(MODES, cells, strict=True):
                if row[cell][0] != old["input_tokens"]:
                    raise ValueError("Unexpected prompt length")
                pair = observed if cell == "unchanged" else cell
                groups[mode].append(trace(case, order, pair, row[cell]))
        studies[order] = {
            "variants": [
                {"name": name, "model": MODEL, "prompt": order, "version": name, "cases": group}
                for name, group in groups.items()
            ]
        }
    return studies


def table(studies):
    lines = [
        "| Order | Flip | Tests | Logits changed | Answer changed | Fixed | Regressed | Changed, same verdict |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    totals = [
        "| Order | Control passed | Fixed after correction | Any answer change | Joint only, answer | Joint only, verdict | Calls | Input | Output |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for order, data in studies.items():
        reports = experiment(data, lang="en")["reports"]
        usage = Counter()
        for report in reports:
            for row in report["rows"]:
                run = row["candidate"]
                if (
                    not run["complete"]
                    or run["lineage"]["issues"]
                    or run["status"] not in ("pass", "fail")
                ):
                    raise ValueError("Incomplete editor evidence")
                usage.update(run["usage"])
        labels, verdicts, counts = [], [], {}
        eligible = repaired = 0
        for mode, report in zip(MODES[2:], reports[2:], strict=True):
            labels.append(set())
            verdicts.append(set())
            c = counts[mode] = Counter()
            for row in report["rows"]:
                control, edited = row["baseline"], row["candidate"]
                # Only one of the three flips can deliver the fully correct pair.
                target = PAIRS[control["checks"][1]["value"]]
                if (
                    control["status"] == "fail"
                    and suggestions(control) != target
                    and suggestions(edited) == target
                ):
                    eligible += 1
                    repaired += edited["status"] == "pass"
                old, new = (run["events"][-1]["data"] for run in (control, edited))
                c["tests"] += 1
                c["scores"] += old["logits"] != new["logits"]
                if old["text"] != new["text"]:
                    labels[-1].add(row["id"])
                    c["labels"] += 1
                    c[row["change"]] += 1
                    if row["change"] != "same":
                        verdicts[-1].add(row["id"])
        counts["one flip, pooled"] = counts["flip-1"] + counts["flip-2"]
        for name, c in counts.items():
            lines.append(
                f"| {order} | {name} | {c['tests']} | {c['scores']} | {c['labels']} | "
                f"{c['fixed']} | {c['regressed']} | {c['same']} |"
            )
        base = reports[0]["summary"]
        n = base["total"]
        correction = f"{repaired}/{eligible}" if eligible else "N/A"
        totals.append(
            f"| {order} | {base['pass']}/{n} | {correction} | {len(set.union(*labels))}/{n} | "
            f"{len(labels[2] - labels[0] - labels[1])}/{n} | "
            f"{len(verdicts[2] - verdicts[0] - verdicts[1])}/{n} | {usage['model_calls']} | "
            f"{usage['input_tokens']} | {usage['output_tokens']} |"
        )
    return "\n".join(lines + [""] + totals)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--runs", type=Path, nargs=2, metavar=("FIRST", "REPEAT"), help="Compare new captures"
    )
    cli.add_argument("--traces", type=Path, help="New Studio input JSON")
    cli.add_argument("--order", choices=ORDERS, default="ABCD", help="Order for --traces only")
    args = cli.parse_args()
    try:
        studies = replay(read(args.runs))
        summary = table(studies)
        if args.traces:
            args.traces.parent.mkdir(parents=True, exist_ok=True)
            with args.traces.open("x", encoding="utf-8") as stream:
                stream.write(compact_json(studies[args.order]) + "\n")
        print(summary)
    except (KeyError, IndexError, TypeError, ValueError, OSError) as error:
        cli.error(str(error))
