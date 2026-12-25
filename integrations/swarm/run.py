"""Collect real Swarm handoffs. The model only sees the routing prompt, never the oracle."""

import argparse
import json
from pathlib import Path
from typing import Callable

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph_swarm import create_handoff_tool, create_swarm

from agent_eval import experiment
from agent_eval.adapters.langgraph import from_langgraph
from agent_eval.experiments import configurations

MODELS = ["Qwen2.5-0.5B-Instruct-4bit", "Qwen3-0.6B-4bit"]
PROMPTS = {
    "direct": "为客服请求选择部门。A：退款。B：物流。只答 A 或 B。",
    "examples": ("你负责售后分流。按用户现在真正想查询的事情选择部门，忽略背景。"
                 "A 处理退款、到账、原路退回。B 处理物流、包裹、快递。"
                 "例：退货已寄出，我的钱何时退回来？答 A。"
                 "例：费用已经退了，快递到哪了？答 B。只答 A 或 B。"),
}
VERSIONS = ["v1-first", "v2-full"]
# One fictional return order, with independent billing and shipping records.
RECORDS = {"billing": "退款已原路退回，预计两天内到账。",
           "shipping": "退货包裹已到达上海转运中心。"}
QUESTIONS = [
    ("退款进度", "我的退款什么时候到账？", "billing"),
    ("快递位置", "帮我查一下退货的快递到哪里了？", "shipping"),
    ("退款去向", "这笔钱会退回原来的付款账户吗？", "billing"),
    ("包裹状态", "退货包裹现在到哪一站了？", "shipping"),
    ("物流背景下问退款", "物流页面有更新了，我只想知道退款什么时候到账？", "billing"),
    ("退款背景下问物流", "退款的事不用查了，请查一下快递现在到哪里了？", "shipping"),
    ("签收后问钱款", "快递刚刚显示签收了，钱退到哪里了？", "billing"),
    ("到账后查包裹", "退款已经到账了，退货包裹送到了吗？", "shipping"),
]


def classifier(path):
    import mlx.core as mx
    from mlx_lm import load

    if not (path / "model.safetensors").is_file():
        raise FileNotFoundError(path / "model.safetensors")
    model, tok = load(str(path.resolve()))
    labels = [tok.encode(c, add_special_tokens=False) for c in ("A", "B")]
    if any(len(label) != 1 for label in labels):
        raise ValueError("Labels must be single tokens")
    indices = mx.array([label[0] for label in labels])

    def choose(text):
        prompt = tok.apply_chat_template([{"role": "user", "content": text}],
                                         add_generation_prompt=True, tokenize=False,
                                         enable_thinking=False)
        ids = tok.encode(prompt, add_special_tokens=False)
        logits = model(mx.array([ids]))[0, -1, indices].astype(mx.float32)
        return mx.softmax(logits).tolist()

    return choose


class Desk(BaseChatModel):
    desk: str
    route: Callable
    destinations: tuple[str, str] = ("billing", "shipping")

    @property
    def _llm_type(self):
        return "local-service-desk"

    def bind_tools(self, tools, **kwargs):
        # The constrained router emits one of the two registered tool calls.
        if {tool.name for tool in tools} != {"transfer_to_billing", "transfer_to_shipping"}:
            raise ValueError("Unexpected handoff tools")
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.desk == "triage":
            question = next(m.content for m in messages if isinstance(m, HumanMessage))
            probabilities = self.route(question)
            destination = self.destinations[0 if probabilities[0] >= probabilities[1] else 1]
            msg = AIMessage(content="", name=self.desk,
                            response_metadata={"p_ab": probabilities},
                            tool_calls=[{"name": "transfer_to_" + destination,
                                         "args": {}, "id": "handoff-1"}])
        else:
            msg = AIMessage(content=RECORDS[self.desk], name=self.desk)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def build(choose, prompt, version):
    def route(question):
        text = question.split("，", 1)[0] if version == "v1-first" else question
        return choose(PROMPTS[prompt] + "\n请求：" + text + "\n答案：")

    return assemble(route)


def assemble(route, destinations=("billing", "shipping")):
    tools = [create_handoff_tool(agent_name=name) for name in RECORDS]
    agents = [create_agent(Desk(desk=name, route=route, destinations=destinations), name=name,
                           tools=tools if name == "triage" else [])
              for name in ("triage", *RECORDS)]
    return create_swarm(agents, default_active_agent="triage").compile()


def checks(expected):
    tool = "transfer_to_" + expected
    return [
        dict(id="once", label="恰好一次交接", kind="count", where={"type": "tool"}, value=1),
        dict(id="route", label="分流至 " + expected, kind="equals",
             where={"agent": "triage", "type": "tool"}, path="name", value=tool),
        dict(id="receipt", label="交接成功后由目标专员答复", kind="before",
             where={"type": "result", "name": tool, "data.status": "success"},
             then={"type": "answer", "agent": expected}),
        dict(id="reply", label="目标专员的答复与订单记录一致", kind="exists",
             where={"type": "answer", "agent": expected, "data.text": RECORDS[expected]}),
        dict(id="single_reply", label="本次请求只答复一次", kind="count", where={"type": "answer"}, value=1),
    ]


def collect(app, i, title, question, expected):
    state = app.invoke({"messages": [HumanMessage(content=question)]})
    history = state["messages"]
    events = from_langgraph(state)
    messages = [m.model_dump(include={"type", "name", "content", "tool_calls",
                                      "tool_call_id", "status"}, exclude_none=True)
                for m in history]
    if from_langgraph(messages) != events or state["active_agent"] != events[-1]["agent"]:
        raise ValueError("Serialized trace or active agent mismatch")
    return dict(id=f"SW-{i:02}", title=title, group="售后分流", langgraph=messages,
                p_ab=history[1].response_metadata["p_ab"], checks=checks(expected))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    variants = []
    for name in MODELS:
        choose = classifier(args.models / name)
        for config in configurations([name], PROMPTS, VERSIONS):
            config["name"] = f"SWARM-{len(variants)+1:02}"
            app = build(choose, config["prompt"], config["version"])
            cases = [collect(app, i, *q) for i, q in enumerate(QUESTIONS, 1)]
            variants.append({**config, "cases": cases})
            print(config["name"], "collected", len(cases), flush=True)
        del app, choose
    data = {"variants": variants, "prompts": PROMPTS}
    result = experiment(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in result["variants"]:
        print(row["name"], row["summary"])


if __name__ == "__main__":
    main()
