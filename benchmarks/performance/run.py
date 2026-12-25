"""Local SDK timings. Compare revisions on the same quiet machine."""
import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from agent_eval import evaluate, experiment, load_example
from agent_eval.inputs import compact_json, equal, loads
from benchmarks.interleaving.run import CHAIN, RECEIPT, START

WARMUPS = 3
RUNS = 21


def workloads():
    calls = [dict(call_id=f"c{i}", ticket=f"T-{i}") for i in range(1000)]
    events = [dict(**START, data=call) for call in calls]
    events.extend(dict(**RECEIPT, agent="shipping", data={**call, "status": "success"})
                  for call in reversed(calls))
    return {"swarm": load_example("swarm"),
            "chain": dict(id="long", title="Reverse arrivals", group="Routing",
                          checks=CHAIN, events=events)}


def measure(run, data):
    samples = []
    for i in range(WARMUPS + RUNS):
        start = perf_counter_ns()
        result = run(data)
        elapsed = perf_counter_ns() - start
        if run is experiment:
            if [r["summary"]["pass"] for r in result["reports"]] != [4] * 6 + [6, 7]:
                raise ValueError("Swarm replay verdicts changed")
        elif result["status"] != "pass":
            raise ValueError("Long handoff failed")
        del result
        if i >= WARMUPS:
            samples.append(elapsed)
    return median(samples)


def baseline(path, metadata, jobs):
    previous = loads(path.read_bytes())
    if not isinstance(previous, dict) or not equal(previous.get("metadata"), metadata):
        raise ValueError("Baseline metadata mismatch: check platform, Python, runs and inputs")
    times = previous.get("p50_ns")
    if (not isinstance(times, dict) or times.keys() != jobs.keys()
            or any(type(t) is not int or not 0 < t < 2**63 for t in times.values())):
        raise ValueError("Expected positive integer p50_ns values for swarm and chain")
    return times


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="JSON from the previous revision")
    parser.add_argument("--max-slowdown-pct", type=int, help="Allowed P50 increase (default 25)")
    args = parser.parse_args(argv)
    if args.max_slowdown_pct is None:
        args.max_slowdown_pct = 25
    elif not args.baseline or args.max_slowdown_pct < 0:
        parser.error("--max-slowdown-pct requires --baseline and a nonnegative integer")
    jobs = {"swarm": experiment, "chain": evaluate}
    try:
        data = workloads()
        metadata = dict(system=platform.system(), release=platform.release(), arch=platform.machine(),
                        python=platform.python_implementation() + " " + platform.python_version(),
                        warmups=WARMUPS, runs=RUNS,
                        inputs_sha256=hashlib.sha256(compact_json(data).encode()).hexdigest())
        old = baseline(args.baseline, metadata, jobs) if args.baseline else {}
        times = {name: measure(run, data[name]) for name, run in jobs.items()}
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps({"metadata": metadata, "p50_ns": times}, indent=2))
    failed = False
    for name, before in old.items():
        now = times[name]
        slower = now * 100 > before * (100 + args.max_slowdown_pct)
        print(f"{name}: {before / 1e6:.3f} -> {now / 1e6:.3f} ms ({now / before - 1:+.1%})"
              + (" REGRESSION" if slower else ""), file=sys.stderr)
        failed |= slower
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
