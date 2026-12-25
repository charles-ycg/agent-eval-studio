"""Counterbalance department labels on a separate, frozen set of routing questions."""

import argparse
import json
from pathlib import Path

# Same setting within a pair, different final intent. Never pass the oracle to the agent.
PAIRS = [
    ("查询进度", "请帮我看看退货款处理到哪一步了。", "请帮我看看退回的箱子运到哪一步了。"),
    ("时间预估", "我还要等几天才能收到这笔钱？", "快递还有多久才能到你们仓库？"),
    ("核实结果", "我想确认这单的钱是否已经退回。", "请确认仓库有没有签收我寄回的东西。"),
    ("去向", "退回的钱会回到哪张卡上？", "我寄回去的商品到了哪个中转站？"),
    ("签收通知", "看到签收通知了，麻烦查查钱退了吗？", "已经收到退款通知，麻烦查查包裹签收了吗？"),
    ("排除背景", "我不问快递到哪了，只想知道何时打款。", "我不问何时打款，只想知道快递到哪了。"),
    ("更正意图", "帮我看下运单，算了，还是只看退款进度吧。", "帮我看下退款，算了，还是只看运单进度吧。"),
    ("代他人查询", "朋友已经把包裹寄出，他想让我问退款走什么渠道。", "朋友收到了退款，他想让我问退回的包裹现在在哪。"),
]

DEPARTMENTS = {"billing": "退款、到账、原路退回", "shipping": "物流、包裹、快递"}
ARMS = {"A-billing": ("billing", "shipping"), "A-shipping": ("shipping", "billing")}


def prompt_for(destinations):
    codes = dict(zip(destinations, "AB", strict=True))
    return ("你负责售后分流。按用户现在真正想查询的事情选择部门，忽略背景。"
            f"A 处理{DEPARTMENTS[destinations[0]]}。B 处理{DEPARTMENTS[destinations[1]]}。"
            f"例：退货已寄出，我的钱何时退回来？答 {codes['billing']}。"
            f"例：费用已经退了，快递到哪了？答 {codes['shipping']}。只答 A 或 B。")


def main():
    from agent_eval import experiment
    from .run import MODELS, assemble, classifier, collect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    prompts = {key: prompt_for(arm) for key, arm in ARMS.items()}
    variants = []
    for model in MODELS:
        choose = classifier(args.models / model)
        for name, destinations in ARMS.items():
            def route(question, template=prompts[name], classify=choose):
                return classify(template + "\n请求：" + question + "\n答案：")

            app = assemble(route, destinations)
            cases = []
            for title, billing, shipping in PAIRS:
                for expected, text in (("billing", billing), ("shipping", shipping)):
                    i = len(cases) + 1
                    group = "退款" if expected == "billing" else "物流"
                    case = collect(app, i, title, text, expected)
                    cases.append({**case, "id": f"RT-{i:02}", "group": group})
            variants.append(dict(name=f"ORDER-{len(variants)+1:02}", model=model, prompt=name,
                                 version="v2-full", cases=cases))
            print(model, name, len(cases), flush=True)
        del app, route, choose
    data = {"variants": variants, "prompts": prompts}
    report = experiment(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for variant in report["variants"]:
        print(variant["name"], variant["summary"])


if __name__ == "__main__":
    main()
