"""Strict JSON decoding and type-sensitive comparison."""
import json
import math


class InputError(ValueError):
    """A diagnostic that can be printed without disclosing any trace values."""


def invalid(lang, english, chinese):
    # Keep legacy diagnostics containing user-supplied IDs out of CLI logs.
    return InputError(english) if lang == "en" else ValueError(chinese)


def validate_json(value, *, lang="zh"):
    """Validate native SDK values without silently coercing tuples or object keys."""
    def check(item):
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise invalid(lang, "JSON object keys must be strings.", "JSON 对象的键须为字符串")
                key.encode("utf-8")
                check(child)
        elif isinstance(item, list):
            for child in item:
                check(child)
        elif isinstance(item, str):
            item.encode("utf-8")
        elif type(item) is int:
            str(item)  # Respect Python's integer conversion limit when exporting JSON.
        elif item is not None and type(item) is not bool:
            if type(item) is not float or not math.isfinite(item):
                raise invalid(lang, "Use valid JSON values and finite numbers.", "请使用有效的 JSON 值和有限数值")

    try:
        check(value)
    except (RecursionError, UnicodeError) as exc:
        raise invalid(lang, "Use UTF-8 JSON and limit nesting depth.", "数据须为可用 UTF-8 编码的 JSON") from exc


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def loads(data, *, lang="zh"):
    def invalid_number(number):
        raise invalid(lang, "Use finite JSON numbers.", f"非法 JSON 数值 {number}")

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise invalid(lang, "Remove duplicate fields in the same JSON object.", "同一对象中出现重复字段")
        return obj

    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8-sig")
    obj = json.loads(data, object_pairs_hook=unique, parse_constant=invalid_number)
    # Reject overflows (such as 1e999) and lone surrogates before any remote judge.
    validate_json(obj, lang=lang)
    return obj


def equal(a, b):
    """Compare JSON values as replayed, keeping bool, int and float distinct."""
    if isinstance(a, str):
        # A str Enum can display as "Kind.TOOL" while JSON records "tool".
        return isinstance(b, str) and str.__eq__(a, b)
    if isinstance(a, dict):
        if not isinstance(b, dict) or a.keys() != b.keys():
            return False
        for key, value in a.items():
            if not equal(value, b[key]):
                return False
        return True
    # Prompt alignment internally uses (turn, data) pairs.
    if isinstance(a, (list, tuple)):
        sequence = list if isinstance(a, list) else tuple
        if not isinstance(b, sequence) or len(a) != len(b):
            return False
        for left, right in zip(a, b):
            if not equal(left, right):
                return False
        return True
    return type(a) is type(b) and a == b


def verdict(result, event_count):
    """Validate both user-provided and HTTP judge results against the same contract."""
    if not isinstance(result, dict):
        raise ValueError("裁判须返回对象")
    validate_json(result)
    passed, reason, refs = (result.get(k) for k in ("pass", "reason", "evidence"))
    if (type(passed) is not bool or not isinstance(reason, str) or not reason.strip()
            or not isinstance(refs, list) or not refs
            or any(type(i) is not int or not 1 <= i <= event_count for i in refs)):
        raise ValueError("裁判结论或证据编号无效")
    return {"pass": passed, "reason": reason.strip(), "evidence": list(refs)}
