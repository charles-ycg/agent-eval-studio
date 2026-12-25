"""Run all three planners and summarize their observed tool and message traces."""

import argparse
from collections import Counter

from agent_eval import experiment
from agent_eval.inputs import compact_json

from .workload import ORDERS, trial


def work(events):
    counts, depth = Counter(tools=0, repeated=0, jobs=0, bytes=0), Counter()
    read = set()
    for event in events:
        kind, name, actor = event["type"], event["name"], event["agent"]
        if kind == "tool":
            counts["tools"] += 1
            depth[actor] += 1
            if name == "lookup":
                sku = event["data"]["sku"]
                counts["repeated"] += sku in read
                read.add(sku)
        elif kind in ("dispatch", "handoff"):
            counts["jobs"] += kind == "dispatch"
            counts["bytes"] += len(compact_json(event["data"]).encode("utf-8"))
            # Each receiver inherits the sender's tool dependencies at this message.
            depth[name] = max(depth[name], depth[actor])
    counts["depth"] = max(depth.values(), default=0)
    return counts


def dataset():
    variants = []
    for mode in ("single", "serial", "parallel"):
        cases = []
        for i, (group, kits, required) in enumerate(ORDERS, 1):
            for suffix, cells in (("A", 3), ("B", 1)):
                case = trial(mode, f"KIT-{i}{suffix}", group, kits, required, cells)
                events = case["events"]
                events.append(dict(type="metrics", name="Coordination", agent="Recorder",
                                   turn=1, data=dict(work(events))))
                cases.append(case)
        variants.append({"name": mode, "cases": cases})
    return {"variants": variants}


def summary(data):
    result = experiment(data, lang="en")
    lines = [
        "| Planner | End-to-end | Stock | Tools | Repeated reads | Delegated kits | Message bytes | Tool depth sum |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant, report in zip(result["variants"], result["reports"], strict=True):
        metrics = Counter()
        for row in report["rows"]:
            run = row["candidate"]
            if not run["complete"]:
                raise ValueError(f"Incomplete trace for {variant['name']} / {row['id']}")
            metrics.update(work(run["events"]))
            passed = {check["id"] for check in run["checks"] if check["status"] == "pass"}
            metrics["stock"] += {"after", "snapshot", "stock"} <= passed
        n = report["summary"]["total"]
        lines.append(f"| {variant['name']} | {report['summary']['pass']}/{n} | {metrics['stock']}/{n} | "
                     f"{metrics['tools']} | {metrics['repeated']} | {metrics['jobs']} | "
                     f"{metrics['bytes']} | {metrics['depth']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit replayable Studio variants")
    args = parser.parse_args()
    data = dataset()
    print(compact_json(data) if args.json else summary(data))
