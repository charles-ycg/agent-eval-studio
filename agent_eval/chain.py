"""Ordered handoffs within each correlation key, independent of other requests."""
import json
from collections import Counter

from .inputs import InputError, equal
from .selectors import MISSING, exclusive, fixed, matches, nonempty, path, read, selector, text


def validate_chain(rule, *, lang="zh"):
    steps = rule.get("steps")
    fields = rule.get("same_fields", [])
    name = rule["id"]
    if not path(rule.get("key")) or not isinstance(steps, list) or len(steps) < 2:
        if lang == "en":
            raise InputError("A chain check needs a valid key path and at least two steps.")
        raise ValueError(f"{name} 需要关联字段 key 和至少两个步骤")
    if not isinstance(fields, list) or not all(map(path, fields)) or len(set(fields)) != len(fields):
        if lang == "en":
            raise InputError("same_fields must be an array of unique field paths.")
        raise ValueError(f"{name} 的 same_fields 须为不重复的字段路径数组")
    seen = set()
    for step in steps:
        if (not isinstance(step, dict) or step.keys() - {"where", "expect"}
                or not selector(step.get("where")) or "expect" in step and not selector(step["expect"])):
            if lang == "en":
                raise InputError("Each chain step needs a where selector and may include an expect selector.")
            raise ValueError(f"{name} 每步须有 where，可附加 expect")
        signature = json.dumps(step["where"], sort_keys=True)
        if signature in seen:
            if lang == "en":
                raise InputError("Use a different where selector for each chain step.")
            raise ValueError(f"{name} 各步骤须用不同的 where")
        seen.add(signature)


def _same_value(event, field, step):
    # A missing observation remains a gap, but any valid completion must satisfy expect.
    value = read(event, field)
    return fixed(step.get("expect", {}), field, MISSING) if value is MISSING else value


def _group_constraints(steps, key, fields):
    """Every completed group must satisfy every step on its key and shared fields."""
    shared = (key, *fields)
    unbound = object()
    required = {}
    for step in steps:
        where, expect = step["where"], step.get("expect", {})
        if exclusive(where, expect):
            return None
        for name, target in (*where.items(), *expect.items()):
            if name.startswith(key + "."):
                return None  # The key must be a scalar.
            clause = {name: target}
            projected = clause.copy() if any(name.startswith(p + ".") for p in fields) else {}
            for field in shared:
                value = fixed(clause, field, unbound)
                if value is unbound:
                    continue
                if not nonempty(value) or field == key and not (text(value) or type(value) is int):
                    return None
                projected[field] = value
            if exclusive(required, projected):
                return None
            required.update(projected)
    return required


def _signature(value):
    """Hash nested JSON using the same type distinctions as equal()."""
    if isinstance(value, dict):
        return dict, frozenset((k, _signature(v)) for k, v in value.items())
    if isinstance(value, list):
        return list, tuple(map(_signature, value))
    return (str if isinstance(value, str) else type(value)), value


def _ordered_counts(rows, width, field_count):
    """Each known demand needs a distinct earlier event, possibly missing fields."""
    partial = any(len(values) < field_count for _, _, values, _ in rows)
    if partial and field_count > 1:
        # A missing field cannot erase a conflict in another observed field.
        for field in {f for _, _, values, _ in rows for f in values}:
            column = [(key, steps, {field: v[field]} if field in v else {}, False)
                      for key, steps, v, _ in rows]
            if _ordered_counts(column, width, 1) is False:
                return False
    waiting, keyed = Counter(), Counter()
    for ident, steps, observed, _ in rows:
        index, = steps
        fields = _signature(observed) if len(observed) == field_count else None
        if width == 2 and not partial:
            # Complete keyed pairs were removed. Reserve anonymous requests for keyed receipts.
            if index == 0 and ident is not None:
                keyed[fields] += 1
                continue
            if index == 1 and ident is None and keyed[fields]:
                keyed[fields] -= 1
                continue
        if index and fields is not None:
            source = fields if waiting[index, fields] else None
            if not waiting[index, source]:
                return False
            waiting[index, source] -= 1
        if index + 1 < width:
            waiting[index + 1, fields] += 1
    if partial or width > 2 and any(ident is not None for ident, *_ in rows):
        return None
    return not any(waiting.values()) and not any(keyed.values())


