"""Run one scripted OpenAI Agents SDK handoff and print a replayable case."""

import json

from agents import Agent, ItemHelpers, Model, ModelResponse, RunConfig, Runner, Usage, function_tool
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from agent_eval import report


@function_tool
def lookup_order(order_id: str) -> str:
    """Read the shipping status from a local fixture."""
    return {"S-42": "S-42: dispatched"}[order_id]


class OrderModel(Model):
    """Choose fixed actions. The SDK performs the handoff and runs the tool."""

    async def get_response(self, *, input, tools, handoffs, **kwargs):
        if handoffs:
            item = ResponseFunctionToolCall(
                type="function_call", name=handoffs[0].tool_name, call_id="handoff-1", arguments="{}")
        elif input[-1].get("call_id") == "lookup-1":
            text = ResponseOutputText(type="output_text", text=input[-1]["output"], annotations=[])
            item = ResponseOutputMessage(
                type="message", role="assistant", id="reply-1", status="completed", content=[text])
        else:
            item = ResponseFunctionToolCall(
                type="function_call", name=tools[0].name, call_id="lookup-1",
                arguments=json.dumps({"order_id": "S-42"}))
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    def stream_response(self, **kwargs):
        raise NotImplementedError("Use the non-streaming runner for this example.")


def sample():
    prompt = "Where is order S-42?"
    model = OrderModel()
    shipping = Agent(name="Shipping", model=model, tools=[lookup_order])
    triage = Agent(name="Triage", model=model, handoffs=[shipping])
    run = Runner.run_sync(triage, prompt, max_turns=3, run_config=RunConfig(tracing_disabled=True))

    # Keep this exporter specific to a single, complete handoff and lookup.
    if run.interruptions or run.checkpoint_reason or [item.type for item in run.new_items] != [
        "handoff_call_item", "handoff_output_item", "tool_call_item",
        "tool_call_output_item", "message_output_item",
    ]:
        raise ValueError("Expected a completed handoff, one tool call and a text answer.")
    request, transfer, call, receipt, answer = run.new_items
    text = ItemHelpers.text_message_output(answer)
    if (transfer.source_agent is not triage or transfer.target_agent is not shipping
            or run.last_agent is not shipping or run.final_output != text):
        raise ValueError("The SDK did not finish with the expected Shipping response.")

    def event(kind, name, agent, **data):
        return dict(type=kind, name=name, agent=agent, turn=1, data=data)

    def tool(item):
        raw = item.raw_item
        return event("tool", raw.name, item.agent.name, call_id=raw.call_id,
                     arguments=json.loads(raw.arguments))

    events = [
        event("user", "input", "user", text=prompt),
        tool(request),
        event("dispatch", request.raw_item.name, transfer.source_agent.name,
              call_id=transfer.raw_item["call_id"], source_agent=transfer.source_agent.name,
              target_agent=transfer.target_agent.name),
        tool(call),
        event("result", call.raw_item.name, receipt.agent.name,
              call_id=receipt.raw_item["call_id"], text=receipt.output),
        event("answer", "answer", answer.agent.name, text=text),
    ]
    return [{"id": "OA-01", "group": "Shipping", "title": "Route and look up order S-42",
             "events": events, "checks": [
                 {"id": "handoff_once", "label": "Request exactly one handoff to Shipping", "owner": "Triage",
                  "kind": "count", "where": {"type": "tool", "name": "transfer_to_shipping"}, "value": 1},
                 {"id": "handoff", "label": "Transfer control to Shipping", "owner": "Triage",
                  "kind": "chain", "key": "data.call_id", "steps": [
                      {"where": {"type": "tool", "name": "transfer_to_shipping"},
                       "expect": {"agent": "Triage"}},
                      {"where": {"type": "dispatch"},
                       "expect": {"name": "transfer_to_shipping", "agent": "Triage", "data.source_agent": "Triage",
                                  "data.target_agent": "Shipping"}},
                  ]},
                 {"id": "start", "label": "Hand off before lookup", "owner": "Triage",
                  "kind": "before", "all": True, "where": {"type": "dispatch"},
                  "then": {"type": "tool", "name": "lookup_order"}},
                 {"id": "lookup_once", "label": "Look up the order exactly once", "owner": "Shipping",
                  "kind": "count", "where": {"type": "tool", "name": "lookup_order"}, "value": 1},
                 {"id": "lookup", "label": "Read the requested order", "owner": "Shipping",
                  "kind": "chain", "key": "data.call_id", "steps": [
                      {"where": {"type": "tool", "name": "lookup_order"},
                       "expect": {"agent": "Shipping", "data.arguments.order_id": "S-42"}},
                      {"where": {"type": "result"},
                       "expect": {"name": "lookup_order", "agent": "Shipping", "data.text": "S-42: dispatched"}},
                  ]},
                 {"id": "order", "label": "Wait for the lookup result", "owner": "Shipping",
                  "kind": "before", "all": True, "where": {"type": "result"},
                  "then": {"type": "answer"}},
                 {"id": "single", "label": "Send only one answer", "owner": "Shipping",
                  "kind": "count", "where": {"type": "answer"}, "value": 1},
                 {"id": "answer", "label": "Report the shipping status", "owner": "Shipping",
                  "kind": "equals", "where": {"type": "answer", "agent": "Shipping"},
                  "path": "data.text", "value": "S-42: dispatched"},
             ]}]


if __name__ == "__main__":
    cases = sample()
    if not report(cases)["summary"]["gate"]:
        raise SystemExit("The SDK run failed the shipping checks.")
    print(json.dumps(cases, indent=2))
