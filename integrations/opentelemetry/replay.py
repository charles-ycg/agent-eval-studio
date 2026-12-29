"""Replay this recipe's narrow synthetic saved-span format."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from agent_eval.inputs import loads
from integrations.opentelemetry.run import case


def exact_fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("Unexpected synthetic replay fields")
    return value


def context(raw):
    from opentelemetry.trace import SpanContext, TraceFlags, TraceState

    trace_id, span_id = raw["trace_id"], raw["span_id"]
    if (type(trace_id) is not int or not 0 < trace_id < 2**128
            or type(span_id) is not int or not 0 < span_id < 2**64):
        raise ValueError("Expected valid synthetic trace/span identifiers")
    return SpanContext(trace_id, span_id, False, TraceFlags(0), TraceState())


def link(raw):
    exact_fields(raw, ("trace_id", "span_id", "attributes"))
    exact_fields(raw["attributes"], ("demo.slot",))
    return SimpleNamespace(context=context(raw), attributes=raw["attributes"])


def span(raw):
    from opentelemetry.trace import StatusCode

    exact_fields(raw, ("name", "trace_id", "span_id", "start_time", "end_time",
                       "status", "attributes", "links", "dropped_links"))
    name = raw["name"]
    attrs = {"vote": ("demo.reader", "demo.vote"), "edit": ("demo.decision",), "review": ()}
    if not isinstance(name, str) or name not in attrs:
        raise ValueError("Unexpected recipe span name")
    exact_fields(raw["attributes"], attrs[name])
    start, end, dropped = raw["start_time"], raw["end_time"], raw["dropped_links"]
    if (any(type(v) is not int or v < 0 for v in (start, end, dropped))
            or end < start or not isinstance(raw["links"], list)
            or raw["status"] not in ("UNSET", "OK", "ERROR")):
        raise ValueError("Invalid recipe span timing, status or links")
    return SimpleNamespace(
        name=name, context=context(raw), start_time=start, end_time=end,
        status=SimpleNamespace(status_code=StatusCode[raw["status"]]),
        attributes=raw["attributes"], links=[link(row) for row in raw["links"]],
        dropped_links=dropped,
    )


def replay(path):
    """Read the saved synthetic fixture; never call capture()."""
    saved = exact_fields(loads(Path(path).read_bytes(), lang="en"), ("variants",))
    variants = saved["variants"]
    if not isinstance(variants, list) or not variants:
        raise ValueError("Expected nonempty synthetic variants")
    result = []
    seen = set()
    for item in variants:
        exact_fields(item, ("name", "spans"))
        name = item["name"]
        if (not isinstance(name, str) or name not in ("matched", "crossed", "missing", "unresolved")
                or name in seen or not isinstance(item["spans"], list)):
            raise ValueError("Invalid synthetic replay variant")
        seen.add(name)
        spans = [span(row) for row in item["spans"]]
        identities = {(s.context.trace_id, s.context.span_id) for s in spans}
        if len(identities) != len(spans):
            raise ValueError("Each span in a review needs a unique trace ID and span ID pair")
        result.append({"name": name, "cases": [case(spans)]})
    return {"variants": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved_review", type=Path)
    args = parser.parse_args()
    try:
        data = replay(args.saved_review)
    except ModuleNotFoundError as exc:
        if (exc.name or "").partition(".")[0] != "opentelemetry":
            raise
        parser.error("Install the optional SDK with python -m pip install opentelemetry-sdk==1.46.2")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(data))


if __name__ == "__main__":
    main()
