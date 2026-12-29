"""Re-score two SDK runs locally. No model, network, or optional dependencies."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from agent_eval import experiment
from agent_eval.inputs import equal, loads
from benchmarks.tool_handoff.compare import RELEASES

from .protocol import encode
from .records import prepared, project

ARCHIVE = Path(__file__).with_name("evidence")
REF_SHA = "4574dfe49f57101b797974fcc90d02e400a2d6168450bb6053381c6064faa5ad"
MODELS = {"qwen06": "Qwen3-0.6B-4bit", "qwen4": "Qwen3-4B-Instruct-2507-4bit"}
SDKS = {"langgraph": "1.3.6", "crewai": "1.15.54"}
METRICS = {"agent_strict", "agent_unordered", "deep_default", "deep_exact_io",
           "deep_final", "open_final", "hand_off_exact", "deep_draft"}


def build(folder, model, source=None):
    raw = (ARCHIVE / "references.jsonl").read_bytes()
    if sha256(raw).hexdigest() != REF_SHA:
        raise ValueError("Reference file has changed")
    refs = [loads(line) for line in raw.splitlines()]
    inputs = [None] * len(refs)
    if source:
        rebuilt, inputs = prepared(source)
        if not equal(rebuilt, refs):
            raise ValueError("Reference differs from the source data")
    variants, pairs = [], []
    for sdk, version in SDKS.items():
        rows = (folder / f"{model}-{sdk}.jsonl").read_bytes().splitlines()
        cases = []
        for raw, ref, task in zip(rows, refs, inputs, strict=True):
            case, actual, target = project(loads(raw), ref, sdk, task)
            cases.append(case)
            pairs.append({"id": sdk + ":" + ref["id"], "messages": actual, "reference": target})
        variants.append({"name": sdk, "model": MODELS[model], "version": version, "cases": cases})
    return {"variants": variants}, (encode(pairs) + "\n").encode()


def compare(data, raw, external):
    if external["input_sha256"] != sha256(raw).hexdigest():
        raise ValueError("Run compare.py again on these exact pairs")
    if external["versions"] != {**RELEASES, "openevals": "0.2.6"}:
        raise ValueError("Unexpected evaluator versions")
    results = experiment(data, lang="en")
    scored = ((config["name"], row) for config, report in zip(
        results["variants"], results["reports"], strict=True) for row in report["rows"])
    details = []
    for (sdk, row), other in zip(scored, external["rows"], strict=True):
        key = sdk + ":" + row["id"]
        if (other["id"] != key or other.keys() != METRICS | {"id"}
                or any(type(other[name]) is not bool for name in METRICS)):
            raise ValueError(f"{key}: missing, misaligned or invalid verdict")
        run = row["candidate"]
        rules = {check["id"]: check for check in run["checks"]}
        draft = run["events"][3]["data"]["text"]
        answer = run["events"][-1]["data"]["text"]
        hit = rules["draft"]["status"] == "pass"
        passed = run["status"] == "pass"
        if (rules["draft"]["evidence"] != [4] or rules["final"]["evidence"] != [len(run["events"])]
                or other["deep_final"] != passed or other["open_final"] != passed
                or other["hand_off_exact"] != hit or other["deep_draft"] != hit):
            raise ValueError(f"{key}: inconsistent exact checks or event numbers")
        wrong = not hit and draft != "[invalid]"
        clean = other["agent_strict"] and other["deep_exact_io"]
        details.append({
            **other, "suite": row["group"], "draft": draft, "answer": answer,
            "expected": rules["final"]["value"], "studio_draft": hit, "studio_final": passed,
            "page_mismatch": "pages" in rules and rules["pages"]["status"] == "fail",
            "invalid_draft": draft == "[invalid]", "invalid_final": answer == "[invalid]",
            "wrong_draft": wrong, "wrong_with_clean_reads": wrong and clean,
            "repeated": wrong and draft == answer, "recovered": wrong and passed,
            "tools_and_final": clean and passed, "draft_only": wrong and clean and passed,
            "introduced": hit and not passed,
            "draft_event": rules["draft"]["evidence"][0], "final_event": rules["final"]["evidence"][0],
        })
    return details


def counts(rows):
    result = {}
    for row in rows:
        key = (row["id"].split(":")[0], row["suite"])
        tally = result.setdefault(key, Counter())
        tally["cases"] += 1
        tally.update(k for k, v in row.items() if v is True)
    return result


def write(path, data):
    with path.open("xb") as out:
        out.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, default="qwen06",
                        help="Choose the saved run or identify your local capture (default: qwen06)")
    parser.add_argument("--folder", type=Path, default=ARCHIVE, help="Captures and external scores")
    parser.add_argument("--prepared", type=Path, help="Also check every lookup against inputs.json and gold.json")
    parser.add_argument("--pairs", type=Path, help="Create input for compare.py and stop")
    parser.add_argument("--studio", type=Path, help="Create an experiment for agent-eval serve")
    parser.add_argument("--details", type=Path, help="Write all per-case verdicts in JSONL")
    args = parser.parse_args()
    if args.pairs and (args.studio or args.details):
        parser.error("Write --pairs first. Run compare.py before requesting --studio or --details.")
    try:
        if args.studio and args.details and args.studio.resolve() == args.details.resolve():
            parser.error("Choose separate files for --studio and --details.")
        for output in (args.studio, args.details, args.pairs):
            if output is None:
                continue
            if output.exists() or output.is_symlink():
                parser.error(f"Choose a new file. {output} already exists.")
            if not output.parent.is_dir():
                parser.error(f"Create the output folder first: {output.parent}")
        data, raw = build(args.folder, args.model, args.prepared)
        if args.pairs:
            write(args.pairs, raw)
            return
        other = loads((args.folder / f"{args.model}-external.json").read_bytes())
        details = compare(data, raw, other)
        if args.studio:
            write(args.studio, (encode(data) + "\n").encode())
        if args.details:
            write(args.details, "".join(encode(row) + "\n" for row in details).encode())
        print(MODELS[args.model])
        cols = ("cases", "studio_final", "invalid_draft", "wrong_draft", "recovered",
                "introduced", "tools_and_final", "draft_only")
        print("SDK | Task | " + " | ".join(cols))
        for (sdk, suite), tally in counts(details).items():
            print(" | ".join([sdk, suite, *(str(tally[k]) for k in cols)]))
        hidden = [row["id"].split(":", 1)[1] for row in details if row["draft_only"]]
        passed = sum(row["tools_and_final"] for row in details)
        print(f"draft_only: {len(hidden)} of {passed} runs passed both tool checks and both final checks "
              f"with a wrong draft ({len(set(hidden))} distinct tasks).")
        print("Studio, DeepEval and OpenEvals agreed on all explicit draft checks.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
