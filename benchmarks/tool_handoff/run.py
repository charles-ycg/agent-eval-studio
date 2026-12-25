"""Re-score Studio and verify the saved tool metrics from the source root."""

from hashlib import sha256

from agent_eval import evaluate
from agent_eval.inputs import loads

from .compare import RELEASES, ROOT


def render(raw, checks, saved):
    if sha256(raw).hexdigest() != saved["cases_sha256"]:
        raise ValueError("cases.json SHA-256 mismatch")
    if saved["versions"] != RELEASES:
        raise ValueError("Unexpected external package versions")
    cases, rows = loads(raw)["cases"], saved["rows"]
    ids = [f"C{i:02}" for i in range(1, 13)]
    if any([row["id"] for row in group] != ids for group in (cases, rows)):
        raise ValueError("Expected case IDs C01 through C12 in order")

    lines = [
        "| 编号 | 场景 | Studio | strict | unordered | subset | superset | 默认 | IO | 精确 IO |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case, row in zip(cases, rows):
        item = {k: v for k, v in case.items() if k != "expected"}
        status = evaluate({**item, "group": "工单交接", "checks": checks})["status"]
        key = case["id"]
        if status != case["expected"]:
            raise ValueError(f"{key}: expected {case['expected']}, got {status}")
        cells = [key, case["title"], status]
        for mode in ("strict", "unordered", "subset", "superset"):
            matched = row["agentevals"][mode]["score"]
            if type(matched) is not bool:
                raise ValueError(f"{key}: invalid {mode} match")
            cells.append("✓" if matched else "✗")
        for mode in ("default", "io", "exact_io"):
            result = row["deepeval"][mode]
            score, threshold = result["score"], result["threshold"]
            if (type(score) not in (int, float) or not 0 <= score <= 1
                    or type(threshold) not in (int, float) or threshold != (0.5 if mode == "default" else 1)
                    or result["success"] is not (score >= threshold)):
                raise ValueError(f"{key}: invalid {mode} score or threshold")
            cells.append(f"{score:.2f} {'✓' if result['success'] else '✗'}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(render((ROOT / "cases.json").read_bytes(),
                 loads((ROOT / "studio_checks.json").read_bytes()),
                 loads((ROOT / "external.json").read_bytes())))
