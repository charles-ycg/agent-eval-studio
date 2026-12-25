"""Compare inputs and grading contracts across variants and repeated trials."""

from collections import defaultdict

from .inputs import equal, invalid
from .rules import VERDICT_FIELDS

_KIND_DEFAULTS = {
    "before": {"all": False},
    "contains": {"whole_token": False},
    "chain": {"same_fields": []},
}


def _rules(case):
    """Compare effective settings without changing raw inputs or saved verdicts."""
    return [{"required": True, "critical": False, "weight": 1,
             **_KIND_DEFAULTS.get(rule["kind"], {}), **rule} for rule in case["checks"]]


def _compatible(a, b):
    """Only conflicting observed fields disprove a match on a partial trace."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return equal(a, b)
    for key in a.keys() & b.keys():
        if not _compatible(a[key], b[key]):
            return False
    return True


def _partial_turns_match(reference, partials):
    expected = defaultdict(list)
    for turn, data in reference:
        expected[turn].append(data or {})
    # A later turn can be the first surviving user message.
    default_turn = 1 if expected.keys() == {1} else None
    for events in partials:
        remaining = {}
        for event in events:
            turn = event.get("turn", default_turn)
            if event["type"] != "user" or turn not in expected:
                continue
            # Missing segments may leave any ordered subsequence of the turn.
            choices = remaining.setdefault(turn, iter(expected[turn]))
            if not any(_compatible(event.get("data", {}), item) for item in choices):
                return False
    return True


def align(indices, *, lang="zh"):
    """Require comparable inputs across indexed runs, including complete user turns."""
    baseline = indices[0]
    for variant, cases in enumerate(indices[1:], 2):
        if cases.keys() != baseline.keys():
            raise invalid(lang, f"Variant {variant} must have the same case IDs as the baseline.",
                          "各组的用例编号必须一致")
        for position, (key, case) in enumerate(cases.items(), 1):
            old = baseline[key]
            for field, default in (("group", None), ("scenario_id", key), ("trial", 1)):
                if case.get(field, default) != old.get(field, default):
                    raise invalid(lang, f"Variant {variant}, case {position} must match the baseline {field}.",
                                  f"{key} 的 {field} 不一致")
            if not equal(_rules(case), _rules(old)):
                raise invalid(lang, f"Variant {variant}, case {position} must use the same checks as the baseline.",
                              f"{key} 的评分规则不一致，请先统一规则再比较")
            if case["title"] != old["title"] and any(c["kind"] == "judge" for c in case["checks"]):
                raise invalid(lang, f"Variant {variant}, case {position} must use the same judge title as the baseline.",
                              f"{key} 的裁判输入标题不一致")

    # The first complete run may be a candidate if the baseline was interrupted.
    for position, key in enumerate(baseline, 1):
        reference = None
        partials = []
        for cases in indices:
            case = cases[key]
            if case.get("complete", True):
                turns = [(e.get("turn", 1), e.get("data")) for e in case["events"] if e["type"] == "user"]
                if reference is not None and not equal(turns, reference):
                    raise invalid(lang, f"Match user inputs for baseline case {position} across variants. "
                                  "Check the order, turn and data of user events.",
                                  f"{key} 用户输入不一致，不能直接比较")
                reference = turns
            else:
                partials.append(case["events"])
        if reference and partials and not _partial_turns_match(reference, partials):
            raise invalid(lang, f"User inputs in a partial trace conflict with a complete trace for baseline case "
                          f"{position}. Check the order, turn and data of user events.",
                          f"{key} 用户输入不一致，不能直接比较")


def recorded_case(row):
    # Compare rule definitions independently of the observed verdicts.
    try:
        result = row["candidate"]
        checks = [{k: v for k, v in check.items() if k not in VERDICT_FIELDS}
                  for check in result["checks"]]
        return dict(id=row["id"], title=row["title"], group=row["group"], checks=checks,
                    events=result["events"], complete=result["complete"],
                    **{key: result[key] for key in ("trial", "scenario_id", "usage") if key in result})
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("请传入包含用例、规则和轨迹的完整报告") from exc
