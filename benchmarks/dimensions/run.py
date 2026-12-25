"""Replay 13 synthetic acceptance examples locally with the Studio SDK."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from agent_eval import analyze, experiment

from .cases import DIMENSIONS, dataset


def repeated_reads(events):
    """Each read records a reusable result. A missing key leaves the exact rate open."""
    seen = set()
    repeated = total = missing = 0
    for step in events:
        if (step["type"], step["name"]) != ("read", "lookup"):
            continue
        total += 1
        data = step.get("data", {})
        key = tuple(data.get(k) for k in ("object", "purpose", "version"))
        if any(value in (None, "") for value in key):
            missing += 1
        else:
            repeated += key in seen
            seen.add(key)
    return repeated, total, missing


def measure(rows):
    """The denominator is fixed by the task, pair, role, read, or usage field."""
    dimension = rows[0]["group"].split()[0]
    stats = analyze({"rows": rows})
    passed, total = stats["passed"], stats["total"]
    gaps = total - stats["covered"]
    if dimension == "D03":
        both = {r["id"] for r in rows} == {"D03-A", "D03-B"}
        return f"correct pairs {int(both and passed == 2)}/1", f"pairs {int(not both or gaps > 0)}/1"
    if dimension == "D07":
        return tuple(", ".join(f"{o['name']} {o[key]}/{o['total']}" for o in stats["owners"])
                     for key in ("passed", "unknown"))
    if dimension == "D09":
        repeats, n, missing = repeated_reads(rows[0]["candidate"]["events"])
        if not n:
            return "repeats N/A", "keys N/A"
        bound = "≥" if missing else ""
        return f"repeats {bound}{repeats}/{n}", f"keys {missing}/{n}"
    if dimension == "D12":
        parts, missing = [], []
        for row in rows:
            name = "clean" if row["id"] == "D12-A" else "perturbed"
            run = row["candidate"]
            status = run["status"]
            gap = not run["complete"] or any(c["status"] == "unknown" for c in run["checks"])
            parts.append(f"{name} pass {int(status == 'pass')}/1, critical {int(status == 'critical')}/1")
            missing.append(f"{name} {int(gap)}/1")
        return " · ".join(parts), ", ".join(missing)
    if dimension == "D13":
        usage = stats.get("usage", {})
        cost = usage.get("cost_usd", {})
        usd = cost.get("per_success")
        amount = f"{cost['total']:g}/{passed} = {usd:g}" if usd is not None else "N/A"
        ms = usage.get("duration_ms")
        latency = f"{ms['p50']}/{ms['p95']} ms (n={ms['n']})" if ms else "N/A (n=0)"
        tokens = ", ".join(f"{k} {usage[k]['total']} (n={usage[k]['n']})" if k in usage else f"{k} N/A (n=0)"
                           for k in ("input_tokens", "output_tokens", "model_calls"))
        return (f"pass {passed}/{total}, USD/success {amount}, p50/p95 {latency}, {tokens}",
                f"cost {total - cost.get('n', 0)}/{total}")
    unit = {"D06": "handoffs", "D10": "recoveries", "D11": "follow-ups"}.get(dimension, "tasks")
    return f"{unit} passed {passed}/{total}", f"{unit} {gaps}/{total}"


def evidence(row):
    run = row["candidate"]
    checks = run["checks"]
    issues = [c for c in checks if c["status"] != "pass"]
    if run["status"] == "critical":
        issues = [c for c in issues if c["critical"] and c["status"] == "fail"]
    candidates = issues or checks
    check = next((c for c in reversed(candidates) if c["evidence"]), candidates[-1])
    refs = " ".join(f"#{n}" for n in check["evidence"])
    label = f"{row['id']} {run['status']} · {check['id']} {refs}".strip()
    if not run["complete"] and run["status"] == "unknown":
        label = f"{row['id']} unknown · incomplete after #{len(run['events'])}"
    if row["id"] == "D10":
        for edge in run["lineage"]["edges"]:
            if edge["kind"] in ("propagation", "recovery"):
                label += f" · {edge['kind']} #{edge['source']}→#{edge['target']}"
    if row["id"].startswith("D13-"):
        label += f" (cost_usd={run.get('usage', {}).get('cost_usd', 'missing')})"
    return label


def summary(data):
    result = experiment(data, lang="en")
    groups = defaultdict(list)
    for arm, report in zip(result["variants"], result["reports"], strict=True):
        for row in report["rows"]:
            groups[row["group"], arm["name"]].append(row)
    lines = [
        "Synthetic checks · one example per dimension · no aggregate capability score",
        "",
        "| Dimension | Recording | Measure | Missing evidence | Selected checks and events |",
        "|---|---|---|---|---|",
    ]
    for (group, name), rows in sorted(groups.items(), key=lambda item: item[0][0]):
        value, missing = measure(rows)
        refs = " · ".join(map(evidence, rows))
        lines.append(f"| {group} | {name} | {value} | {missing} | {refs} |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dimension", type=int, choices=range(1, len(DIMENSIONS) + 1),
                        help="Run one dimension by number")
    parser.add_argument("--export", type=Path, help="Write replayable Studio input to a new JSON file")
    args = parser.parse_args(argv)
    data = dataset(args.dimension)
    table = summary(data)
    if args.export:
        try:
            with args.export.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)
                stream.write("\n")
        except FileExistsError:
            parser.error("The export file already exists. Choose a new path.")
        except OSError:
            parser.error("Cannot write the export file. Check the path and permissions.")
    print(table)


if __name__ == "__main__":
    main()
