"""Compare recorded task outcomes and resource use on the same executions."""

from collections import Counter
from math import fsum
from sys import float_info

from .alignment import align
from .analysis import _paired, _record, _repeated
from .reporting import _checked_run

_FIELDS = ("input_tokens", "output_tokens", "model_calls", "duration_ms", "cost_usd")


def _quality(runs):
    counts = Counter()
    for run in runs:
        checks = run["checks"]
        _record(counts, run["status"], checks, run["complete"])
        counts["incomplete"] += not run["complete"]
    return {
        "passed": counts["pass"],
        "critical": counts["critical"],
        "unknown": counts["unknown"],
        "incomplete": counts["incomplete"],
        "covered": counts["covered"],
    }


def _total(name, values):
    if not values:
        return None
    try:
        amount = fsum(values) if name in ("cost_usd", "duration_ms") else sum(values)
        if amount > float_info.max:
            raise OverflowError
    except OverflowError as exc:
        raise ValueError(f"{name} 合计超出数值范围") from exc
    return amount


def _difference(baseline, candidate):
    delta = None if baseline is None or candidate is None else candidate - baseline
    return {"baseline": baseline, "candidate": candidate, "delta": delta}


def _usage(rows, old_passed, new_passed):
    samples = {name: ([], []) for name in _FIELDS}
    for row in rows:
        old = row["baseline"].get("usage", {})
        new = row["candidate"].get("usage", {})
        for name in old.keys() & new.keys():
            before, after = samples[name]
            before.append(old[name])
            after.append(new[name])
    usage = {
        name: dict(n=len(a), **_difference(_total(name, a), _total(name, b)))
        for name, (a, b) in samples.items()
    }
    cost = usage["cost_usd"]
    complete = cost["n"] == len(rows)
    cost["per_success"] = _difference(
        cost["baseline"] / old_passed if complete and old_passed else None,
        cost["candidate"] / new_passed if complete and new_passed else None,
    )
    return usage


def team_value(paired_report):
    """Summarize candidate minus baseline for a paired report or compare_reports result.

    Count every execution once. Pair each usage field separately, including failures.
    Reuse saved verdicts without running a judge or assuming independent scenarios.
    """
    current, new = _checked_run(paired_report)
    rows = paired_report["rows"]
    if any(row.get("baseline") is None for row in rows):
        raise ValueError("team_value 需要同时包含 baseline 和 candidate 的对照报告")
    # Project the baseline into the saved-report reader without copying trace payloads.
    prior_rows = [dict(row, candidate=row["baseline"], baseline=None) for row in rows]
    previous, old = _checked_run({"rows": prior_rows})
    align([previous, current])

    baseline, candidate = _quality(old.values()), _quality(new.values())
    total = len(rows)
    delta = candidate["passed"] - baseline["passed"]
    changes = _paired(rows, independent=False)
    paired = {key: changes[key] for key in ("comparable", "gained", "lost", "regressed", "delta_pp")}
    paired.update(inconclusive=total - paired["comparable"], delta=paired["gained"] - paired["lost"])
    scenarios = {run.get("scenario_id", key) for key, run in new.items()}
    return {
        "total": total,
        "scenarios": len(scenarios),
        "repeated_trials": _repeated(rows, "candidate"),
        "baseline": baseline,
        "candidate": candidate,
        "delta": delta,
        "delta_pp": 100 * delta / total,
        "paired": paired,
        "usage": _usage(rows, baseline["passed"], candidate["passed"]),
    }
