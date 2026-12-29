"""Score recorded messages offline with the tool_handoff lock. Run in a separate process."""
import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path


def texts(messages):
    """The two non-tool assistant turns are the handoff and the final answer."""
    if (not isinstance(messages, list) or not messages or messages[0]["role"] != "user"
            or any(m["role"] not in ("assistant", "tool") for m in messages[1:])):
        raise ValueError("Expected one user turn")
    replies = [m for m in messages if m["role"] == "assistant" and not m.get("tool_calls")]
    if (len(replies) != 2 or replies[-1] is not messages[-1]
            or any(not isinstance(m.get("content"), str) for m in replies)):
        raise ValueError("Expected a handoff and a final answer")
    return tuple(m["content"].strip() for m in replies)


def pairs(raw):
    from agent_eval.inputs import loads

    data = loads(raw)
    if not isinstance(data, list) or not data:
        raise ValueError("Expected a nonempty list of trace pairs")
    seen = set()
    for item in data:
        key, actual, expected = item["id"], item["messages"], item["reference"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("Expected unique case IDs")
        seen.add(key)
        handoff, answer = texts(actual)
        target, final = texts(expected)
        if actual[0] != expected[0] or not target or not final:
            raise ValueError("Expected matching inputs and nonempty reference answers")
        yield key, actual, expected, handoff, target, answer, final


def run(raw):
    from benchmarks.tool_handoff.compare import RELEASES, tool_list

    records = list(pairs(raw))
    pinned = {**RELEASES, "openevals": "0.2.6"}
    if any(version(pkg) != value for pkg, value in pinned.items()):
        raise RuntimeError("Use the tool_handoff lock")
    from agentevals.trajectory.match import create_trajectory_match_evaluator
    from deepeval.metrics import ExactMatchMetric, ToolCorrectnessMetric
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams
    from openevals.exact import exact_match

    class NoJudge(DeepEvalBaseLLM):
        def load_model(self):
            return None

        def get_model_name(self):
            return "offline"

        def generate(self, *args, **kwargs):
            raise RuntimeError("No model calls")

        async def a_generate(self, *args, **kwargs):
            raise RuntimeError("No model calls")

    offline = NoJudge()
    matchers = {mode: create_trajectory_match_evaluator(trajectory_match_mode=mode)
                for mode in ("strict", "unordered")}
    rows = []
    for key, actual, expected, handoff, target, answer, final in records:
        # AgentEvals can normalize messages in place. Preserve the input to every evaluator.
        row = {"id": key}
        for mode, match in matchers.items():
            row["agent_" + mode] = match(outputs=deepcopy(actual), reference_outputs=deepcopy(expected))["score"]
        # ExactMatchMetric rejects empty strings. JSON-quote both strings to preserve equality.
        sample = LLMTestCase(
            input=actual[0]["content"], actual_output=json.dumps(answer), expected_output=json.dumps(final),
            tools_called=tool_list(actual, ToolCall), expected_tools=tool_list(expected, ToolCall),
        )
        for name, metric in (
            ("deep_default", ToolCorrectnessMetric(model=offline)),
            ("deep_exact_io", ToolCorrectnessMetric(
                model=offline, threshold=1.0, should_exact_match=True,
                evaluation_params=[ToolCallParams.INPUT_PARAMETERS, ToolCallParams.OUTPUT])),
            ("deep_final", ExactMatchMetric()),
        ):
            metric.measure(deepcopy(sample), _show_indicator=False)
            row[name] = metric.is_successful()
        row["open_final"] = exact_match(outputs=answer, reference_outputs=final)["score"]
        # Matched controls inspect the same intermediate fact as Studio's optional rule.
        row["hand_off_exact"] = exact_match(outputs=handoff, reference_outputs=target)["score"]
        draft = LLMTestCase(input=actual[0]["content"], actual_output=json.dumps(handoff),
                            expected_output=json.dumps(target))
        draft_check = ExactMatchMetric()
        draft_check.measure(draft, _show_indicator=False)
        row["deep_draft"] = draft_check.is_successful()
        if any(type(value) is not bool for name, value in row.items() if name != "id"):
            raise ValueError("Expected binary judgments")
        rows.append(row)
    return {"versions": pinned, "input_sha256": sha256(raw).hexdigest(), "rows": rows}


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python -IB benchmarks/field/compare.py INPUT_JSON")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    blocked = []

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg"}:
            blocked.append(event)
            raise PermissionError("Network disabled during scoring")

    sys.addaudithook(offline)
    try:
        raw = Path(sys.argv[1]).read_bytes()
        with tempfile.TemporaryDirectory() as home, open(os.devnull, "w") as sink:
            os.environ.clear()
            os.environ.update(HOME=home, TMPDIR=home, DEEPEVAL_TELEMETRY_OPT_OUT="1",
                              DEEPEVAL_DISABLE_DOTENV="1", DEEPEVAL_DISABLE_LEGACY_KEYFILE="1",
                              DEEPEVAL_FILE_SYSTEM="READ_ONLY", LANGSMITH_TRACING="false",
                              LANGCHAIN_TRACING_V2="false", OTEL_SDK_DISABLED="true")
            previous = Path.cwd()
            os.chdir(home)
            try:
                with redirect_stdout(sink), redirect_stderr(sink):
                    result = run(raw)
            finally:
                os.chdir(previous)
    except (ImportError, OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError) as exc:
        sys.exit(f"Comparison failed ({type(exc).__name__}). Check the input pairs and tool_handoff lock.")
    if blocked:
        sys.exit("Unexpected network operation during comparison")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
