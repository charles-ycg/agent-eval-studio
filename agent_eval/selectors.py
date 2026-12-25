"""Shared strict object paths and three-valued event matching."""
from .inputs import equal

MISSING = object()


def text(value):
    return isinstance(value, str) and bool(value.strip())


def path(value):
    return text(value) and all(part.strip() for part in value.split("."))


def selector(value):
    return isinstance(value, dict) and bool(value) and all(map(path, value))


def read(event, field):
    for part in field.split("."):
        if not isinstance(event, dict) or part not in event:
            return MISSING
        event = event[part]
    return event


def fixed(fields, path, default):
    """An exact object constraint also fixes paths inside that object."""
    if path in fields:
        return fields[path]
    parent = path.rpartition(".")[0]
    while parent:
        if parent in fields:
            return read(fields[parent], path[len(parent) + 1:])
        parent = parent.rpartition(".")[0]
    return default


def exclusive(where, then):
    """Two selectors cannot both hold when an exact field or its parent conflicts."""
    return any(not equal(fixed(left, field, target), target)
               for left, right in ((where, then), (then, where)) for field, target in right.items())


def matches(event, fields):
    """A known mismatch rules out the event even if another field is missing."""
    known = True
    for field, expected in fields.items():
        value = read(event, field)
        if value is MISSING:
            known = None
        elif not equal(value, expected):
            return False
    return known


def nonempty(value):
    return (value is not MISSING and value is not None
            and (not isinstance(value, str) or bool(value.strip()))
            and (not isinstance(value, (list, dict)) or bool(value)))
