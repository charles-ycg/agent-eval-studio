"""Small independent fixtures. The public trajectory archive is never required by CI."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import analyze, report
from benchmarks.tau2.run import load, predict, replay, transfer_cases, transfer_comparison


def call(key, name, args, role="assistant"):
    return dict(id=key, requestor=role, name=name, arguments=args)


def receipt(key, role="assistant"):
    return dict(role="tool", id=key, requestor=role, content="private result")


def transfer():
    action = dict(action_id="manual", name="transfer_to_human_agents", requestor="assistant",
                  compare_args=[], arguments={"summary": "unseen target"})
    task = dict(id="task", evaluation_criteria=dict(reward_basis=["ENV_ASSERTION", "ACTION"], actions=[action]))
    msg = dict(role="assistant", content="private text", tool_calls=[
        call("x", "lookup", {}), call("y", action["name"], {"summary": "unseen value"})])
    reward = dict(action_checks=[dict(action=action, action_match=True)], env_assertions=[dict(met=True)])
    run = dict(task_id="task", trial=0, termination_reason="user_stop", reward_info=reward,
               messages=[msg, receipt("y"), receipt("x")])
    return {"tasks": [task], "simulations": [run]}


class TelecomTests(unittest.TestCase):
    def test_parameter_types_are_changed_only_at_the_adapter_boundary(self):
        action = dict(action_id="a", name="refuel_data", requestor="user", compare_args=None,
                      arguments={"gb_amount": 2.0, "other": 3})
        raw = call("a", "refuel_data", {"gb_amount": 2, "other": 3}, "user")
        msgs = [dict(role="user", tool_calls=[raw]), receipt("a", "user")]
        self.assertEqual(predict([action], msgs, True, "name")["a"], "pass")
        self.assertEqual(predict([action], msgs, True, "strict"), {"a": "fail", "pair": "pass"})
        self.assertEqual(predict([action], msgs, True, "typed_amount")["a"], "pass")
        self.assertIs(type(raw["arguments"]["gb_amount"]), int)
        raw["arguments"]["other"] = 3.0
        self.assertEqual(predict([action], msgs, True, "typed_amount")["a"], "fail")
        raw["arguments"].update(other=3, gb_amount=True)
        self.assertEqual(predict([action], msgs, True, "typed_amount")["a"], "fail")

    def test_recorded_labels_do_not_control_call_or_receipt_checks(self):
        data = transfer()
        run = data["simulations"][0]
        first = list(transfer_cases(data))
        self.assertEqual(replay(data)["decisions"]["strict"], {"yes_pass": 1})
        run["reward_info"]["action_checks"][0]["action_match"] = False
        self.assertEqual(replay(data)["decisions"]["strict"], {"no_pass": 1})
        self.assertEqual(first, list(transfer_cases(data)))
        run["messages"][1]["requestor"] = "user"
        self.assertEqual(replay(data)["links"], {"fail": 1})
        self.assertFalse(report(list(transfer_cases(data)))["summary"]["gate"])

    def test_missing_labels_and_interrupted_receipts(self):
        data = transfer()
        data["simulations"][0]["reward_info"] = {}
        data["simulations"][0]["messages"].pop()
        data["simulations"][0]["termination_reason"] = "max_steps"
        stats = replay(data)
        self.assertEqual(stats["links"], {"unknown": 1})
        self.assertEqual(stats["unlabeled_actions"], 1)
        self.assertFalse(stats["decisions"]["name"])

    def test_transfer_projection_keeps_trials_and_omits_raw_values(self):
        data = transfer()
        other = deepcopy(data["simulations"][0])
        other.update(trial=1, messages=[dict(role="user", tool_calls=[call("u", "read", {}, "user")]),
                                        receipt("u", "user")])
        data["simulations"].append(other)
        cases = list(transfer_cases(data))
        self.assertEqual([c["trial"] for c in cases], [1, 2])
        self.assertEqual([e["data"]["call_id"] for e in cases[0]["events"][:-1]], [1, 2, 2, 1])
        self.assertNotRegex(json.dumps(cases), r"private|unseen|arguments|action_match|reward")
        result = analyze(report(cases))
        self.assertEqual(result["passed"], 1)
        self.assertEqual(result["reliability"], dict(k=2, scenarios=1, any_pass=1, all_pass=0))
        self.assertEqual(result["owners"][1]["passed"], 2)
        for run, reward in zip(data["simulations"], (1, 0), strict=True):
            run["reward_info"]["reward"] = reward
        self.assertEqual(transfer_comparison(data)["agree"], 2)
        other["reward_info"]["reward"] = 1
        self.assertEqual(transfer_comparison(data)["agree"], 1)

    def test_unpinned_archive_is_rejected(self):
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "other.json"
            archive.write_text("{}")
            with self.assertRaisesRegex(ValueError, "differs"):
                load(archive)

