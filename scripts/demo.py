"""Replay a built-in example and export a GitHub job summary and scored report."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAIRS = ("handoff", "support", "demo")
MATRICES = ("order", "retry", "swarm", "team")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("example", choices=PAIRS + MATRICES)
    parser.add_argument("--output", type=Path, required=True, help="New directory")
    args = parser.parse_args()

    mode = "score" if args.example in PAIRS else "compare"
    # Use the checkout and standard library, ignoring PYTHONPATH and site packages.
    command = [
        sys.executable,
        "-B",
        "-E",
        "-S",
        "-X",
        "utf8",
        "-m",
        "agent_eval",
        mode,
        "--example",
        args.example,
        "--lang",
        "en",
    ]
    report = subprocess.check_output(command, cwd=ROOT, encoding="utf-8")
    table = subprocess.check_output([*command, "--summary"], cwd=ROOT, encoding="utf-8")
    result = json.loads(report)
    overview = "Each configuration is compared with the first row."
    if mode == "score":
        stats = result["summary"]
        overview = (
            f"Candidate results · {stats['pass']}/{stats['total']} passed · "
            f"{stats['regressed']} regressed · {stats['fixed']} fixed"
        )
    summary = (
        f"## Agent Eval Studio · {args.example}\n\n{overview}\n\n{table}\n"
        f"Replay locally with `python -m agent_eval {mode} --example {args.example} --lang en --summary`.\n"
    )
    # Only the built-in tables belong in the job summary. Reject markup and links.
    if re.search(r"[<>\[\]:@]|www\.", summary, re.IGNORECASE):
        parser.error("Unexpected markup or link in example summary")
    try:
        args.output.mkdir(parents=True)
        (args.output / "report.json").write_text(report, encoding="utf-8")
        (args.output / "summary.md").write_text(summary, encoding="utf-8")
    except OSError:
        parser.error("Choose a new output directory with write access")


if __name__ == "__main__":
    main()
