"""Count recorded outcomes without running agents or judges again."""

from collections import Counter, defaultdict
from math import fsum, isfinite

from .alignment import align, recorded_case


def classify_change(base, current):
    if base is None:
        return "single"
    before, after = base["status"], current["status"]
    if not base["complete"] or not current["complete"] or "unknown" in (before, after):
        return "inconclusive"
    if before == after:
        return "same"
    if after == "pass":
        return "fixed"
    if before == "pass" or after == "critical":
        return "regressed"
    return "still_failing"


def _mcnemar(gained, lost):
    """Two-sided exact binomial test on discordant pass/fail pairs."""
    if abs(gained - lost) <= 1:
        return 1.0
    n = gained + lost
    # Sum C(n, i) as integers. Converting 2**n to float first overflows at 1024.
    term = tail = 1
    for i in range(1, min(gained, lost) + 1):
        term = term * (n - i + 1) // i
        tail += term
    return (2 * tail) / (1 << n)


def _repeated(rows, side):
    seen = set()
    for row in rows:
        run = row[side]
        scenario = run.get("scenario_id", row["id"])
        if run.get("trial", 1) > 1 or scenario in seen:
            return True
        seen.add(scenario)
    return False


def _reliability(rows):
    invalid = {"reason": "unbalanced_trials"}
    trials = defaultdict(dict)
    for row in rows:
        run = row["candidate"]
        if "scenario_id" not in run or "trial" not in run:
            return invalid
        outcomes = trials[run["scenario_id"]]
        if run["trial"] in outcomes:
            return invalid
        outcomes[run["trial"]] = run["status"] == "pass"
    # Bound the expected sequence by observed row count, even for a huge trial ID.
    k = len(rows) // len(trials)
    expected = set(range(1, k + 1))
    if k < 2 or any(outcomes.keys() != expected for outcomes in trials.values()):
        return invalid

    # Reuse the comparison contract without re-scoring or mutating any row.
    versions = [{} for _ in range(k)]
    for row in rows:
        case = recorded_case(row)
        trial = case.pop("trial")
        versions[trial - 1][case["scenario_id"]] = case
    try:
        align(versions)
    except ValueError:
        return {"reason": "inconsistent_trials"}

    return dict(k=k, scenarios=len(trials),
                any_pass=sum(any(outcomes.values()) for outcomes in trials.values()),
                all_pass=sum(all(outcomes.values()) for outcomes in trials.values()))


def _paired(rows, independent):
    if not rows or rows[0]["baseline"] is None:
        return None
    comparable = fixed = regressed = lost = 0
    for row in rows:
        base, current = row["baseline"], row["candidate"]
        change = classify_change(base, current)
        if change == "inconclusive":
            continue
        comparable += 1
        fixed += change == "fixed"
        regressed += change == "regressed"
        lost += base["status"] == "pass" and current["status"] != "pass"
    # A fail -> critical regression does not change the pass rate.
    gained = fixed
    reason = None
    if not comparable:
        reason = "no_comparable_pairs"
    elif _repeated(rows, "candidate") or _repeated(rows, "baseline"):
        reason = "repeated_trials"
    elif not independent:
        reason = "independence_not_assumed"
    p_exact = None if reason else _mcnemar(gained, lost)
    # A finite binomial tail is positive even when the float rounds to zero.
    if p_exact == 0:
        p_exact, reason = None, "p_value_underflow"
    return dict(comparable=comparable, fixed=fixed, regressed=regressed, gained=gained, lost=lost,
                delta_pp=100 * (gained - lost) / comparable if comparable else None,
                p_exact=p_exact, p_reason=reason)


def _owner_status(checks, complete):
    failed = [c for c in checks if c["status"] == "fail"]
    if any(c["critical"] for c in failed):
        return "critical"
    if not complete:
        return "unknown"
    if failed:
        return "fail"
    return "unknown" if any(c["status"] == "unknown" for c in checks) else "pass"


def _record(counts, status, checks, complete):
    counts["total"] += 1
    counts[status] += 1
    counts["covered"] += complete and all(c["status"] != "unknown" for c in checks)


def _breakdown(buckets):
    return [dict(name=name, total=c["total"], passed=c["pass"], critical=c["critical"],
                 covered=c["covered"], failed=c["fail"], unknown=c["unknown"])
            for name, c in buckets.items()]


def _usage(samples, total, passed):
    result = {}
    for name, values in samples.items():
        n = len(values)
        if name == "duration_ms":
            values.sort()
            # Zero-based nearest rank is ceil(percent * n / 100) - 1.
            result[name] = dict(n=n, p50=values[(n - 1) // 2], p95=values[(95 * n - 1) // 100])
            continue
        try:
            amount = fsum(values) if name == "cost_usd" else sum(values)
            if not isfinite(amount):
                raise OverflowError
        except OverflowError as exc:
            raise ValueError(f"{name} 合计超出数值范围") from exc
        result[name] = dict(n=n, total=amount)
        if name == "cost_usd":
            result[name]["per_success"] = amount / passed if passed and n == total else None
    return result


def breakdown(rows):
    """Summarize candidate outcomes, trials and observed resource use."""
    groups, owners = defaultdict(Counter), defaultdict(Counter)
    samples = defaultdict(list)
    for row in rows:
        run = row["candidate"]
        for name, value in run.get("usage", {}).items():
            if name in ("duration_ms", "cost_usd", "input_tokens", "output_tokens", "model_calls"):
                samples[name].append(value)
        complete, checks = run["complete"], run["checks"]
        _record(groups[row["group"]], run["status"], checks, complete)
        by_owner = defaultdict(list)
        for check in checks:
            if "owner" in check:
                by_owner[check["owner"]].append(check)
        for owner, rules in by_owner.items():
            _record(owners[owner], _owner_status(rules, complete), rules, complete)

    totals = Counter()
    for counts in groups.values():
        totals.update(counts)
    result = dict(total=len(rows), passed=totals["pass"], critical=totals["critical"],
                  covered=totals["covered"], groups=_breakdown(groups), owners=_breakdown(owners))
    if _repeated(rows, "candidate"):
        result["reliability"] = _reliability(rows)
    if samples:
        result["usage"] = _usage(samples, len(rows), totals["pass"])
    return result


def analyze(report, *, independent=False):
    """Summarize one scored SDK report, counting each declared owner once per row.

    Set independent=True only for independent scenarios. Mark repeated trials with
    scenario_id or trial so they contribute only to descriptive counts.
    """
    if type(independent) is not bool:
        raise ValueError("independent 须为布尔值")
    rows = report["rows"]
    result = breakdown(rows)
    result["paired"] = _paired(rows, independent)
    return result
