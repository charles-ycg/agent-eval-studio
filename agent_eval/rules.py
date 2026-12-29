"""Evaluate a single recorded run. Evidence numbers are one-based trace positions."""

import json
import re
from sys import float_info
from copy import deepcopy

from .adapters import normalize_case
from .chain import check_chain, validate_chain
from .inputs import InputError, equal, invalid, validate_json, verdict
from .model_data import best_option, grade, validate_answer
from .selectors import MISSING, exclusive, fixed, matches, nonempty, path as valid_path, read, selector, text

VERDICT_FIELDS = ("status", "reason", "evidence")
_COMMON = {"id", "label", "kind", "owner", "weight", "required", "critical"}
_FIELDS = {
    "exists": {"where"},
    "absent": {"where"},
    "count": {"where", "value"},
    "before": {"where", "then", "all"},
    "same": {"where", "then", "path"},
    "contains": {"where", "path", "value", "whole_token"},
    "equals": {"where", "path", "value"},
    "model_answer": {"where", "metric", "value", "options"},
    "at_least": {"where", "path", "value"},
    "chain": {"key", "steps", "same_fields"},
}


def validate_usage(usage, *, lang="zh"):
    def require(condition, english, chinese):
        if not condition:
            raise invalid(lang, english, chinese)

    require(isinstance(usage, dict), "usage must be an object.", "usage 须为对象")
    for name, value in usage.items():
        if name in ("duration_ms", "cost_usd"):
            require(type(value) in (int, float) and 0 <= value <= float_info.max,
                    f"usage.{name} must be a finite nonnegative number.", f"usage.{name} 须为非负有限数字")
        elif name in ("model_calls", "input_tokens", "output_tokens"):
            require(type(value) is int and value >= 0,
                    f"usage.{name} must be a nonnegative integer.", f"usage.{name} 须为非负整数")
        else:
            raise invalid(lang, "Use only duration_ms, cost_usd, model_calls, input_tokens and output_tokens in usage.",
                          f"usage 未知的用量字段 {name}")


def validate_case(case, *, lang="zh"):
    """Normalize and validate before dispatching any model judge."""
    def require(condition, english, chinese):
        if not condition:
            raise invalid(lang, english, chinese)

    case = normalize_case(case, lang=lang)
    validate_json(case, lang=lang)
    for field in ("id", "title", "group"):
        require(text(case.get(field)), f"{field} must be a nonempty string.", f"用例 {field} 须为非空字符串")
    if "scenario_id" in case:
        require(text(case["scenario_id"]), "scenario_id must be a nonempty string.", "scenario_id 须为非空字符串")
    if "trial" in case:
        require(type(case["trial"]) is int and case["trial"] > 0,
                "trial must be a positive integer.", "trial 须为正整数")
    validate_usage(case.get("usage", {}), lang=lang)
    require(type(case.get("complete", True)) is bool, "complete must be a boolean.", "complete 须为布尔值")
    require(isinstance(case.get("events"), list), "events must be an array.", "events 须为数组")
    for i, event in enumerate(case["events"], 1):
        if not isinstance(event, dict) or not text(event.get("type")) or not text(event.get("name")):
            raise invalid(lang, f"Event {i} needs nonempty type and name strings.", f"事件 {i} 缺少 type 或 name")
        if "agent" in event and not text(event["agent"]):
            raise invalid(lang, f"Event {i} needs a nonempty agent string.", f"事件 {i} 的 agent 无效")
        if not isinstance(event.get("data", {}), dict):
            raise invalid(lang, f"Event {i} data must be an object.", f"事件 {i} 的 data 须为对象")
        turn = event.get("turn", 1)
        if type(turn) is not int or turn < 0:
            raise invalid(lang, f"Event {i} turn must be a nonnegative integer.", f"事件 {i} 的 turn 须为非负整数")

    require(isinstance(case.get("checks"), list) and case["checks"],
            "checks must be a nonempty array.", "checks 须为非空数组")
    ids = set()
    for i, rule in enumerate(case["checks"], 1):
        require(isinstance(rule, dict) and text(rule.get("id")) and text(rule.get("label")),
                f"Check {i} needs nonempty id and label strings.", f"规则 {i} 缺少 id 或 label")
        key, kind = rule["id"], rule.get("kind")
        require(key not in ids, f"Duplicate check ID at check {i}. Use a unique id per check.", f"规则 id 重复：{key}")
        ids.add(key)
        require(text(kind) and (kind in _FIELDS or kind == "judge"),
                f"Check {i} needs a supported kind, such as exists or equals.", f"{key} 的 kind 无效")
        # Custom judge metadata must survive the round trip through a scored report.
        if kind == "judge":
            for field in VERDICT_FIELDS:
                require(field not in rule, f"Remove {field} from check {i}. It is reserved for scoring results.",
                        f"{key} 的 {field} 是评分结果保留字段")
        else:
            extra = rule.keys() - _COMMON - _FIELDS[kind]
            if extra:
                allowed = ", ".join(sorted(_COMMON | _FIELDS[kind]))
                raise invalid(lang, f"Check {i} has an unsupported field for {kind}. Use only {allowed}.",
                              f"{key} 有未知的 {kind} 字段 {min(extra)}")
        if "owner" in rule:
            require(text(rule["owner"]), f"Check {i} owner must be a nonempty string.", f"{key} 的 owner 须为非空字符串")
        weight = rule.get("weight", 1)
        require(type(weight) is int and weight > 0,
                f"Check {i} weight must be a positive integer.", f"{key} 的 weight 须为正整数")
        for flag in ("required", "critical"):
            require(type(rule.get(flag, False)) is bool,
                    f"Check {i} {flag} must be a boolean.", f"{key} 的 {flag} 须为布尔值")
        if "all" in rule:
            require(kind == "before" and type(rule["all"]) is bool,
                    f"Check {i} can use all only as a boolean for before.",
                    f"{key} 的 all 仅适用于 before，须为布尔值")
        if "whole_token" in rule:
            require(kind == "contains" and type(rule["whole_token"]) is bool,
                    f"Check {i} can use whole_token only as a boolean for contains.",
                    f"{key} 的 whole_token 仅适用于 contains，须为布尔值")
        if kind == "chain":
            validate_chain(rule, lang=lang)
            continue
        if kind == "judge":
            require(text(rule.get("rubric")), f"Check {i} needs a nonempty rubric.", f"{key} 缺少 rubric")
            continue
        if kind == "model_answer":
            require(isinstance(rule.get("where"), dict) and rule["where"].keys() == {"type", "turn"}
                    and rule["where"]["type"] == "answer"
                    and type(rule["where"].get("turn")) is int and rule["where"]["turn"] > 0,
                    f"Check {i} must select an answer and its turn.", f"检查项 {i} 需要明确答复类型和轮次")
            metric = "choice" if rule.get("metric") == "choice_likelihood" else rule.get("metric")
            require(validate_answer(metric, rule.get("value"), rule.get("options")),
                    f"Check {i} needs a valid metric and reference answer.", f"检查项 {i} 需要有效的判分方式与参考答案")
        for field in (("where", "then") if kind in ("same", "before") else ("where",)):
            require(selector(rule.get(field)),
                    f"Check {i} needs a nonempty {field} object with valid field paths.",
                    f"{key} 的 {field} 须为含有效字段路径的非空对象")
        if kind in ("same", "contains", "equals", "at_least"):
            require(valid_path(rule.get("path")), f"Check {i} needs a valid path.", f"{key} 缺少有效 path")
        if kind in ("equals", "contains", "count", "at_least"):
            require("value" in rule, f"Check {i} needs a value.", f"{key} 缺少 value")
        if kind == "at_least":
            require(type(rule["value"]) in (int, float), f"Check {i} needs a numeric value.", f"{key} 需要数值下限")
        if kind == "count":
            require(type(rule["value"]) is int and rule["value"] >= 0,
                    f"Check {i} needs a nonnegative integer value.", f"{key} 需要非负整数 value")
        if kind == "contains":
            require(text(rule["value"]), f"Check {i} needs a nonempty string value.", f"{key} 需要非空字符串 value")
    return case