def _can_complete(rows, steps, fields, ambiguous, *, has_chain):
    """Replay possible group assignments in order, keeping a key bound once seen."""
    width = len(steps)
    optional_only = all(optional for _, _, _, optional in rows)
    if optional_only:
        if has_chain:
            return True
        # One ordered subsequence suffices. With known keys and fields, scan each group once.
        progress = Counter()
        for ident, options, observed, _ in rows:
            if ident is None or len(observed) < len(fields):
                break
            group = ident, _signature(observed)
            if progress[group] in options:
                progress[group] += 1
                if progress[group] == width:
                    return True
        else:
            return False
    elif not ambiguous:
        ordered = _ordered_counts(rows, width, len(fields))
        if ordered is not None:
            return ordered
    groups, owners = [], {}
    # Limit speculative work on ambiguous traces. Exhausting the budget proves nothing.
    remaining = 65_536 + 8 * len(rows)

    def choices(row):
        nonlocal remaining
        ident, options, observed, optional = row
        if optional:
            remaining -= 1
            yield True
        if optional_only and groups:
            targets = (0,)
        elif ident in owners:
            targets = (owners[ident],)
        elif options == {0}:
            targets = (len(groups),)
        else:
            targets = range(len(groups) + (0 in options))
        for j in targets:
            remaining -= 1
            if remaining < 0:
                return
            new = j == len(groups)
            prev = (0, None, {}) if new else groups[j]
            index, key, known = prev
            if index not in options or ident is not None and key is not None and key != ident:
                continue
            if any(f in known and not equal(v, known[f]) for f, v in observed.items()):
                continue
            if new:
                groups.append(prev)
            if key is None and ident is not None:
                owners[ident] = j
            groups[j] = (index + 1, ident if key is None else key, known | observed)
            yield True
            groups[j] = prev
            if key is None and ident is not None:
                del owners[ident]
            if new:
                groups.pop()

    # Iterators undo each choice on resume. The stack is linear in the trace length.
    stack = [choices(rows[0])]
    while stack:
        advanced = next(stack[-1], False)
        if remaining < 0:
            return None
        if not advanced:
            stack.pop()
        elif len(stack) < len(rows):
            stack.append(choices(rows[len(stack)]))
        elif groups and all(index == width for index, _, _ in groups):
            return True
    return False


