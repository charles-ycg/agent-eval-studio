"""Project one local OpenTelemetry review into replayable Studio events."""
import asyncio
import json

from agent_eval import experiment

READERS = ("Reader 1", "Reader 2")
CHECKS = [
    dict(id="binding", label="Each vote reaches its own editor slot", kind="chain",
         key="data.call_id", same_fields=["data.reader"],
         steps=[{"where": {"type": "dispatch"}},
                {"where": {"type": "result"}, "expect": {"agent": "Editor"}}]),
    *[dict(id=role, label=f"One vote from {role}", kind="count",
           where={"type": "dispatch", "agent": role}, value=1) for role in READERS],
    dict(id="decision", label="One veto blocks release", kind="equals",
         where={"type": "answer", "agent": "Editor"}, path="data.text", value="hold"),
]


async def capture(mode):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from opentelemetry.trace import Link

    exporter = InMemorySpanExporter()
    provider = TracerProvider(shutdown_on_exit=False)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("review")
    first_started, second_done = asyncio.Event(), asyncio.Event()

    async def read(role, vote):
        with tracer.start_as_current_span("vote", attributes={"demo.reader": role}) as span:
            if role == READERS[0]:
                first_started.set()
                await second_done.wait()
            else:
                await first_started.wait()
            span.set_attribute("demo.vote", vote)
        if role == READERS[1]:
            second_done.set()
        return span.get_span_context(), vote

    try:
        with tracer.start_as_current_span("review"):
            votes = await asyncio.gather(read(READERS[0], "yes"), read(READERS[1], "no"))
            if mode == "crossed":
                votes.reverse()
            links = [Link(ctx, {"demo.slot": slot}) for slot, (ctx, _) in zip(READERS, votes, strict=True)]
            if mode == "missing":
                links.pop()
            with tracer.start_as_current_span("edit", links=links) as editor:
                decision = "release" if all(v == "yes" for _, v in votes) else "hold"
                editor.set_attribute("demo.decision", decision)
        spans = exporter.get_finished_spans()
        if mode == "unresolved":
            return [s for s in spans if s.context != votes[1][0]]
        return spans
    finally:
        provider.shutdown()


def field(item, key, allowed):
    value = (item.attributes or {}).get(key)
    if value not in allowed:
        raise ValueError(f"Missing or unexpected value for {key}")
    return value


def case(spans):
    """Use only finished spans from one review. Never export raw span IDs or free text."""
    from opentelemetry.trace import StatusCode

    spans = tuple(spans)
    events, calls = [], {}
    votes = [s for s in spans if s.name == "vote"]
    edits = [s for s in spans if s.name == "edit"]
    if len(edits) != 1:
        raise ValueError("Provide exactly one review with one edit span")
    editor = edits[0]
    if any(s.status.status_code == StatusCode.ERROR for s in [*votes, editor]):
        raise ValueError("Handle failed operations separately before scoring votes")
    for span in sorted(votes, key=lambda s: s.end_time):
        key = (span.context.trace_id, span.context.span_id)
        if (key in calls or not span.context.is_valid or key[0] != editor.context.trace_id
                or span.end_time > editor.start_time):
            raise ValueError("Expected distinct votes completed before this edit")
        reader = field(span, "demo.reader", READERS)
        calls[key] = f"vote-{len(calls) + 1}"
        data = dict(call_id=calls[key], reader=reader, vote=field(span, "demo.vote", ("yes", "no")))
        events.append(dict(type="dispatch", name="vote", agent=reader, data=data))

    parents, gaps = [], []
    if len(editor.links) < len(READERS) or editor.dropped_links:
        gaps.append("missing")
    for link in editor.links:
        data = dict(reader=field(link, "demo.slot", READERS))
        key = (link.context.trace_id, link.context.span_id)
        if key in calls:
            data["call_id"] = calls[key]
        else:
            gaps.append("unresolved")
        events.append(dict(type="result", name="vote", agent="Editor", data=data))
        parents.append(len(events))
    answer = dict(text=field(editor, "demo.decision", ("release", "hold")), gaps=gaps)
    events.append(dict(type="answer", name="edit", agent="Editor", parents=parents, data=answer))
    return dict(id="review", title="Review a release", group="OpenTelemetry", checks=CHECKS,
                events=events, complete=not gaps)


async def main():
    modes = ("matched", "crossed", "missing", "unresolved")
    data = {"variants": [{"name": m, "cases": [case(await capture(m))]} for m in modes]}
    runs = [r["rows"][0]["candidate"] for r in experiment(data, lang="en")["reports"]]
    expected = ["pass", "fail", "unknown", "unknown"]
    assert [r["status"] for r in runs] == expected
    assert [r["checks"][0]["status"] for r in runs] == expected
    assert all(r["checks"][-1]["status"] == "pass" for r in runs)
    assert [(e["source"], e["target"]) for e in runs[0]["lineage"]["edges"]] == [
        (2, 3), (1, 4), (3, 5), (4, 5)]
    assert runs[1]["lineage"]["failure_evidence"] == [1, 3]
    assert [r["lineage"]["issues"][0]["code"] for r in runs[2:]] == ["unpaired_call", "missing_call_id"]
    print(json.dumps(data))


if __name__ == "__main__":
    asyncio.run(main())
