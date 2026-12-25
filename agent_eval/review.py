"""Read complete score and compare exports without executing their checks."""

from .alignment import align
from .inputs import equal, validate_json
from .reporting import InputError, _checked_run, _report
from .selectors import text


def _variant(name, summary):
    return {"name": name, "model": "", "prompt": "", "version": "", "summary": summary}


def _review(data, en):
    validate_json(data)
    if not isinstance(data, dict):
        raise TypeError
    matrix = data.keys() == {"variants", "reports"}
    runs, reports, baseline = [], [], None
    if matrix:
        variants, sources = data["variants"], data["reports"]
        if (not isinstance(variants, list) or not isinstance(sources, list)
                or not sources or len(variants) != len(sources)):
            raise ValueError
    else:
        variants, sources = [], [data]
        # A paired score stores its baseline inline, in candidate row order.
        if any(row["baseline"] is not None for row in data["rows"]):
            rows = [dict(row, candidate=row["baseline"]) for row in data["rows"]]
            cases, baseline = _checked_run({"rows": rows})
            runs.append((cases, baseline))
            reports.append(_report(cases, baseline, None))
            variants.append(_variant("Baseline" if en else "基线版", reports[0]["summary"]))

    names = set()
    for i, source in enumerate(sources):
        cases, current = _checked_run(source)
        runs.append((cases, current))
        view = _report(cases, current, baseline)
        # Check every embedded baseline by ID, including its evidence and reasons.
        if not equal(source, view):
            raise ValueError
        reports.append(view)
        if matrix:
            config = variants[i]
            name = config["name"]
            if (config.keys() != {"name", "model", "prompt", "version", "summary"}
                    or not text(name) or name != name.strip() or name in names
                    or not all(isinstance(config[k], str) for k in ("model", "prompt", "version"))
                    or not equal(config["summary"], view["summary"])):
                raise ValueError
            names.add(name)
        else:
            variants.append(_variant("Candidate" if en else "候选版", view["summary"]))
        if baseline is None:
            baseline = current
    align([cases for cases, _ in runs])
    return {"variants": variants, "reports": reports}, runs


def review(data, *, lang="zh"):
    """Return a read-only experiment view. Consistency does not prove provenance or correctness."""
    if lang not in ("zh", "en"):
        raise InputError("lang 须为 zh 或 en / Use zh or en for lang.")
    try:
        return _review(data, lang == "en")[0]
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
        raise InputError("Open the full, unmodified score or compare JSON report with traces, "
                         "checks and matching summaries. Aggregates cannot be reviewed."
                         if lang == "en" else "请打开 score 或 compare 导出的完整 JSON 报告，"
                         "保留原始轨迹、检查项和一致的汇总。聚合文件无法复核。") from None


def task_runs(data):
    """Retain the validated candidate index for each named configuration in a saved task."""
    if not isinstance(data, dict) or data.keys() != {"variants", "reports"}:
        raise ValueError
    view, runs = _review(data, False)
    return {v["name"]: (v, *run) for v, run in zip(view["variants"], runs, strict=True)}


def compare_tasks(baseline, candidate, *, lang="zh"):
    """Rebase selected task runs on their own outcomes, never on their old reference."""
    before, base_cases, old = baseline
    after, cases, new = candidate
    try:
        align([base_cases, cases])
    except (ValueError, RecursionError):
        raise InputError("Choose runs with matching case IDs, groups, trials, user inputs and checks, "
                         "including judge definitions." if lang == "en" else
                         "请选用用例编号、分组、试次、用户输入和检查项一致的配置，裁判定义也须相同。") from None
    first = _report(base_cases, old, None)
    second = _report(cases, new, old)
    return {"variants": [{**before, "summary": first["summary"]}, {**after, "summary": second["summary"]}],
            "reports": [first, second]}
