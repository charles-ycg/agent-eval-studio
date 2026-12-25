import unittest
from copy import deepcopy

from agent_eval.rules import evaluate


def rule(kind, **fields):
    return {"id": kind, "label": kind, "kind": kind, "where": {"name": "read"}, **fields}


def case(*checks):
    return {"id": "x", "title": "demo", "group": "g", "checks": list(checks), "events": [
        {"name": "read", "type": "tool", "data": {"sid": "A", "n": 1}},
        {"name": "reply", "type": "result", "data": {"sid": "A", "message": "完成 2 项"}},
    ]}


class RuleTests(unittest.TestCase):
    def test_defaults_evidence_and_input_immutability(self):
        item = case(rule("exists", where={"name": "read", "data.n": 1}),
                    rule("absent", where={"name": "send"}), rule("count", value=1))
        original = deepcopy(item)
        outcome = evaluate(item)
        self.assertEqual(item, original)
        self.assertEqual(outcome["status"], "pass")
        self.assertEqual(outcome["score"], 100)
        self.assertEqual([c["evidence"] for c in outcome["checks"]], [[1], [], [1]])
        first = outcome["checks"][0]
        self.assertEqual((first["weight"], first["required"], first["critical"]), (1, True, False))

    def test_bool_does_not_match_number(self):
        item = case(rule("exists", where={"data.n": True, "type": "tool"}),
                    rule("equals", path="data", value={"n": True, "sid": "A"}))
        self.assertEqual(evaluate(item)["score"], 0)

    def test_weighted_score_distinct_from_decision(self):
        item = case(rule("exists", weight=19), rule("count", value=0))
        item["events"] *= 3
        self.assertEqual(evaluate(item)["score"], 95)
        self.assertEqual(evaluate(item)["status"], "fail")
        item["checks"][1]["required"] = False
        self.assertEqual(evaluate(item)["status"], "pass")
        item["checks"][1]["critical"] = True
        self.assertEqual(evaluate(item)["status"], "critical")
        self.assertEqual(evaluate(item)["score"], 0)

    def test_first_pair_and_missing_step(self):
        item = case(rule("before", then={"name": "reply"}),
                    rule("same", then={"name": "reply"}, path="data.sid"))
        item["events"] *= 2
        self.assertEqual(evaluate(item)["status"], "pass")
        item["events"].insert(0, {"type": "result", "name": "reply", "data": {"sid": "B"}})
        result = evaluate(item)
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["checks"][0]["evidence"], [2, 1])
        item["events"] = item["events"][:1]
        self.assertEqual(evaluate(item)["status"], "fail")

    def test_before_only_marks_gaps_that_can_change_the_order(self):
        item = case(rule("before", where={"type": "result", "agent": "Pickup"},
                         then={"type": "answer", "agent": "Main"}, all=True))
        result = {"name": "p1", "type": "result", "agent": "Pickup"}
        answer = {"name": "done", "type": "answer", "agent": "Main"}
        gap = {"name": "p2", "type": "result"}
        maybe_answer = {"name": "done", "type": "answer"}
        for events, status in [
            ([result, gap, answer], "pass"),
            ([result, maybe_answer, answer], "pass"),
            ([result, answer, gap], "unknown"),
            ([maybe_answer, result, answer], "unknown"),
            ([result, answer, result], "fail"),
            ([answer, gap], "fail"),
            ([maybe_answer, result], "fail"),
            ([gap, answer], "unknown"),
            ([result, gap], "fail"),
        ]:
            with self.subTest(events=events):
                self.assertEqual(evaluate({**item, "events": events})["status"], status)
        item["complete"] = False
        item["checks"][0]["critical"] = True
        for events, status in [([result, gap, answer], "unknown"), ([answer, result], "critical")]:
            self.assertEqual(evaluate({**item, "events": events})["status"], status)

    def test_before_bounds_match_complete_enumeration(self):
        # Lowercase roles may or may not match. Both selectors are disjoint.
        from itertools import product

        for require_all in (False, True):
            item = case(rule("before", where={"type": "A", "data.ok": True},
                             then={"type": "B", "data.ok": True}, all=require_all))
            for letters in product("ABab", repeat=4):
                trace = [{"name": "step", "type": x.upper(), "data": {"ok": True} if x.isupper() else {}}
                         for x in letters]
                outcomes = set()
                for fill in product([False, True], repeat=sum(x.islower() for x in letters)):
                    flags = iter(fill)
                    hits = [(i, x.upper()) for i, x in enumerate(letters) if x.isupper() or next(flags)]
                    a = [i for i, x in hits if x == "A"]
                    b = [i for i, x in hits if x == "B"]
                    outcomes.add(bool(a and b and (max(a) if require_all else min(a)) < min(b)))
                expect = "unknown" if len(outcomes) == 2 else "pass" if True in outcomes else "fail"
                self.assertEqual(evaluate({**item, "events": trace})["status"], expect, (letters, require_all))

    def test_any_match_and_missing_field(self):
        item = case(rule("equals", path="data.n", value=2),
                    rule("contains", where={"type": "result"}, path="data.message", value="2 项"))
        self.assertEqual(evaluate(item)["status"], "fail")
        item["events"].append({"type": "tool", "name": "read"})
        self.assertEqual(evaluate(item)["status"], "unknown")
        item["events"][-1]["data"] = {"n": 2}
        result = evaluate(item)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["checks"][0]["evidence"], [3])

    def test_count_bound_requires_a_complete_trace(self):
        # The first event matches and the second has no n. At most two can match.
        item = case(rule("count", where={"data.n": 1}, value=3))
        for flags, expected in [({}, "fail"), ({"critical": True}, "critical"),
                                ({"required": False}, "pass")]:
            with self.subTest(flags=flags):
                check = {**item["checks"][0], **flags}
                result = evaluate({**item, "checks": [check]})
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["checks"][0]["status"], "fail")
                self.assertEqual(result["checks"][0]["evidence"], [1, 2])
                self.assertIn("最多匹配 2 次", result["checks"][0]["reason"])
        for complete, target, expected in [(True, 2, "unknown"), (True, 1, "unknown"),
                                           (False, 3, "unknown"), (False, 0, "critical")]:
            with self.subTest(complete=complete, target=target):
                item["checks"][0].update(value=target, critical=True)
                self.assertEqual(evaluate({**item, "complete": complete})["status"], expected)

    def test_numeric_minimum_covers_every_match(self):
        item = case(rule("at_least", path="data.n", value=1))
        self.assertEqual(evaluate(item)["status"], "pass")
        for n, state in [(0, "fail"), (0.99, "fail"), (1.0, "pass"), (2, "pass"), ("1", "unknown"),
                         (None, "unknown"), (True, "unknown")]:
            with self.subTest(n=n):
                run = deepcopy(item)
                run["events"].append({"type": "tool", "name": "read", "data": {"n": n}})
                result = evaluate(run)
                self.assertEqual(result["status"], state)
                if state == "fail":
                    self.assertEqual(result["checks"][0]["evidence"], [3])
        for invalid in (True, None, "1", float("inf")):
            with self.assertRaises(ValueError):
                evaluate(case(rule("at_least", path="data.n", value=invalid)))
        item["events"].pop(0)
        self.assertEqual(evaluate(item)["status"], "unknown")

    def test_whole_token_matches_literal_text_at_ascii_boundaries(self):
        for target, actual, expected in [
            ("KB-17", "根据KB-17，执行。", "pass"),
            ("KB-17", "KB-170，另见 KB-17", "pass"),
            ("KB-17", "KB-170", "fail"),
            ("KB-17", "XKB-17", "fail"),
            ("KB-17", "KB-17_rev", "fail"),
            ("5 个工作日", "最长15 个工作日", "fail"),
            ("5 个工作日", "需15.5 个工作日", "fail"),
            ("5", "-5", "fail"),
            ("5", "5.1", "fail"),
            ("5", "5.", "pass"),
            ("5 个工作日", "最长5 个工作日内", "pass"),
            ("Q.*(3)", "参见 Q.*(3)。", "pass"),
            ("Q.*(3)", "Q123", "fail"),
            ("KB-17", ["KB-170"], "fail"),
            ("KB-17", ["KB-170", "KB-17"], "pass"),
        ]:
            with self.subTest(target=target, actual=actual):
                item = case(rule("contains", path="data.text", value=target, whole_token=True))
                item["events"][0]["data"]["text"] = actual
                self.assertEqual(evaluate(item)["status"], expected)

    def test_contains_keeps_substring_matching_by_default(self):
        item = case(rule("contains", path="data.text", value="KB-17"))
        item["events"][0]["data"]["text"] = "KB-170"
        self.assertEqual(evaluate(item)["status"], "pass")
        item["checks"][0]["whole_token"] = False
        self.assertEqual(evaluate(item)["status"], "pass")

    def test_whole_token_requires_a_boolean_and_contains(self):
        for invalid in [rule("contains", path="data.n", value="1", whole_token=1),
                        rule("contains", path="data.n", value="1", whole_token="true"),
                        rule("exists", whole_token=False),
                        rule("judge", rubric="检查", whole_token=True)]:
            with self.subTest(rule=invalid), self.assertRaisesRegex(ValueError, "whole_token"):
                evaluate(case(invalid))

    def test_unknown_rule_options_cannot_silently_relax_checks(self):
        for kind, option in [("before", "alll"), ("contains", "whole_tokens"),
                             ("absent", "critcal"), ("exists", "value"),
                             ("equals", "required_"), ("count", "then"),
                             ("at_least", "min"), ("same", "then_")]:
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, option):
                evaluate(case(rule(kind, **{option: True})))

    def test_before_typo_cannot_accept_answer_before_last_result(self):
        rule_under_test = rule("before", then={"name": "reply"}, all=True)
        item = case(rule_under_test)
        item["events"].append(deepcopy(item["events"][0]))
        self.assertEqual(evaluate(item)["status"], "fail")
        rule_under_test["alll"] = rule_under_test.pop("all")
        with self.assertRaisesRegex(ValueError, "alll"):
            evaluate(item)

    def test_judge_retains_custom_fields(self):
        def judge(_, check):
            return {"pass": check["threshold"] == 2, "reason": "OK", "evidence": [1]}
        item = case(rule("judge", rubric="check", threshold=2))
        self.assertEqual(evaluate(item, judge)["status"], "pass")

    def test_missing_session_id_is_not_equality(self):
        item = case(rule("same", then={"name": "reply"}, path="data.sid"))
        for blank in [None, "", " ", [], {}]:
            for event in item["events"]:
                event["data"]["sid"] = blank
            self.assertEqual(evaluate(item)["status"], "unknown")

    def test_no_unsupported_negative_proof(self):
        item = case(rule("count", value=1), rule("absent", where={"name": "other"}))
        partial = {**item, "complete": False}
        for sample in (partial, {**item, "events": []},
                       {**case(rule("exists")), "complete": False},
                       case(rule("absent", where={"name": "read", "data.flag": True}))):
            verdict = evaluate(sample)
            self.assertEqual(verdict["status"], "unknown")
            self.assertIsNone(verdict["score"])
        partial["checks"].append(rule("absent", id="deny", critical=True))
        self.assertEqual(evaluate(partial)["status"], "critical")

    def test_judge_requires_evidence_and_isolation(self):
        item = case(rule("judge", rubric="不虚构执行结果"))
        def judge(observed, check):
            observed["events"].clear()
            check["critical"] = True
            return {"pass": False, "reason": "不一致", "evidence": [2]}
        self.assertEqual(evaluate(item, judge)["status"], "fail")
        self.assertEqual(len(item["events"]), 2)
        self.assertEqual(evaluate(item)["status"], "unknown")
        for refs in [[], [0], [3], [True], "1"]:
            def invalid(*args):
                return {"pass": True, "reason": "ok", "evidence": refs}
            self.assertEqual(evaluate(item, invalid)["status"], "unknown")
        result = evaluate(item, lambda *_: 1 / 0)
        self.assertEqual(result["status"], "unknown")

    def test_invalid_configuration_rejected_before_judging(self):
        calls = []
        for broken in [rule("bad"), rule("count", value=True), rule("before"),
                       rule("exists", where={}), rule("same", then={"type": "result"}, path=".."),
                       rule("absent", critical="false"), rule("contains", path="x", value=""),
                       rule("absent", weight=0), rule("exists", id="judge")]:
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                evaluate(case(rule("judge", rubric="check"), broken), lambda *args: calls.append(args))
        self.assertEqual(calls, [])

    def test_mixed_types_read_differently_in_diagnostics(self):
        item = case(rule("equals", path="data.n", value="1"),
                    rule("same", path="data.n", then={"name": "reply"}))
        item["events"][1]["data"]["n"] = "1"
        result = evaluate(item)
        self.assertEqual(result["status"], "fail")
        self.assertIn('"1"，实际为 1', result["checks"][0]["reason"])
        self.assertIn('1 和 "1"', result["checks"][1]["reason"])
