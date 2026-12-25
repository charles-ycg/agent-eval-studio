"""One validation, scoring and comparison path for the SDK, CLI and workbench."""

from copy import deepcopy

from .analysis import breakdown, classify_change
from .alignment import align, recorded_case
from .inputs import validate_json
from .rules import index_cases, score_validated


class InputError(ValueError):
    """A diagnostic that can be printed without disclosing any trace values."""


def _reject_report(data, lang):
    # Valid inputs can carry extra metadata, including a previous report.
    variants = data.get("variants")
    if "variants" in data:
        exported = (isinstance(data.get("reports"), list) and isinstance(variants, list)
                    and not any(isinstance(v, dict) and "cases" in v for v in variants))
    else:
        exported = ("summary" in data and "rows" in data and "candidate" not in data
                    or "paired" in data and "groups" in data and isinstance(data.get("candidate"), str))
    if exported:
        raise InputError("This is a report. Use the original input JSON or download it from the dataset."
                         if lang == "en" else "这是评测报告。请选择原始输入，或从数据集下载输入 JSON。")


def prepare(data, *, lang="zh"):
    """Normalize legacy input and validate every configuration before scoring."""
    en = lang == "en"
    if isinstance(data, list):
        data = {"candidate": data}
    if not isinstance(data, dict):
        raise InputError("Expected an array of cases or an experiment object." if en else "实验应为用例数组或对象")
    _reject_report(data, lang)
    validate_json({k: v for k, v in data.items() if k not in ("variants", "baseline", "candidate")})
    if "variants" in data:
        if "baseline" in data or "candidate" in data:
            raise InputError("Choose either variants or baseline/candidate." if en else "不能混用两种实验格式")
        variants = data["variants"]
    elif "candidate" in data:
        roles = (("baseline", "Baseline" if en else "基线版"),
                 ("candidate", "Candidate" if en else "候选版"))
        variants = [{"name": title, "cases": data[key]} for key, title in roles if key in data]
    else:
        raise InputError("Provide an array of cases, candidate or variants." if en else "需要 variants、candidate 或用例数组")
    if not isinstance(variants, list) or not variants:
        raise InputError("variants must be a nonempty array." if en else "variants 须为非空数组")
    names, prepared = set(), []
    for record in variants:
        if not isinstance(record, dict):
            raise InputError("Each variant must be an object." if en else "每个配置须为对象")
        validate_json({k: v for k, v in record.items() if k != "cases"})
        config = {k: record.get(k, "") for k in ("name", "model", "prompt", "version")}
        if any(not isinstance(v, str) for v in config.values()):
            raise InputError("name, model, prompt and version must be strings."
                             if en else "配置名称、模型、提示词和版本必须是字符串")
        name = config["name"] = config["name"].strip()
        if not name or name in names:
            raise InputError("Each variant needs a unique, nonempty name." if en else "配置名称为空或重复")
        names.add(name)
        prepared.append((config, index_cases(record.get("cases"))))
    if len(prepared) > 1:
        align([cases for _, cases in prepared])
    return prepared


def _score(index, judge, lang):
    scored = {}
    for key, item in index.items():
        result = score_validated(item, judge, lang=lang)
        result["events"] = deepcopy(item["events"])
        result["complete"] = item.get("complete", True)
        for name in ("scenario_id", "trial", "usage"):
            if name in item:
                result[name] = deepcopy(item[name])
        scored[key] = result
    return scored


_STATUSES = ("pass", "fail", "critical", "unknown")


def _compare(old, new):
    if old is not None and old.keys() != new.keys():
        raise ValueError("对照的用例编号必须一致")
    changes = {key: classify_change(old[key] if old else None, run) for key, run in new.items()}
    summary = {"total": len(new)}
    for status in _STATUSES:
        summary[status] = sum(item["status"] == status for item in new.values())
    for change in ("regressed", "fixed"):
        summary[change] = sum(value == change for value in changes.values())
    summary["baseline_pass"] = sum(item["status"] == "pass" for item in old.values()) if old else None
    summary["gate"] = summary["pass"] == len(new)
    return summary, changes


