"""Replay teacher-forced next-token scores using only the standard library."""

import math
import re

from .inputs import invalid, validate_json


def _label(value):
    return isinstance(value, str) and value and value == value.strip()


def _loss(segment, lang):
    fields = segment.keys() - {"id", "group"}
    if fields == {"logprobs"}:
        values = segment["logprobs"]
        if (isinstance(values, list) and values
                and all(type(item) in (float, int) and item <= 0 for item in values)):
            return len(values), math.fsum(-item for item in values)
    elif fields == {"tokens", "nll_nats"}:
        count, nll = segment["tokens"], segment["nll_nats"]
        if type(count) is int and count > 0 and type(nll) in (float, int) and nll >= 0:
            return count, nll
    raise invalid(lang, "Provide nonpositive logprobs or positive token count and nonnegative total nll_nats.",
                  "每段须提供非正的逐 token 对数概率 logprobs，或正整数 tokens 和非负的总损失 nll_nats")


def _summary(rows):
    tokens = sum(count for count, _ in rows)
    nll = math.fsum(value for _, value in rows)
    loss = nll / tokens
    return {"segments": len(rows), "tokens": tokens, "nll_nats": nll,
            "loss_nats": loss, "perplexity": math.exp(loss)}


def perplexity(data, *, lang="zh"):
    """Compute exp(total NLL / scored tokens), including independent group totals.

    Each segment provides natural log probabilities of the *reference* tokens
    or their summed negative log likelihood and count. Only include scored
    positions. The caller supplies the corpus digest and context protocol.
    """
    validate_json(data, lang=lang)
    labels = ("model", "tokenizer", "sha256", "context")
    if (not isinstance(data, dict) or data.keys() != {*labels, "segments"}
            or not all(_label(data[key]) for key in labels)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", data["sha256"])):
        raise invalid(lang, "Expected model, tokenizer, corpus sha256, context and segments.",
                      "请提供模型 model、分词器 tokenizer、语料 sha256、上下文协议 context 和分段 segments")
    segments = data["segments"]
    if not isinstance(segments, list) or not segments:
        raise invalid(lang, "Provide at least one scored segment.", "至少需要一个有有效预测的文本段")

    groups = {}
    seen = set()
    rows = []
    try:
        for segment in segments:
            if (not isinstance(segment, dict) or not _label(segment.get("id"))
                    or not _label(segment.get("group")) or segment["id"] in seen):
                raise invalid(lang, "Each segment requires a unique id and a group.",
                              "每个文本段须有唯一 id 和分组 group")
            seen.add(segment["id"])
            row = _loss(segment, lang)
            rows.append(row)
            groups.setdefault(segment["group"], []).append(row)
        return {**data, **_summary(rows),
                "groups": [{"name": name, **_summary(items)} for name, items in groups.items()]}
    except OverflowError as exc:
        raise invalid(lang, "Likelihood or perplexity exceeds the numeric range.",
                      "似然或困惑度超出数值范围") from exc
