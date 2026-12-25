"""Compare two sets of task labels offline. Try python3 -m examples.agreement --demo."""

import argparse
import json
from collections import Counter
from pathlib import Path

from agent_eval.inputs import loads


def _index(rows, side):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{side} must contain a nonempty array")
    labels = {}
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != {"id", "status"}:
            raise ValueError(f"{side} row {i} needs exactly id and status")
        key, status = row["id"], row["status"]
        if not isinstance(key, str) or not key.strip() or key != key.strip():
            raise ValueError(f"{side} row {i} needs a nonblank, unpadded string id")
        if key in labels:
            raise ValueError(f"{side} row {i} repeats an id")
        if status not in ("pass", "fail", "critical", "unknown"):
            raise ValueError(f"{side} row {i} has an invalid status")
        labels[key] = "fail" if status == "critical" else status
    return labels


def _review_rows(data):
    if not isinstance(data, dict):
        return data
    if not isinstance(data.get("rows"), list):
        raise ValueError("provide a label array or one Studio score report")
    rows = []
    for row in data["rows"]:
        if not isinstance(row, dict) or not isinstance(row.get("candidate"), dict):
            raise ValueError("each report row needs a candidate verdict")
        run = row["candidate"]
        if type(run.get("complete")) is not bool or (
                not run["complete"] and run.get("status") not in ("critical", "unknown")):
            raise ValueError("invalid capture flag or verdict in report")
        rows.append({"id": row.get("id"), "status": run.get("status")})
    return rows


def _rate(count, total):
    return count / total if total else None


def agreement(reference, review):
    """Treat pass as positive. Keep abstentions in support but out of binary agreement."""
    left = _index(reference, "reference")
    right = _index(_review_rows(review), "review")
    if left.keys() != right.keys():
        missing, extra = len(left.keys() - right.keys()), len(right.keys() - left.keys())
        raise ValueError(f"task ids differ: review has {missing} missing and {extra} extra")

    def support(labels):
        counts = Counter(labels.values())
        return {status: counts[status] for status in ("pass", "fail", "unknown")}

    cells = Counter((label, right[key]) for key, label in left.items())
    tp, fn = cells["pass", "pass"], cells["pass", "fail"]
    fp, tn = cells["fail", "pass"], cells["fail", "fail"]
    n = tp + fn + fp + tn
    # Scale by n² throughout so a degenerate marginal is detected exactly.
    expected = (tp + fn) * (tp + fp) + (fp + tn) * (fn + tn)
    ref, judged = support(left), support(right)
    return {
        "positive": "pass", "total": len(left), "binary_pairs": n, "excluded": len(left) - n,
        "reference_support": ref, "review_support": judged,
        "review_unknown_rate": judged["unknown"] / len(left),
        "confusion": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        "false_pass_rate": _rate(fp, ref["fail"]),
        "false_rejection_rate": _rate(fn, ref["pass"]),
        "raw_agreement": _rate(tp + tn, n),
        "expected_agreement": _rate(expected, n * n),
        "cohens_kappa": _rate((tp + tn) * n - expected, n * n - expected),
    }


def _demo():
    def rows(statuses):
        return [{"id": str(i), "status": s} for i, s in enumerate(statuses.split(), 1)]

    reference = rows("pass pass pass fail fail fail fail critical pass unknown")
    review = rows("pass pass fail pass pass fail fail critical unknown fail")
    return {"synthetic_demo": True, **agreement(reference, review[::-1])}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare reference labels and review decisions by task ID.")
    parser.add_argument("--demo", action="store_true", help="run a synthetic example without files")
    parser.add_argument("reference", nargs="?", type=Path, help="JSON array of id and status")
    parser.add_argument("review", nargs="?", type=Path, help="label array or one Studio score report")
    args = parser.parse_args(argv)
    if args.demo:
        if args.reference is not None:
            parser.error("--demo does not take files")
        result = _demo()
    else:
        if args.review is None:
            parser.error("supply both reference and review files or use --demo")
        try:
            result = agreement(loads(args.reference.read_bytes()), loads(args.review.read_bytes()))
        except (OSError, ValueError, RecursionError) as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