def _report(cases, new, old):
    summary, changes = _compare(old, new)
    rows = [dict(id=key, title=case["title"], group=case["group"], candidate=new[key],
                 baseline=old[key] if old else None, change=changes[key])
            for key, case in cases.items()]
    return {"summary": summary, "rows": rows, "breakdown": breakdown(rows)}


def _outcomes(rows, *, saved=False):
    if not isinstance(rows, list) or not rows:
        raise ValueError("对照需要两组非空的用例结果")
    validate_json(rows)
    index = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("用例结果须为对象")
        if not saved and row.keys() != {"id", "status", "complete"}:
            raise ValueError("对照摘要只接收 id、status 和 complete")
        key = row.get("id")
        if not isinstance(key, str) or not key.strip() or key in index:
            raise ValueError("用例编号为空或重复")
        run = row.get("candidate") if saved else row
        if (not isinstance(run, dict) or run.get("status") not in _STATUSES
                or type(run.get("complete")) is not bool):
            raise ValueError(f"{key} 的状态或采集完整性无效")
        if not run["complete"] and run["status"] not in ("unknown", "critical"):
            raise ValueError(f"{key} 的状态与不完整轨迹矛盾")
        index[key] = run
    return index


def compare_outcomes(baseline, candidate):
    """Compare only status and completeness for ID-aligned workbench rows."""
    summary, changes = _compare(_outcomes(baseline), _outcomes(candidate))
    return {"summary": summary, "rows": [{"id": k, "change": v} for k, v in changes.items()]}


def _saved_run(run):
    rows = run.get("rows") if isinstance(run, dict) else None
    outcomes = _outcomes(rows, saved=True)
    return index_cases([recorded_case(row) for row in rows]), outcomes


def comparable_history(reports):
    """Check older reports against today's pairing rules without rerunning any judge."""
    if len(reports) < 2:
        return True
    try:
        align([_saved_run(run)[0] for run in reports])
    except ValueError:
        return False
    return all(row["change"] == classify_change(row["baseline"], row["candidate"])
               for run in reports[1:] for row in run["rows"])


def compare_reports(baseline, candidate):
    """Compare two reports from one experiment using their existing case verdicts."""
    base_cases, old = _saved_run(baseline)
    cases, new = _saved_run(candidate)
    align([base_cases, cases])
    return deepcopy(_report(cases, new, old))


def experiment(data, judge=None, *, lang="zh"):
    """Score each run once and compare the candidates against one fixed baseline.

    Treat the result as read-only. Reports share baseline evidence, and each
    variant shares its summary with the corresponding report. Before editing
    or trimming a report, use copy.deepcopy(result["reports"][i]).
    """
    variants, reports, baseline = [], [], None
    for config, cases in prepare(data, lang=lang):
        scored = _score(cases, judge, lang)
        result = _report(cases, scored, baseline)
        if baseline is None:
            baseline = scored
        variants.append({**config, "summary": result["summary"]})
        reports.append(result)
    return {"variants": variants, "reports": reports}


def report(dataset, judge=None, *, lang="zh"):
    """Return the sole or paired report, never silently dropping configurations."""
    if isinstance(dataset, dict) and "variants" in dataset:
        _reject_report(dataset, lang)
        raise InputError("For variants, use compare on the CLI or experiment() in Python."
                         if lang == "en" else "多配置输入请使用 experiment 或 compare，不能与 baseline / candidate 混用")
    return experiment(dataset, judge, lang=lang)["reports"][-1]


def candidates(result):
    """Select the runs checked by CI. A lone configuration is its own candidate."""
    start = 1 if len(result["reports"]) > 1 else 0
    return zip(result["variants"][start:], result["reports"][start:], strict=True)
