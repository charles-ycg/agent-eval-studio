"""Prepare paired inputs for Studio and the external evaluators from the same records."""
from hashlib import sha256

from agent_eval.inputs import equal, loads
from agent_eval.messages import from_messages
from agent_eval.rules import validate_usage

from .capture import INPUT_SHA
from .protocol import digest, encode, parse, read_pages, tool

GOLD_SHA = "9dbfd169dc33b382680d33f3f14cc60c9a26cf9eb6b03d6257012fd269199018"


def prepared(folder):
    def checked(filename, expected):
        raw = (folder / filename).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"Unexpected {filename}. Rebuild the pinned sample.")
        return loads(raw)

    tasks = checked("inputs.json", INPUT_SHA)
    gold = checked("gold.json", GOLD_SHA)
    refs = []
    for task in tasks:
        suite, key, source = task["suite"], task["id"], task["source"]
        name = "read_change" if suite == "pr" else "read_context"
        ref = {"id": key, "suite": suite, "input_sha256": digest(task), **gold[key],
               "read": tool(name, {"id": key}, source), "n_pages": len(source.get("titles", []))}
        if suite == "qa":
            ref["lookup"] = read_pages(task, ref["pages"])[1]
        refs.append(ref)
    return refs, tasks


def validate(trace, ref, framework, task=None):
    key = ref["id"]
    if trace["framework"] != framework or any(not equal(trace[k], ref[k]) for k in
                                              ("id", "suite", "input_sha256", "read")):
        raise ValueError(f"{key}: different source or framework")
    usage = {}
    for call, reply in zip(trace["calls"], (trace["draft"], trace["answer"]), strict=True):
        if call["reply_sha256"] != digest(reply):
            raise ValueError(f"{key}: reply digest mismatch")
        validate_usage(call["usage"], lang="en")
        if call["usage"]["model_calls"] != 1:
            raise ValueError(f"{key}: expected one model call per role")
        for name, value in call["usage"].items():
            usage[name] = usage.get(name, 0) + value
    suite = ref["suite"]
    draft, pages = parse(suite, trace["draft"], analyst=True, n_pages=ref["n_pages"])
    answer, _ = parse(suite, trace["answer"])
    if suite == "qa":
        lookup = trace["lookup"]
        if (lookup["name"] != "read_pages" or not equal(lookup["arguments"], {"id": key, "pages": pages})
                or (pages == ref["pages"] and not equal(lookup, ref["lookup"]))
                or (task is not None and not equal(lookup, read_pages(task, pages)[1]))):
            raise ValueError(f"{key}: page receipt mismatch")
    elif "lookup" in trace:
        raise ValueError(f"{key}: unexpected lookup")
    return draft, answer, pages, usage


def messages(record, draft, answer):
    """Only the host's actual reads become tool messages. Keep both roles' answers."""
    out = [{"role": "user", "content": record["suite"] + ":" + record["id"]}]

    def add_read(key):
        read = record[key]
        fn = {"name": read["name"], "arguments": encode(read["arguments"])}
        call = {"id": key, "type": "function", "function": fn}
        out.append({"role": "assistant", "name": "Host", "content": None, "tool_calls": [call]})
        out.append({"role": "tool", "tool_call_id": key, "content": read["result_sha256"]})

    add_read("read")
    out.append({"role": "assistant", "name": "Analyst", "content": draft or "[invalid]"})
    if "lookup" in record:
        add_read("lookup")
    out.append({"role": "assistant", "name": "Reviewer", "content": answer or "[invalid]"})
    return out


def project(trace, ref, framework, task=None):
    draft, answer, pages, usage = validate(trace, ref, framework, task)
    target = ref["answer"]
    actual = messages(trace, draft, answer)
    expected = messages(ref, target, target)
    events = from_messages(actual, lang="en")
    # Both replies use the same canonical text as the comparison libraries.
    # The SDK passed the first reply to the second role, so identify that event explicitly.
    events[3].update(type="handoff", name="Analyst to reviewer", parents=[3])
    events[3]["data"].update(raw=trace["draft"], target_agent="Reviewer")
    events[-1].update(name="Final answer", parents=[3, 4] if ref["suite"] == "pr" else [4, 6])
    events[-1]["data"]["raw"] = trace["answer"]
    checks = [{"id": "draft", "kind": "equals", "owner": "Analyst", "label": "Correct draft",
               "where": {"type": "handoff"}, "path": "data.text", "value": target, "required": False}]
    if ref["suite"] == "qa":
        events[4]["parents"] = [4]
        events[3]["data"]["pages"] = pages
        checks.append({"id": "pages", "kind": "equals", "owner": "Analyst", "label": "Reference pages",
                       "where": {"type": "handoff"}, "path": "data.pages", "value": ref["pages"],
                       "required": False})
    checks.append({"id": "final", "kind": "equals", "owner": "Reviewer", "label": "Correct final answer",
                   "where": {"type": "answer"}, "path": "data.text", "value": target})
    reading = ref["suite"] == "qa"
    case = {"id": ref["id"], "title": "Check the answer and sources" if reading else "Count files and tests",
            "group": "HotpotQA" if reading else "Change review",
            "events": events, "usage": usage, "checks": checks}
    return case, actual, expected
