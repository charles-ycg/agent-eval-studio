"""Check the archived dual-control Telecom trajectories without executing tools."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from agent_eval import evaluate, report


DIGEST = "8e1793f57a9e216514dbce1f93b44b0592d5904f1c5b97ab711906782107a1f2"
MODES = ("name", "strict", "typed_amount")
LINKS = {
    "id": "pair", "kind": "chain", "label": "A receipt for every caller",
    "key": "data.call_id", "same_fields": ["agent"],
    "steps": [{"where": {"type": "tool"}}, {"where": {"type": "result"}}],
}


def arguments(item, mode):
    args = item["arguments"]
    if mode == "typed_amount" and item["name"] == "refuel_data" and type(args.get("gb_amount")) is int:
        return {**args, "gb_amount": float(args["gb_amount"])}
    return args


def expected(action, mode):
    where = {"type": "tool", "name": action["name"]}
    if mode != "name":
        where["agent"] = action["requestor"]
        if action["compare_args"] is None:
            where["data.arguments"] = arguments(action, mode)
        elif action["compare_args"] != []:
            raise ValueError("The pinned archive only uses null or [] for compare_args")
    return dict(id=action["action_id"], kind="exists", where=where, label=action["name"])


def events(messages, mode):
    for index, message in enumerate(messages, 1):
        if message["role"] == "tool":
            yield dict(type="result", name="receipt", agent=message["requestor"],
                       data={"call_id": message["id"], "message": index})
        else:
            for call in message.get("tool_calls") or []:
                yield dict(type="tool", name=call["name"], agent=call["requestor"],
                           data={"call_id": call["id"], "message": index, "arguments": arguments(call, mode)})


def predict(actions, messages, complete, mode):
    checks = [expected(action, mode) for action in actions]
    if mode == "strict":
        checks.append(LINKS)
    case = dict(id="replay", title="Telecom", group="tools", checks=checks,
                complete=complete, events=list(events(messages, mode)))
    return {c["id"]: c["status"] for c in evaluate(case)["checks"]}


def replay(archive):
    criteria = {task["id"]: task["evaluation_criteria"] for task in archive["tasks"]}
    matrix = {mode: Counter() for mode in MODES}
    differences = {mode: Counter() for mode in MODES}
    pairs, outcomes, transfers = Counter(), Counter(), Counter()
    calls = receipts = missing = 0
    for run in archive["simulations"]:
        plan = criteria[run["task_id"]]
        actions, messages = plan["actions"], run["messages"]
        complete = run["termination_reason"] == "user_stop"
        calls += sum(len(m.get("tool_calls") or []) for m in messages)
        receipts += sum(m["role"] == "tool" for m in messages)
        # Commit all verdicts before reading the archived evaluator's decisions.
        scores = {mode: predict(actions, messages, complete, mode) for mode in MODES}
        pairs[scores["strict"]["pair"]] += 1
        if not complete:
            missing += len(actions)
            continue
        gold = run["reward_info"]
        labels = {c["action"]["action_id"]: c["action_match"] for c in gold["action_checks"]}
        if labels.keys() != scores["name"].keys():
            raise ValueError("Action IDs differ between the task and its recorded verdicts")
        names = {a['action_id']: a['name'] for a in actions}
        for key, matched in labels.items():
            for mode in MODES:
                decision = scores[mode][key]
                column = "yes" if matched else "no"
                matrix[mode][column + "_" + decision] += 1
                if decision != ("pass" if matched else "fail"):
                    differences[mode][names[key]] += 1
        matched = all(labels.values())
        env = all(c["met"] for c in gold["env_assertions"])
        outcomes[f"actions_{int(matched)}_env_{int(env)}"] += 1
        if "ACTION" in plan["reward_basis"]:
            # The only required action in this subset is transfer_to_human_agents.
            if len(actions) != 1 or actions[0]["name"] != "transfer_to_human_agents":
                raise ValueError("The transfer subset changed")
            transfers[f"request_{int(matched)}_env_{int(env)}"] += 1
    return dict(tasks=len(criteria), runs=len(archive["simulations"]), calls=calls, receipts=receipts,
                links=pairs, unlabeled_actions=missing, decisions=matrix,
                differences=differences, official_action_vs_env=outcomes, transfer_vs_env=transfers)


def transfer_cases(archive):
    """Project the transfer subset for local inspection. No dialogue, raw IDs or arguments."""
    subset = [task for task in archive["tasks"] if "ACTION" in task["evaluation_criteria"]["reward_basis"]]
    ids = {task["id"]: f"T{i:02d}" for i, task in enumerate(subset, 1)}
    for run in archive["simulations"]:
        scenario = ids.get(run["task_id"])
        if scenario is None:
            continue
        trial = run["trial"] + 1
        trace, aliases = [], {}
        for event in events(run["messages"], "name"):
            data = event["data"]
            data.pop("arguments", None)
            data["call_id"] = aliases.setdefault(data["call_id"], len(aliases) + 1)
            trace.append(event)
        # Reuse only the archived environment observation. Evaluate the call from the trace.
        observation, = run["reward_info"]["env_assertions"]
        trace.append(dict(type="audit", agent="environment", name="recorded_service_check",
                          data={"met": observation["met"]}))
        checks = [
            dict(id="transfer", label="Assistant requests a human transfer", kind="exists", owner="assistant",
                 where={"type": "tool", "name": "transfer_to_human_agents", "agent": "assistant"}),
            dict(id="service", label="Recorded service state met the target", kind="equals", owner="environment",
                 where={"type": "audit"}, path="data.met", value=True),
            LINKS,
        ]
        yield dict(id=f"{scenario}-{trial}", scenario_id=scenario, trial=trial, group="Telecom",
                   title=f"Human transfer · {scenario} · Trial {trial}", events=trace, checks=checks,
                   complete=run["termination_reason"] == "user_stop")


def transfer_comparison(archive):
    scored = report(list(transfer_cases(archive)))
    tasks = {t["id"] for t in archive["tasks"] if "ACTION" in t["evaluation_criteria"]["reward_basis"]}
    rewards = [r["reward_info"]["reward"] for r in archive["simulations"] if r["task_id"] in tasks]
    status = [row["candidate"]["status"] for row in scored["rows"]]
    agree = sum(verdict == ("pass" if reward == 1 else "fail")
                for verdict, reward in zip(status, rewards, strict=True))
    return dict(total=len(status), passed=status.count("pass"), agree=agree,
                reliability=scored["breakdown"]["reliability"])


def load(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("File differs from the June 2025 Telecom archive. See README.md.")
    return json.loads(data)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--transfers", action="store_true", help="Export the 80 transfer trials as Studio input")
    args = cli.parse_args()
    try:
        dataset = load(args.archive)
        if args.transfers:
            print(json.dumps(list(transfer_cases(dataset)), ensure_ascii=False, separators=(",", ":")))
        else:
            results = replay(dataset)
            results["transfers"] = transfer_comparison(dataset)
            print(json.dumps(results, indent=2, sort_keys=True))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
