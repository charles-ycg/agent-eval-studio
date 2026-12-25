"""Compact Markdown views over the scored reports. Never print trace payloads."""

import re

from .reporting import candidates


def _cell(value):
    # A trace identifier must not break the table or inject terminal controls.
    text = "".join(c if c.isprintable() else " " for c in str(value))
    return re.sub(r"([\\|`*_<>\[\]~&])", r"\\\1", text)


def _table(headers, rows):
    lines = [headers, ["---"] * len(headers), *rows]
    return "\n".join("| " + " | ".join(map(_cell, line)) + " |" for line in lines)


def markdown(result):
    """Show configuration totals for compare, or each case's evidence for score."""
    if "variants" in result:
        rows = []
        for config in result["variants"]:
            s = config["summary"]
            rows.append([config["name"], f"{s['pass']}/{s['total']}", s["fail"],
                         s["critical"], s["unknown"], s["regressed"], s["fixed"],
                         "PASS" if s["gate"] else "BLOCK"])
        table = _table(["Config", "Pass", "Fail", "Critical", "Unknown", "Regressed", "Fixed", "Gate"], rows)
        if len(rows) == 1:
            return table
        blocked = sum(not run["summary"]["gate"] for _, run in candidates(result))
        outcome = "BLOCK" if blocked else "PASS"
        return f"{table}\n\n**Candidate gate** {outcome} ({blocked}/{len(rows)-1} blocked, first row excluded)"

    rows = []
    for row in result["rows"]:
        case = row["candidate"]
        issues = [] if case["complete"] else ["incomplete trace"]
        for check in case["checks"]:
            if check["status"] != "pass":
                refs = " ".join(f"#{i}" for i in check["evidence"])
                issues.append(f"{check['id']} ({check['status']}) {refs}".strip())
        rows.append([row["id"], case["status"], case["score"] if case["score"] is not None else "-",
                     row["change"], ", ".join(issues) or "-"])
    return _table(["Case", "Status", "Score", "Change", "Checks / evidence"], rows)
