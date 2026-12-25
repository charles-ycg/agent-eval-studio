"""Run the official deterministic matchers on cases.json. No model, trace upload or tool execution."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import json
import os
from importlib.metadata import version
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
RELEASES = {"agentevals": "0.0.9", "deepeval": "4.3.7"}


def tool_list(messages, tool_call):
    """Project this single-turn corpus onto ToolCall, retaining call order and paired outputs."""
    calls, outputs = {}, {}
    for message in messages:
        for call in message.get("tool_calls", []):
            if call["id"] in calls:
                raise ValueError("Duplicate call ID")
            calls[call["id"]] = call["function"]
        if message["role"] == "tool":
            key = message["tool_call_id"]
            if key not in calls or key in outputs:
                raise ValueError("Unexpected tool response")
            outputs[key] = message["content"]
    if calls.keys() != outputs.keys():
        raise ValueError("Unpaired tool requests")
    return [tool_call(name=fn["name"], input_parameters=json.loads(fn["arguments"]),
                      output=outputs[key]) for key, fn in calls.items()]


def run():
    releases = {pkg: version(pkg) for pkg in RELEASES}
    if releases != RELEASES:
        raise RuntimeError(f"Expected {RELEASES}, found {releases}")
    from agentevals.trajectory.match import create_trajectory_match_evaluator
    from deepeval.metrics import ToolCorrectnessMetric
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import LLMTestCase, ToolCall, ToolCallParams

    # 4.3.7 constructs an API client even for deterministic checks. Any attempt to judge must fail.
    class NoJudge(DeepEvalBaseLLM):
        def load_model(self):
            return None

        def get_model_name(self):
            return "offline"

        def generate(self, *args, **kwargs):
            raise RuntimeError("Model evaluation disabled")

        async def a_generate(self, *args, **kwargs):
            raise RuntimeError("Model evaluation disabled")

    offline = NoJudge()
    evaluators = {"strict": create_trajectory_match_evaluator()}
    for mode in ("unordered", "subset", "superset"):
        evaluators[mode] = create_trajectory_match_evaluator(trajectory_match_mode=mode)
    io = [ToolCallParams.INPUT_PARAMETERS, ToolCallParams.OUTPUT]
    metrics = {
        "default": {},
        "io": {"evaluation_params": io, "threshold": 1.0},
        "exact_io": {"evaluation_params": io, "should_exact_match": True, "threshold": 1.0},
    }

    raw = (ROOT / "cases.json").read_bytes()
    data = json.loads(raw)
    reference = data["reference"]
    rows = []
    for case in data["cases"]:
        actual = case["messages"]
        if (actual[0] != reference[0] or actual[-1]["role"] != "assistant"
                or sum(message["role"] == "user" for message in actual) != 1):
            raise ValueError("Expected matching single-turn inputs with a final answer")
        # AgentEvals normalizes content=None in place. Give each matcher its own copy.
        agent = {mode: evaluate(outputs=deepcopy(actual), reference_outputs=deepcopy(reference))
                 for mode, evaluate in evaluators.items()}
        sample = LLMTestCase(
            input=actual[0]["content"], actual_output=actual[-1]["content"],
            expected_output=reference[-1]["content"],
            tools_called=tool_list(actual, ToolCall), expected_tools=tool_list(reference, ToolCall),
        )
        deep = {}
        for mode, options in metrics.items():
            metric = ToolCorrectnessMetric(model=offline, **options)
            metric.measure(deepcopy(sample), _show_indicator=False)
            deep[mode] = {"score": metric.score, "success": metric.is_successful(),
                          "threshold": metric.threshold}
        rows.append({"id": case["id"], "agentevals": agent, "deepeval": deep})

    assert json.loads(raw) == data, "A matcher modified the shared fixture"
    assert len(rows) == len({row["id"] for row in rows}) == 12
    assert all(item["score"] == 1 for item in rows[0]["agentevals"].values())
    assert all(item["success"] for item in rows[0]["deepeval"].values())
    return {"versions": releases, "cases_sha256": hashlib.sha256(raw).hexdigest(), "rows": rows}


def main():
    blocked = []

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg"}:
            blocked.append(event)
            raise PermissionError("Network disabled during scoring")

    sys.addaudithook(offline)
    # Run only in a dedicated process. Do not inherit accounts, keys or dotenv files.
    with tempfile.TemporaryDirectory(dir=ROOT) as home:
        os.environ.clear()
        os.environ.update(HOME=home, TMPDIR=home, DEEPEVAL_TELEMETRY_OPT_OUT="1",
                          DEEPEVAL_DISABLE_DOTENV="1", DEEPEVAL_DISABLE_LEGACY_KEYFILE="1",
                          DEEPEVAL_FILE_SYSTEM="READ_ONLY", LANGSMITH_TRACING="false",
                          LANGCHAIN_TRACING_V2="false", OTEL_SDK_DISABLED="true")
        os.chdir(home)
        try:
            with redirect_stdout(sys.stderr):
                result = run()
        finally:
            os.chdir(ROOT)
        if blocked:
            raise RuntimeError(f"Unexpected network operations: {blocked}")
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
