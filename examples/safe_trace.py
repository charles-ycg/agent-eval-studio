"""Emit three synthetic render traces. No files, model calls or external inputs."""

import json
import sys

JOBS = ("demo-moon", "demo-sun")


def _project(records):
    aliases = {"call_id": {}, "job_id": {}}

    def alias(field, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Expected a nonblank demo ID")
        names = aliases[field]
        return names.setdefault(value, f"{field.removesuffix('_id')}-{len(names) + 1}")

    events = []
    for row in records:
        kind, role = row.get("kind"), row.get("role")
        if kind not in ("dispatch", "result") or role not in ("Planner", "Renderer"):
            raise ValueError("Unexpected demo event or role")
        data = {key: alias(key, row[key]) for key in aliases if key in row}
        events.append({"type": kind, "name": "render", "agent": role, "data": data})

    request = {"type": "dispatch"}
    checks = [
        {"id": "binding", "label": "Receipt matches the requested job", "kind": "chain",
         "key": "data.call_id", "same_fields": ["data.job_id"],
         "steps": [{"where": request, "expect": {"agent": "Planner"}},
                   {"where": {"type": "result"}, "expect": {"agent": "Renderer"}}]},
        {"id": "total", "label": "Dispatch twice", "kind": "count", "where": request, "value": 2},
    ]
    for job in JOBS:
        target = alias("job_id", job)
        checks.append({"id": target, "label": f"Dispatch {target} once", "kind": "count",
                       "where": {**request, "data.job_id": target}, "value": 1})
    return {"events": events, "checks": checks}


def dataset():
    first, second = JOBS
    request = {"kind": "dispatch", "role": "Planner", "note": "demo draft"}
    receipt = {"kind": "result", "role": "Renderer", "text": "demo output"}
    requests = [dict(request, call_id="demo-left", job_id=first),
                dict(request, call_id="demo-right", job_id=second)]
    a = dict(receipt, call_id="demo-left", job_id=first)
    b = dict(receipt, call_id="demo-right", job_id=second)
    gap = dict(receipt, job_id=second, debug={"call_id": "demo-unrelated"})
    return [
        dict(id=key, title="Render both jobs", group="Rendering", **_project(requests + receipts))
        for key, receipts in [
            ("matched", [b, a]),
            ("crossed", [dict(b, job_id=first), dict(a, job_id=second)]),
            ("missing", [gap, a]),
        ]
    ]


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This demo takes no arguments.")
    print(json.dumps(dataset(), indent=2))
