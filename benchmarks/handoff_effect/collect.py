"""Collect one offline editor pass over all four handoffs and an unchanged control."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval.inputs import compact_json, loads
from benchmarks.team_model.collect import MODEL, ORDERS, classifier, verified_files
from benchmarks.team_model.run import TRACES, audit_case
from benchmarks.team_model.tasks import PAIRS, TASKS, final_prompt

TEAM_SHA256 = "46611223129c491ad17773922920e50f5ba8504dbb8c2c9187a3ec569360be55"
CELLS = ("unchanged", *PAIRS.values())


def controls():
    raw = TRACES.read_bytes()
    if sha256(raw).hexdigest() != TEAM_SHA256:
        raise ValueError("Expected the original team archive")
    team = loads(raw)
    cases = {v["prompt"]: v["cases"] for v in team["variants"] if v["version"] == "parallel"}
    for order in ORDERS:
        for task, case in zip(TASKS, cases[order], strict=True):
            audit_case(task, "parallel", order, case)
    return team["sha256"], cases


def suggestions(case):
    return "".join(event["data"]["text"] for event in case["events"][1:3])


def capture(cases, predict, environment):
    rows = []
    digest = sha256()
    for order in ORDERS:
        for case in cases[order]:
            question = case["events"][0]["data"]["text"]
            observed = suggestions(case)
            row = {"order": order, "id": case["id"], "observed": observed}
            for cell in CELLS:
                pair = observed if cell == "unchanged" else cell
                prompt = final_prompt(question, pair, order)
                [(length, scores)] = predict([prompt], "ABCD")
                if (
                    type(length) is not int
                    or length < 1
                    or len(scores) != 4
                    or any(type(x) not in (float, int) for x in scores)
                ):
                    raise ValueError("Invalid editor output")
                choice = "ABCD"[scores.index(max(scores))]
                row[cell] = [length, choice, *scores]
                digest.update(compact_json([order, case["id"], cell, prompt, row[cell]]).encode())
            rows.append(row)
    return {
        "team_sha256": TEAM_SHA256,
        "model": MODEL,
        "environment": environment,
        "calls_sha256": digest.hexdigest(),
        "rows": rows,
    }


def collect(weights):
    expected, cases = controls()
    with TemporaryDirectory() as directory:
        if verified_files(weights, Path(directory)) != expected:
            raise ValueError("Model differs from the original team")
        predict, env = classifier(Path(directory))
        import mlx.core as mx

        previous = mx.set_cache_limit(128 * 1024**2)
        try:
            return capture(cases, predict, env)
        finally:
            mx.clear_cache()
            mx.set_cache_limit(previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--weights", type=Path, required=True, help="Local parent of the model directory"
    )
    parser.add_argument("--output", type=Path, required=True, help="New compact record")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output already exists")
    try:
        data = collect(args.weights)
        rows = data.pop("rows")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(compact_json(data)[:-1] + ',"rows":[\n')
            stream.write(",\n".join(map(compact_json, rows)) + "\n]}\n")
    except (OSError, ValueError) as error:
        parser.error(str(error))
