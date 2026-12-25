"""Record one controlled cohort mix-up in Microsoft AutoGen AgentChat Swarm."""

import asyncio
import json
import os

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import Handoff
from autogen_agentchat.teams import Swarm
from autogen_core import FunctionCall
from autogen_core.models import (
    CreateResult,
    ModelFamily,
    ModelInfo,
    RequestUsage,
    UserMessage,
)
from autogen_ext.models.replay import ReplayChatCompletionClient

from agent_eval import report
from agent_eval.inputs import loads

PROMPT = "Report only the conversion rate for cohort A. A converted 3 of 12. B converted 5 of 20."
CHECKS = [
    {
        "id": "once",
        "kind": "count",
        "label": "Give one reply",
        "owner": "Reporter",
        "where": {"type": "answer"},
        "value": 1,
    },
    {
        "id": "route",
        "kind": "chain",
        "key": "turn",
        "owner": "Analyst",
        "label": "Transfer from Analyst to Reporter before the reply",
        "steps": [
            {"where": {"type": "user"}, "expect": {"agent": "user", "data.text": PROMPT}},
            {"where": {"type": "tool"}},
            {"where": {"type": "result"}},
            {"where": {"type": "dispatch"}, "expect": {"agent": "Analyst", "data.target": "Reporter"}},
            {"where": {"type": "message"}, "expect": {"agent": "Reporter", "data.sender": "Analyst"}},
            {"where": {"type": "answer"}, "expect": {"agent": "Reporter"}},
        ],
    },
    {
        "id": "call",
        "kind": "chain",
        "key": "data.call_id",
        "owner": "Analyst",
        "label": "Match the transfer request to its successful result",
        "steps": [
            {
                "where": {"type": "tool"},
                "expect": {"name": "transfer_to_reporter", "agent": "Analyst", "data.arguments": {}},
            },
            {
                "where": {"type": "result"},
                "expect": {"name": "transfer_to_reporter", "agent": "Analyst", "data.is_error": False},
            },
        ],
    },
    {
        "id": "payload",
        "kind": "same",
        "label": "Send the transfer tool's result unchanged",
        "owner": "Analyst",
        "where": {"type": "result"},
        "then": {"type": "dispatch"},
        "path": "data.text",
    },
    {
        "id": "cohort",
        "kind": "equals",
        "label": "Hand off cohort A and its counts",
        "owner": "Analyst",
        "where": {"type": "dispatch"},
        "path": "data.text",
        "value": "A converted 3 of 12",
    },
    {
        "id": "delivery",
        "kind": "same",
        "label": "Include the handoff in Reporter input",
        "owner": "Reporter",
        "where": {"type": "dispatch"},
        "then": {"type": "message"},
        "path": "data.text",
    },
    {
        "id": "rate",
        "kind": "equals",
        "label": "Report the percentage only",
        "owner": "Reporter",
        "where": {"type": "answer"},
        "path": "data.text",
        "value": "25%",
    },
]


async def run(payload):
    transfer = Handoff(target="Reporter", message=payload)
    request = CreateResult(
        finish_reason="function_calls",
        cached=True,
        usage=RequestUsage(prompt_tokens=0, completion_tokens=0),
        content=[FunctionCall(id="cohort-1", name=transfer.name, arguments="{}")],
    )
    sender = ReplayChatCompletionClient(
        [request],
        model_info=ModelInfo(
            vision=False,
            function_calling=True,
            json_output=False,
            family=ModelFamily.UNKNOWN,
            structured_output=False,
        ),
    )
    receiver = ReplayChatCompletionClient(["25%"])
    try:
        analyst = AssistantAgent("Analyst", model_client=sender, handoffs=[transfer])
        reporter = AssistantAgent("Reporter", model_client=receiver)
        result = await Swarm([analyst, reporter], max_turns=2).run(task=PROMPT)
        if (
            [m.type for m in result.messages]
            != [
                "TextMessage",
                "ToolCallRequestEvent",
                "ToolCallExecutionEvent",
                "HandoffMessage",
                "TextMessage",
            ]
            or len(sender.create_calls) != 1
            or len(receiver.create_calls) != 1
        ):
            raise ValueError("Expected one transfer and one reply from a two-turn Swarm.")
        user, requested, executed, handoff, answer = result.messages
        (call,) = requested.content
        (receipt,) = executed.content
        # Observe delivery independently of the sender's HandoffMessage.
        received = receiver.create_calls[0]["messages"][-1]
        if not isinstance(received, UserMessage) or not isinstance(received.content, str):
            raise TypeError("Expected the handoff as text in the receiving client's input.")
    finally:
        await sender.close()
        await receiver.close()

    def event(kind, name, agent, **data):
        return {"type": kind, "name": name, "agent": agent, "turn": 1, "data": data}

    events = [
        event("user", "Request", user.source, text=user.content),
        event("tool", call.name, requested.source, call_id=call.id, arguments=loads(call.arguments)),
        event(
            "result",
            receipt.name,
            executed.source,
            call_id=receipt.call_id,
            is_error=receipt.is_error,
            text=receipt.content,
        ),
        event("dispatch", "Handoff", handoff.source, target=handoff.target, text=handoff.content),
        event("message", "Received context", reporter.name, sender=received.source, text=received.content),
        event("answer", "Conversion rate", answer.source, text=answer.content),
    ]
    return {
        "id": "AG-01",
        "group": "Data analysis",
        "title": "Conversion rate for cohort A",
        "usage": {"model_calls": 0},
        "events": events,
        "checks": CHECKS,
    }


async def sample():
    return {"baseline": [await run("A converted 3 of 12")], "candidate": [await run("B converted 5 of 20")]}


if __name__ == "__main__":
    os.environ["AUTOGEN_DISABLE_RUNTIME_TRACING"] = "true"
    os.environ["OTEL_SDK_DISABLED"] = "true"
    dataset = asyncio.run(sample())
    (row,) = report(dataset)["rows"]
    failures = [c["id"] for c in row["candidate"]["checks"] if c["status"] != "pass"]
    if row["change"] != "regressed" or failures != ["cohort"]:
        raise SystemExit("Expected a regression only in the selected cohort.")
    print(json.dumps(dataset, indent=2))
