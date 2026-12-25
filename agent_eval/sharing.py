"""Export a fixed set of aggregate counts from a scored JSON report."""

import argparse
import json
import sys
from pathlib import Path

from .inputs import equal, loads, validate_json
from .reporting import _compare, _outcomes

_FIELDS = ("total", "pass", "fail", "critical", "unknown", "regressed", "fixed",
           "baseline_pass", "gate")
_ERROR = "Expected a consistent JSON report from agent-eval score or compare."


def _states(rows, side):
    return _outcomes([{"id": row["id"], "status": row[side]["status"],
                       "complete": row[side]["complete"]} for row in rows])


def aggregate(result):
    """Retain run order and recorded decisions, without invoking a scorer or judge."""
    try:
        validate_json(result)
        if not isinstance(result, dict):
            raise ValueError
        matrix = "reports" in result or "variants" in result
        reports = result["reports"] if matrix else [result]
        variants = result["variants"] if matrix else []
        if not isinstance(reports, list) or not reports or not isinstance(variants, list):
            raise ValueError
        if matrix and (len(reports) != len(variants) or "rows" in result or "summary" in result):
            raise ValueError

        runs, reference = [], None
        for i, report in enumerate(reports):
            rows = report["rows"]
            if not isinstance(rows, list):
                raise ValueError
            current = _states(rows, "candidate")
            old = _states(rows, "baseline") if any(r["baseline"] is not None for r in rows) else None
            if matrix and old != reference:
                raise ValueError
            if i == 0:
                reference = current
            counts, changes = _compare(old, current)
            if any(r["change"] != changes[r["id"]] for r in rows):
                raise ValueError
            # Never forward a source summary, even if it has additional fields.
            run = {key: counts[key] for key in _FIELDS}
            for record in (report, variants[i]) if matrix else (report,):
                if not all(equal(record["summary"][k], v) for k, v in run.items()):
                    raise ValueError
            runs.append(run)
        return {"schema": "agent-eval.aggregate.v1", "runs": runs}
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise ValueError(_ERROR) from None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m agent_eval.sharing", description=__doc__)
    parser.add_argument("report", nargs="?", default="-", help="Scored JSON file (default: stdin)")
    args, extra = parser.parse_known_args(argv)
    if extra:
        parser.error("expected a single report")
    try:
        raw = sys.stdin.buffer.read() if args.report == "-" else Path(args.report).read_bytes()
        result = aggregate(loads(raw))
    except (OSError, ValueError, RecursionError, OverflowError):
        print(_ERROR, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
