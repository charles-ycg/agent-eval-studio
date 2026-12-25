"""Evaluate a single recorded run. Evidence numbers are one-based trace positions."""

import json
import re
from sys import float_info
from copy import deepcopy

from .adapters import normalize_case
from .chain import check_chain, validate_chain
from .inputs import equal, validate_json, verdict
from .selectors import MISSING, exclusive, fixed, matches, nonempty, path as valid_path, read, selector, text

_COMMON = {"id", "label", "kind", "owner", "weight", "required", "critical"}
_FIELDS = {
    "exists": {"where"},
    "absent": {"where"},
    "count": {"where", "value"},
    "before": {"where", "then", "all"},
    "same": {"where", "then", "path"},
    "contains": {"where", "path", "value", "whole_token"},
    "equals": {"where", "path", "value"},
    "at_least": {"where", "path", "value"},
    "chain": {"key", "steps", "same_fields"},
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_case(case):
    """Normalize and validate before dispatching any model judge."""
    case = normalize_case(case)
    validate_json(case)
    for field in ("id", "title", "group"):
        _require(text(case.get(field)), f"用例 {field} 须为非空字符串")
    if "scenario_id" in case:
        _require(text(case["scenario_id"]), "scenario_id 须为非空字符串")
    if "trial" in case:
        _require(type(case["trial"]) is int and case["trial"] > 0, "trial 须为正整数")
    usage = case.get("usage", {})
    _require(isinstance(usage, dict), "usage 须为对象")
    for name, value in usage.items():
        if name in ("duration_ms", "cost_usd"):
            _require(type(value) in (int, float) and 0 <= value <= float_info.max,
                     f"usage.{name} 须为非负有限数字")
        elif name in ("model_calls", "input_tokens", "output_tokens"):
            _require(type(value) is int and value >= 0, f"usage.{name} 须为非负整数")
        else:
            raise ValueError(f"usage 未知的用量字段 {name}")
    _require(type(case.get("complete", True)) is bool, "complete 须为布尔值")
    _require(isinstance(case.get("events"), list), "events 须为数组")
    for i, event in enumerate(case["events"], 1):
        _require(isinstance(event, dict) and text(event.get("type")) and text(event.get("name")),
                 f"事件 {i} 缺少 type 或 name")
        _require("agent" not in event or text(event["agent"]), f"事件 {i} 的 agent 无效")
        _require(isinstance(event.get("data", {}), dict), f"事件 {i} 的 data 须为对象")
        turn = event.get("turn", 1)
        _require(type(turn) is int and turn >= 0, f"事件 {i} 的 turn 须为非负整数")

    _require(isinstance(case.get("checks"), list) and case["checks"], "checks 须为非空数组")
    ids = set()
    for i, rule in enumerate(case["checks"], 1):
        _require(isinstance(rule, dict) and text(rule.get("id")) and text(rule.get("label")),
                 f"规则 {i} 缺少 id 或 label")
        key, kind = rule["id"], rule.get("kind")
        _require(key not in ids, f"规则 id 重复：{key}")
        ids.add(key)
        _require(text(kind) and (kind in _FIELDS or kind == "judge"), f"{key} 的 kind 无效")
        # Custom judge callbacks may read their own metadata.
        if kind != "judge":
            extra = rule.keys() - _COMMON - _FIELDS[kind]
            if extra:
                raise ValueError(f"{key} 有未知的 {kind} 字段 {min(extra)}")
        if "owner" in rule:
            _require(text(rule["owner"]), f"{key} 的 owner 须为非空字符串")
        weight = rule.get("weight", 1)
        _require(type(weight) is int and weight > 0, f"{key} 的 weight 须为正整数")
        for flag in ("required", "critical"):
            _require(type(rule.get(flag, False)) is bool, f"{key} 的 {flag} 须为布尔值")
        if "all" in rule:
            _require(kind == "before" and type(rule["all"]) is bool,
                     f"{key} 的 all 仅适用于 before，须为布尔值")
        if "whole_token" in rule:
            _require(kind == "contains" and type(rule["whole_token"]) is bool,
                     f"{key} 的 whole_token 仅适用于 contains，须为布尔值")
        if kind == "chain":
            validate_chain(rule)
            continue
        if kind == "judge":
            _require(text(rule.get("rubric")), f"{key} 缺少 rubric")
            continue
        for field in (("where", "then") if kind in ("same", "before") else ("where",)):
            _require(selector(rule.get(field)),
                     f"{key} 的 {field} 须为含有效字段路径的非空对象")
        if kind in ("same", "contains", "equals", "at_least"):
            _require(valid_path(rule.get("path")), f"{key} 缺少有效 path")
        if kind in ("equals", "contains", "count", "at_least"):
            _require("value" in rule, f"{key} 缺少 value")
        if kind == "at_least":
            _require(type(rule["value"]) in (int, float), f"{key} 需要数值下限")
        if kind == "count":
            _require(type(rule["value"]) is int and rule["value"] >= 0, f"{key} 需要非负整数 value")
        if kind == "contains":
            _require(text(rule["value"]), f"{key} 需要非空字符串 value")
    return case


def index_cases(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("每个版本需提供非空用例数组")
    index = {}
    for row in rows:
        case = validate_case(row)
        if case["id"] in index:
            raise ValueError(f"用例编号重复 {case['id']}")
        index[case["id"]] = case
    return index


def _select(events, fields):
    hits, gaps = [], []
    for i, event in enumerate(events, 1):
        match = matches(event, fields)
        if match:
            hits.append(i)
        elif match is None:
            gaps.append(i)
    return hits, gaps


def _judge(case, rule, judge, en):
    if judge is None:
        return None, "No judge configured" if en else "未配置语义裁判", []
    try:
        result = judge(deepcopy(case), deepcopy(rule))
        answer = verdict(result, len(case["events"]))
        return answer["pass"], answer["reason"], answer["evidence"]
    except Exception:
        return None, "Judge call failed or returned an invalid verdict" if en else "裁判调用失败或返回格式错误", []


def _display(*values):
    """Quote strings in mixed-type comparisons so "1" remains distinct from 1."""
    mixed = len({type(v) for v in values}) > 1
    return [(json.dumps(v, ensure_ascii=False) if mixed and isinstance(v, str) else str(v))[:80]
            for v in values]


def _token_pattern(target):
    left = r"(?<![\w.+−-])" if target[0].isdigit() else r"(?<!\w)"
    right = r"(?!\w|\.\d)" if target[-1].isdigit() else r"(?!\w)"
    return re.compile(left + re.escape(target) + right, re.ASCII)


def _can_match_alone(event, selector, other):
    """Filling a gap must leave at least one field of the other selector unforced."""
    return any(not equal(fixed(selector, field, read(event, field)), target)
               for field, target in other.items())


def _before(events, rule, complete, en):
    """Bound the order under every possible assignment of missing selector fields."""
    where, then = rule["where"], rule["then"]
    require_all = rule.get("all", False)
    hits, gaps = _select(events, where)
    others, other_gaps = _select(events, then)
    refs = (hits[-1:] if require_all else hits[:1]) + others[:1]
    if require_all and hits and others and hits[-1] >= others[0]:
        reason = (f"Event #{hits[-1]} did not precede #{others[0]}" if en
                  else f"事件 #{hits[-1]} 未早于事件 #{others[0]}")
        return False, reason, refs
    if complete:
        if not (hits or gaps):
            return False, "Prerequisite event missing" if en else "缺少前置事件", refs
        if not (others or other_gaps):
            return False, "Follow-up event missing" if en else "缺少后续事件", refs

        # A single known match on each side establishes existence. Only gaps
        # capable of reversing the order can still affect this decision.
        if hits and others:
            latest = max(hits[-1:] + gaps[-1:]) if require_all else hits[0]
            first = min(others[:1] + other_gaps[:1])
            # One gap can lie on both boundaries but cannot take conflicting values.
            if latest < first or (latest == first and exclusive(where, then)):
                a, b = refs
                return True, f"Event #{a} must precede #{b}" if en else f"前置事件 #{a} 应早于后续事件 #{b}", refs

        earliest = hits[-1] if require_all and hits else min(hits[:1] + gaps[:1])
        latest_followup = others[0] if others else other_gaps[-1]
        if earliest >= latest_followup:
            reason = (f"No valid order even with missing fields (#{earliest}, #{latest_followup})" if en
                      else f"事件 #{earliest} 无法早于事件 #{latest_followup}")
            return False, reason, [earliest, latest_followup]

        # A possible first step cannot itself force a follow-up. With all=true
        # the follow-up must also be possible without another prerequisite.
        if require_all and not others:
            latest_followup = next((i for i in reversed(other_gaps)
                                    if _can_match_alone(events[i - 1], then, where)), 0)
        can_start = bool(hits) and refs[0] < latest_followup
        if not can_start and not (require_all and hits):
            can_start = any(i < latest_followup and _can_match_alone(events[i - 1], where, then)
                            for i in gaps)
        if not can_start:
            reason = ("The steps cannot match in strict order" if en else "两步无法分别按严格先后顺序命中")
            return False, reason, sorted(set(refs + gaps + other_gaps))
    reason = "Cannot determine event order" if en else "无法确定事件顺序"
    return None, reason, sorted(set(refs + gaps + other_gaps))


def _check(case, rule, judge, en):
    events, kind = case["events"], rule["kind"]
    if not events:
        return None, "No events to verify" if en else "轨迹为空，无法核验", []
    complete = case.get("complete", True)
    if kind == "judge":
        if not complete:
            return None, "Cannot judge an incomplete trace" if en else "轨迹不完整，无法判读", []
        return _judge(case, rule, judge, en)

    if kind == "chain":
        return check_chain(events, rule, complete, en=en)
    if kind == "before":
        return _before(events, rule, complete, en)
    hits, gaps = _select(events, rule["where"])
    uncertain = not complete or bool(gaps)
    if kind in ("exists", "absent", "count"):
        expected = {"exists": "at least 1" if en else "至少 1", "absent": 0, "count": rule.get("value")}[kind]
        if uncertain and (not hits or (kind == "count" and len(hits) <= expected)):
            possible = sorted(hits + gaps)
            if kind == "count" and complete and len(possible) < expected:
                reason = (f"Expected {expected} matches, at most {len(possible)} possible" if en
                          else f"预期 {expected} 次，最多匹配 {len(possible)} 次")
                return False, reason, possible
            reason = (f"Confirmed matches: {len(hits)}. Trace or matching fields incomplete" if en
                      else f"已匹配 {len(hits)} 次，轨迹或匹配字段不完整")
            return None, reason, possible
        passed = bool(hits) if kind == "exists" else len(hits) == expected
        reason = (f"Expected {expected}, found {len(hits)}" if en
                  else f"预期 {expected} 次，实际匹配 {len(hits)} 次")
        return passed, reason, hits

    if kind == "same":
        others, other_gaps = _select(events, rule["then"])
        refs = hits[:1] + others[:1]
        if complete and (not hits and not gaps or not others and not other_gaps):
            return False, "One side of the comparison is missing" if en else "缺少比对事件", refs
        if (not complete or not hits or not others
                or gaps and gaps[0] < hits[0] or other_gaps and other_gaps[0] < others[0]):
            reason = "Cannot identify the first match" if en else "首个匹配事件无法确定"
            return None, reason, sorted(set(refs + gaps + other_gaps))
        path = rule["path"]
        x, y = (read(events[n - 1], path) for n in refs)
        if not nonempty(x) or not nonempty(y):
            return None, f"{path} is missing or empty" if en else f"{path} 缺失或为空，无法比对", refs
        first, second = _display(x, y)
        reason = f"Values of {path} are {first} and {second}" if en else f"{path} 的两次取值为 {first} 和 {second}"
        return equal(x, y), reason, refs

    path, target = rule["path"], rule["value"]
    if kind == "at_least":
        for i in hits:
            actual = read(events[i - 1], path)
            if type(actual) not in (int, float):
                uncertain = True
            elif actual < target:
                reason = (f"Event #{i} has {path} = {actual}, below {target}" if en
                          else f"事件 #{i} 的 {path} 为 {actual}，低于 {target}")
                return False, reason, [i]
        if uncertain or not hits:
            reason = f"Insufficient numeric evidence for {path}" if en else f"缺少可核验的 {path} 数值"
            return None, reason, sorted(hits + gaps)
        reason = (f"All matched values of {path} are at least {target} (n={len(hits)})" if en
                  else f"{len(hits)} 条记录的 {path} 均不低于 {target}")
        return True, reason, hits

    token = _token_pattern(target) if rule.get("whole_token") else None
    values = []
    for i in hits:
        actual = read(events[i - 1], path)
        if actual is MISSING or (kind == "contains" and not isinstance(actual, (str, list))):
            uncertain = True
            continue
        if kind == "equals":
            matched = equal(actual, target)
        elif token and isinstance(actual, str):
            matched = token.search(actual)
        else:
            matched = target in actual
        if matched:
            return True, f"{path} matched in event #{i}" if en else f"事件 #{i} 的 {path} 符合预期", [i]
        if len(values) < 3:
            values.append(actual)
    if uncertain or not hits:
        reason = f"Insufficient evidence for {path}" if en else f"缺少可核验的 {path} 证据"
        return None, reason, sorted(hits + gaps)
    if kind == "equals":
        op = "equal" if en else "等于"
    elif token:
        op = "contain the whole token" if en else "包含独立词项"
    else:
        op = "contain" if en else "包含"
    expected, *observed = _display(target, *values)
    if en:
        return False, f"Expected {path} to {op} {expected}, got {', '.join(observed)}", hits
    return False, f"{path} 应{op} {expected}，实际为 {'、'.join(observed)}", hits


def evaluate(case, judge=None, *, lang="zh"):
    """Return a diagnostic score and a separate release decision for one case."""
    return score_validated(validate_case(case), judge, lang=lang)


def score_validated(case, judge, *, lang="zh"):
    """Score a normalized case, retaining an independent copy of rule evidence."""
    _require(lang in ("zh", "en"), "lang 须为 zh 或 en")
    checks = []
    for rule in case["checks"]:
        item = {"required": True, "critical": False, "weight": 1, **deepcopy(rule)}
        passed, reason, evidence = _check(case, item, judge, lang == "en")
        status = "unknown" if passed is None else "pass" if passed else "fail"
        checks.append({**item, "status": status, "reason": reason, "evidence": evidence})

    failed = [item for item in checks if item["status"] == "fail"]
    if any(item["critical"] for item in failed):
        return {"status": "critical", "score": 0, "checks": checks}
    if not case.get("complete", True):
        return {"status": "unknown", "score": None, "checks": checks}
    unknown = any(item["status"] == "unknown" for item in checks)
    required_failure = any(item["required"] for item in failed)
    status = "fail" if required_failure else "unknown" if unknown else "pass"
    total = sum(item["weight"] for item in checks)
    earned = total - sum(item["weight"] for item in failed)
    return {"status": status, "score": None if unknown else round(100 * earned / total, 2), "checks": checks}