def check_chain(events, rule, complete, *, en=False):
    """Require one occurrence per step and key. Never join unrelated observations."""
    steps, key = rule["steps"], rule["key"]
    chains, values = {}, {}
    gaps, evidence = [], []
    fields = rule.get("same_fields", [])
    pending = {}
    bad_prefix = False
    certain, ambiguous = [0] * len(steps), [0] * len(steps)
    for n, event in enumerate(events, 1):
        hits = [matches(event, step["where"]) for step in steps]
        if all(match is False for match in hits):
            continue
        ident = read(event, key)
        valid_key = text(ident) or type(ident) is int
        # A possible additional match cannot erase a confirmed step.
        confirmed = hits.count(True)
        index = hits.index(True) if confirmed == 1 else None
        # A wrong recipient can be observed even without a correlation key.
        if index is not None:
            if None in hits:
                gaps.append(n)
            certain[index] += 1
            if index and certain[index] > certain[index - 1] + ambiguous[index - 1]:
                bad_prefix = True
            for field, expected in steps[index].get("expect", {}).items():
                actual = read(event, field)
                if actual is MISSING:
                    gaps.append(n)
                elif not equal(actual, expected):
                    earlier = chains.get(ident, {}) if valid_key else {}
                    reason = (f"{field} in event #{n} does not match step {index + 1}" if en
                              else f"事件 #{n} 的 {field} 与步骤 {index + 1} 的预期不符")
                    return False, reason, [*earlier.values(), n]
        if index is None or not valid_key:
            gaps.append(n)
            if complete or confirmed > 1:
                options = {i for i, hit in enumerate(hits)
                           if (hit is True or not confirmed and hit is None)
                           and matches(event, steps[i].get("expect", {})) is not False}
                if not options and not confirmed:
                    continue
                step = steps[next(iter(options))] if len(options) == 1 else {}
                observed = {f: v for f in fields if nonempty(v := _same_value(event, f, step))}
                ident = ident if valid_key else None
                pending[n] = (ident, options, observed, not confirmed)
                if index is None:
                    for i in options:
                        ambiguous[i] += 1
            continue
        chain = chains.setdefault(ident, {})
        if index in chain:
            reason = f"Step {index + 1} repeated for the same {key}" if en else f"同一 {key} 的步骤 {index + 1} 重复"
            return False, reason, [chain[index], n]
        if chain and index < (last := next(reversed(chain))):
            reason = (f"Step {index + 1} must precede step {last + 1}" if en
                      else f"步骤 {index + 1} 应早于步骤 {last + 1}")
            return False, reason, [chain[last], n]
        chain[index] = n
        evidence.append(n)
        for field in fields:
            value = _same_value(event, field, steps[index])
            if not nonempty(value):
                gaps.append(n)
                continue
            previous, pos = values.setdefault((ident, field), (value, n))
            if not equal(value, previous):
                if read(event, field) is MISSING or read(events[pos - 1], field) is MISSING:
                    reason = (f"Events #{pos} and #{n} cannot agree on the required {field} for the same {key}" if en
                              else f"同一 {key} 下，事件 #{pos} 与 #{n} 的 {field} 无法同时满足预期并保持一致")
                else:
                    reason = (f"{field} differs between events #{pos} and #{n} for the same {key}" if en
                              else f"同一 {key} 下，事件 #{pos} 与 #{n} 的 {field} 不一致")
                return False, reason, [pos, n]

    fixed_key = None
    if complete and gaps:
        required = _group_constraints(steps, key, fields)
        if required is None:
            reason = "Incompatible handoff requirements" if en else "交接步骤的约束无法同时满足"
            return False, reason, sorted(set(evidence + gaps))
        if required:
            fixed_key = required.get(key)
            refs = sorted(evidence + list(pending))
            for n in refs:
                event = events[n - 1]
                observed = {f: v for f in fields if nonempty(v := read(event, f))}
                ident = read(event, key)
                if text(ident) or type(ident) is int:
                    observed[key] = ident
                if exclusive(observed, required):
                    if n in pending and pending[n][3]:
                        del pending[n]
                        continue
                    reason = (f"Event #{n} conflicts with required handoff fields" if en
                              else f"事件 #{n} 与交接步骤的必需字段约束冲突")
                    return False, reason, refs
                if fixed_key is not None and n in pending:
                    pending[n] = (fixed_key, *pending[n][1:])

    possible = set()
    for n, (ident, options, _, optional) in pending.items():
        possible.update((ident, i) for i in options)
        known = chains.get(ident, {})
        if not optional and options.issubset(known):
            reason = (f"Event #{n} has no compatible unused step for {key}" if en
                      else f"事件 #{n} 在同一 {key} 下没有可用的匹配步骤")
            return False, reason, sorted([n, *(known[i] for i in options)])

    if complete and possible:
        needed = max(1, len(chains), max(certain))
        for i, count in enumerate(certain):
            upper = count + ambiguous[i]
            if upper < needed:
                reason = (f"At least {needed} groups, but step {i + 1} has at most {upper} events" if en
                          else f"至少有 {needed} 组交接，步骤 {i + 1} 最多只有 {upper} 条事件")
                return False, reason, sorted(set(evidence + gaps))

    if complete:
        if not chains and not pending:
            return False, "No matching handoff steps found" if en else "未找到约定的交接步骤", sorted(set(gaps))
        has_chain = False
        for ident, known in chains.items():
            if len(known) == len(steps):
                has_chain = True
                continue
            for i in range(len(steps)):
                if i not in known and (ident, i) not in possible and (None, i) not in possible:
                    reason = f"Step {i + 1} missing for the same {key}" if en else f"同一 {key} 缺少步骤 {i + 1}"
                    return False, reason, list(known.values())
            observed = {f: values[ident, f][0] for f in fields if (ident, f) in values}
            for i, n in known.items():
                pending[n] = (ident, {i}, observed, False)
        if pending:
            refs = sorted(n for n, row in pending.items() if len(chains.get(row[0], ())) < len(steps))
            feasible = not bad_prefix and _can_complete([pending[n] for n in refs], steps, fields,
                                                        any(ambiguous) or fixed_key is not None, has_chain=has_chain)
            if feasible is None:
                reason = ("Too many possible assignments to verify within the search limit" if en
                          else "可能的配对过多，达到搜索上限，无法确认是否存在合法配对")
                return None, reason, sorted(set(gaps))
            if not feasible:
                reason = (f"Cannot match distinct events in order with consistent fields for each {key}" if en
                          else f"无法为各 {key} 组分别匹配顺序、字段均一致的独立事件")
                return False, reason, refs
    if gaps or not complete:
        reason = "Incomplete trace, correlation key or step data" if en else "轨迹、关联字段或步骤信息不足"
        return None, reason, sorted(set(gaps)) or evidence
    reason = (f"All {len(steps)} steps completed in order per handoff (n={len(chains)})" if en
              else f"{len(chains)} 组交接均按顺序完成，每组 {len(steps)} 步")
    return True, reason, evidence