def index_cases(rows, *, lang="zh"):
    if not isinstance(rows, list) or not rows:
        raise invalid(lang, "Provide a nonempty cases array for each variant.", "每个版本需提供非空用例数组")
    index = {}
    for position, row in enumerate(rows, 1):
        try:
            case = validate_case(row, lang=lang)
        except InputError as exc:
            raise InputError(f"Case {position} - {exc}") from None
        if case["id"] in index:
            raise invalid(lang, f"Duplicate case ID at position {position}. Use a unique id per case.",
                          f"用例编号重复 {case['id']}")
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
    if kind == "model_answer":
        if uncertain:
            return None, "Incomplete response" if en else "答复不完整", sorted(hits + gaps)
        if len(hits) != 1:
            return False, "Expected one final answer" if en else "应有且仅有一条最终答复", hits
        data = events[hits[0] - 1].get("data", {})
        metric = rule["metric"]
        if metric == "choice_likelihood":
            metric = "choice"
            try:
                answer = best_option(data.get("option_logprobs"), rule["options"])
            except InputError:
                return None, "Missing or invalid data.option_logprobs" if en else "data.option_logprobs 缺失或无效", hits
            if answer is None:
                return None, "Tied options" if en else "最高分并列", hits
        else:
            answer = data.get("text")
            if not isinstance(answer, str):
                return None, "Missing answer text" if en else "缺少答复文本", hits
        status, _ = grade(metric, rule["value"], answer, rule.get("options"))
        reason = {"correct": ("Correct", "答对"), "wrong": ("Wrong answer", "答案错误"),
                  "invalid": ("Invalid answer format", "答复格式无效")}[status]
        return status == "correct", reason[0 if en else 1], hits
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
    return score_validated(validate_case(case, lang=lang), judge, lang=lang)


def score_validated(case, judge, *, lang="zh"):
    """Score a normalized case, retaining an independent copy of rule evidence."""
    if lang not in ("zh", "en"):
        raise ValueError("lang 须为 zh 或 en")
    checks = []
    for rule in case["checks"]:
        item = {"required": True, "critical": False, "weight": 1, **deepcopy(rule)}
        passed, reason, evidence = _check(case, item, judge, lang == "en")
        status = "unknown" if passed is None else "pass" if passed else "fail"
        checks.append({**item, "status": status, "reason": reason, "evidence": evidence})
    return _decision(checks, case.get("complete", True))


def _decision(checks, complete):
    """Combine recorded verdicts without running any check."""
    failed = [item for item in checks if item["status"] == "fail"]
    if any(item["critical"] for item in failed):
        return {"status": "critical", "score": 0, "checks": checks}
    if not complete:
        return {"status": "unknown", "score": None, "checks": checks}
    unknown = any(item["status"] == "unknown" for item in checks)
    required_failure = any(item["required"] for item in failed)
    status = "fail" if required_failure else "unknown" if unknown else "pass"
    total = sum(item["weight"] for item in checks)
    earned = total - sum(item["weight"] for item in failed)
    return {"status": status, "score": None if unknown else round(100 * earned / total, 2), "checks": checks}
