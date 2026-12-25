"""Compare inputs and grading contracts across variants and repeated trials."""

from .inputs import equal

_KIND_DEFAULTS = {
    "before": {"all": False},
    "contains": {"whole_token": False},
    "chain": {"same_fields": []},
}


def _rules(case):
    """Compare effective settings without changing raw inputs or saved verdicts."""
    return [{"required": True, "critical": False, "weight": 1,
             **_KIND_DEFAULTS.get(rule["kind"], {}), **rule} for rule in case["checks"]]


def align(indices):
    """Require comparable inputs across indexed runs, including complete user turns."""
    baseline = indices[0]
    for cases in indices[1:]:
        if cases.keys() != baseline.keys():
            raise ValueError("各组的用例编号必须一致")
        for key, case in cases.items():
            old = baseline[key]
            for field, default in (("group", None), ("scenario_id", key), ("trial", 1)):
                if case.get(field, default) != old.get(field, default):
                    raise ValueError(f"{key} 的 {field} 不一致")
            if not equal(_rules(case), _rules(old)):
                raise ValueError(f"{key} 的评分规则不一致，请先统一规则再比较")
            if case["title"] != old["title"] and any(c["kind"] == "judge" for c in case["checks"]):
                raise ValueError(f"{key} 的裁判输入标题不一致")

    # The first complete run may be a candidate if the baseline was interrupted.
    for key in baseline:
        reference = None
        for cases in indices:
            case = cases[key]
            if case.get("complete", True):
                turns = [(e.get("turn", 1), e.get("data")) for e in case["events"] if e["type"] == "user"]
                if reference is not None and not equal(turns, reference):
                    raise ValueError(f"{key} 用户输入不一致，不能直接比较")
                reference = turns


def recorded_case(row):
    # Compare rule definitions independently of the observed verdicts.
    try:
        result = row["candidate"]
        checks = [{k: v for k, v in check.items() if k not in ("status", "reason", "evidence")}
                  for check in result["checks"]]
        return dict(id=row["id"], title=row["title"], group=row["group"], checks=checks,
                    events=result["events"], complete=result["complete"],
                    **{key: result[key] for key in ("trial", "scenario_id", "usage") if key in result})
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("请传入包含用例、规则和轨迹的完整报告") from exc
