"""Observable violations, missing evidence and valid interleavings are different outcomes."""
import unittest
from copy import deepcopy
from itertools import permutations, product

from agent_eval import analyze, evaluate, experiment, report


def hop(kind, call, ticket):
    return {"type": kind, "name": "send", "agent": "router" if kind == "tool" else "desk",
            "data": {"call": call, "ticket": ticket}}


def rule():
    return dict(id="route", label="Join the right ticket", owner="router", kind="chain",
                key="data.call", same_fields=["data.ticket"],
                steps=[dict(where={"type": "tool"}, expect={"agent": "router"}),
                       dict(where={"type": "result"}, expect={"agent": "desk"})])


def task():
    return dict(id="pair", title="Route two tickets", group="tickets", checks=[rule()],
                events=[hop("tool", 1, "A"), hop("tool", "1", "B"),
                        hop("result", "1", "B"), hop("result", 1, "A")])


class ChainTests(unittest.TestCase):
    def decision(self, case, status, evidence):
        result = evaluate(case)
        self.assertEqual(result["status"], status)
        check, = result["checks"]
        self.assertEqual(check["evidence"], evidence)
        self.assertEqual(check["status"], "fail" if status == "critical" else status)

    def test_interleaving_and_unrelated_work(self):
        case = task()
        case["events"].insert(2, {"type": "answer", "name": "draft"})
        self.decision(case, "pass", [1, 2, 4, 5])

    def test_swapped_receipts_both_look_successful(self):
        case = task()
        third, fourth = case["events"][2:]
        third["data"]["ticket"], fourth["data"]["ticket"] = "A", "B"
        self.decision(case, "fail", [2, 3])
        case["checks"][0]["critical"] = True
        case["complete"] = False
        self.decision(case, "critical", [2, 3])

    def test_missing_data_does_not_prove_a_violation(self):
        for key in ("call", "ticket"):
            for value in ("", None, {}, []):
                with self.subTest(key=key, value=value):
                    case = task()
                    case["events"][2]["data"][key] = value
                    self.decision(case, "unknown", [3])
        case = task()
        del case["events"][2]["agent"]
        self.decision(case, "unknown", [3])
        case["events"][2]["agent"] = "other"
        self.decision(case, "fail", [2, 3])

    def test_keys_are_not_coerced_and_instances_are_not_reused(self):
        case = task()
        case["events"][2]["data"]["call"] = True
        self.decision(case, "unknown", [3])
        case = task()
        case["events"].append(deepcopy(case["events"][2]))
        self.decision(case, "fail", [3, 5])
        case = task()
        events = case["events"]
        events[1], events[2] = events[2], events[1]
        self.decision(case, "fail", [2, 3])

    def test_complete_and_incomplete(self):
        case = task()
        case["events"].pop()
        self.decision(case, "fail", [1])
        case["complete"] = False
        self.decision(case, "unknown", [1, 2, 3])
        case["complete"] = True
        case["events"] = [{"type": "answer", "name": "draft"}]
        self.decision(case, "fail", [])
        case["events"] = []
        self.decision(case, "unknown", [])

    def test_missing_roles_must_still_allow_at_least_one_ordered_group(self):
        baseline = task()
        baseline["checks"][0].update(critical=True, steps=[
            {"where": {"type": "tool", "agent": "router"}},
            {"where": {"type": "result", "agent": "desk"}}])
        baseline["events"] = [hop("tool", 1, "A"), hop("result", 1, "A")]
        request, receipt = deepcopy(baseline["events"])
        del request["agent"], receipt["agent"]
        other = dict(receipt, data={"call": "1", "ticket": "A"})
        conflict = dict(receipt, data={"ticket": "B"})
        for events in ([request], [receipt, request], [request, other], [request, conflict]):
            with self.subTest(events=events):
                candidate = dict(baseline, events=events)
                refs = list(range(1, len(events) + 1))
                self.decision(candidate, "critical", refs)
                self.decision(dict(candidate, complete=False), "unknown", refs)
                result = report({"baseline": [baseline], "candidate": [candidate]})
                self.assertEqual(result["summary"]["critical"], 1)
                self.assertEqual(result["rows"][0]["change"], "regressed")
        self.decision(dict(baseline, events=[request, receipt]), "unknown", [1, 2])
        self.decision(dict(baseline, events=[request, dict(receipt, data={})]), "unknown", [1, 2])
        self.decision(dict(baseline, events=[*baseline["events"], request]), "unknown", [3])
        self.decision(dict(baseline, events=[*baseline["events"], other]), "unknown", [3])

    def test_many_optional_steps_with_known_keys_do_not_exhaust_the_search(self):
        case = task()
        for step in case["checks"][0]["steps"]:
            step["where"].update(step.pop("expect"))
        requests = [hop("tool", i, "A") for i in range(32)]
        case["events"] = [*requests, hop("result", 0, "B")]
        for event in case["events"]:
            del event["agent"]
        self.decision(case, "fail", list(range(1, 34)))
        case["events"][-1]["data"]["ticket"] = "A"
        self.decision(case, "unknown", list(range(1, 34)))

    def test_no_candidates_left_after_applying_step_constraints(self):
        case = task()
        first = case["checks"][0]["steps"][0]
        first["where"]["agent"] = "router"
        first["expect"] = {"data.status": "ok"}
        case["events"] = [{"type": "tool", "name": "send", "data": {"call": 1, "status": "bad"}}]
        self.decision(case, "fail", [1])
        self.decision(dict(case, complete=False), "unknown", [1])
        first["expect"] = {"data.call": 2}
        self.decision(case, "fail", [1])

    def test_unrelated_gap_does_not_mask_a_known_missing_step(self):
        case = task()
        case["checks"][0]["critical"] = True
        case["events"].pop()
        del case["events"][2]["agent"]
        self.decision(case, "critical", [1])
        case["complete"] = False
        self.decision(case, "unknown", [3])
        case = task()
        del case["events"][2]["data"]["call"]
        self.decision(case, "unknown", [3])

    def test_one_unkeyed_receipt_cannot_cover_two_requests(self):
        baseline = task()
        baseline["checks"][0]["critical"] = True
        for event in baseline["events"]:
            event["data"]["ticket"] = "A"
        case = deepcopy(baseline)
        case["events"].pop()
        del case["events"][2]["data"]["call"]
        self.decision(case, "critical", [1, 2, 3])
        result = report({"baseline": [baseline], "candidate": [case]})
        self.assertEqual(result["rows"][0]["change"], "regressed")
        self.assertEqual(result["summary"]["critical"], 1)
        paired = analyze(result)["paired"]
        self.assertEqual((paired["comparable"], paired["regressed"]), (1, 1))
        case["complete"] = False
        self.decision(case, "unknown", [3])

    def test_unkeyed_step_must_fit_known_fields_and_both_neighbors(self):
        case = task()
        case["checks"][0]["steps"].append({"where": {"type": "audit"}})
        request, receipt, audit = hop("tool", 1, "A"), hop("result", None, "A"), hop("audit", 1, "A")
        for pos, events in [(1, [receipt, request, audit]), (3, [request, audit, receipt]),
                            (2, [request, hop("result", None, "C"), audit])]:
            with self.subTest(pos=pos):
                self.decision(dict(case, events=events), "fail", [1, 2, 3])
                self.decision(dict(case, events=events, complete=False), "unknown", [pos])
        case["events"] = [request, receipt, audit]
        self.decision(case, "unknown", [2])
        del receipt["data"]["ticket"]
        self.decision(case, "unknown", [2])

    def test_compatible_receipts_may_need_reassignment(self):
        case = task()
        case["events"][2:] = [hop("result", None, None), hop("result", None, "A")]
        self.decision(case, "unknown", [3, 4])
        case["events"][2:] = reversed(case["events"][2:])
        self.decision(case, "unknown", [3, 4])
        case["events"][2]["data"]["ticket"] = "C"
        self.decision(case, "fail", [1, 2, 3, 4])

    def test_unkeyed_steps_still_count_when_the_trace_is_complete(self):
        request, receipt = hop("tool", None, "A"), hop("result", None, "A")
        for events in ([receipt], [request], [request, request, receipt], [request, receipt, receipt],
                       [receipt, request], [request, hop("result", None, "B")],
                       [hop("tool", 1, "A"), hop("result", 1, "A"), receipt]):
            with self.subTest(events=events):
                self.decision(dict(task(), events=events), "fail", list(range(1, len(events) + 1)))
                gaps = [i for i, e in enumerate(events, 1) if e["data"]["call"] is None]
                self.decision(dict(task(), events=events, complete=False), "unknown", gaps)
        self.decision(dict(task(), events=[request, receipt]), "unknown", [1, 2])

    def test_three_steps_in_every_order_with_every_key_mask(self):
        case = task()
        case["checks"][0]["steps"].append({"where": {"type": "audit"}})
        kinds = ("tool", "result", "audit")
        for order in permutations(kinds):
            for keys in product((1, None), repeat=3):
                with self.subTest(order=order, keys=keys):
                    case["events"] = [hop(kind, key, "A") for kind, key in zip(order, keys)]
                    expected = "fail" if order != kinds else "unknown" if None in keys else "pass"
                    self.assertEqual(evaluate(case)["status"], expected)

    def test_unkeyed_steps_must_fit_each_other(self):
        baseline = task()
        baseline["checks"][0]["steps"].append({"where": {"type": "audit"}})
        baseline["checks"][0]["critical"] = True
        baseline["events"] = [hop(kind, 1, "A") for kind in ("tool", "result", "audit")]
        case = deepcopy(baseline)
        for event in case["events"][1:]:
            del event["data"]["call"]
        self.decision(case, "unknown", [2, 3])
        case["events"][1:] = reversed(case["events"][1:])
        result = report({"baseline": [baseline], "candidate": [case]})
        self.assertEqual(result["summary"]["critical"], 1)
        self.assertEqual(result["rows"][0]["change"], "regressed")
        self.assertEqual(analyze(result)["paired"]["comparable"], 1)
        self.decision(dict(case, complete=False), "unknown", [2, 3])
        case["events"] = [hop("tool", 1, None), hop("result", None, "A"), hop("audit", None, "B")]
        self.decision(case, "critical", [1, 2, 3])
        self.decision(dict(case, complete=False), "unknown", [1, 2, 3])

    def test_unknown_requests_and_receipts_must_all_be_accounted_for(self):
        case = task()
        case["events"] = [hop("tool", 1, "A"), hop("tool", None, "B"), hop("tool", None, "C"),
                          hop("result", 2, "B"), hop("result", None, "A"), hop("result", None, "D")]
        self.decision(case, "fail", [1, 2, 3, 4, 5, 6])
        self.decision(dict(case, complete=False), "unknown", [2, 3, 5, 6])
        case["events"][-1]["data"]["ticket"] = "C"
        self.decision(case, "unknown", [2, 3, 5, 6])
        case["events"] = [hop("tool", 1, "X"), hop("result", None, "X"), hop("result", None, "Y"),
                          hop("tool", None, "Y"), hop("tool", None, "Z"), hop("result", 2, "Z")]
        self.decision(case, "fail", [1, 2, 3, 4, 5, 6])
        self.decision(dict(case, complete=False), "unknown", [2, 3, 4, 5])

    def test_an_uncertain_step_cannot_reuse_an_already_complete_key(self):
        case = task()
        case["checks"][0]["steps"] = [{"where": {"data.phase": kind}} for kind in ("tool", "result")]
        case["events"] = [hop("tool", 1, "A"), hop("tool", None, "A"),
                          hop("result", 1, "A"), hop("result", 1, "A")]
        for event in case["events"][:3]:
            event["data"]["phase"] = event["type"]
        self.assertEqual(evaluate(case)["status"], "fail")
        case["events"][-1]["data"]["call"] = "1"
        self.decision(case, "unknown", [2, 4])

    def test_many_interchangeable_requests_still_require_exact_field_counts(self):
        case = task()
        case["events"] = ([hop("tool", None, {"code": [1], "cost": 0.0}) for _ in range(32)] +
                          [hop("result", None, {"cost": -0.0, "code": [1]}) for _ in range(32)])
        self.decision(case, "unknown", list(range(1, 65)))
        case["events"][-1]["data"]["ticket"]["code"] = [True]
        self.decision(case, "fail", list(range(1, 65)))
        del case["events"][32]["data"]["ticket"]
        self.decision(case, "fail", list(range(1, 65)))
        case["checks"][0]["same_fields"].append("data.zone")
        for event in case["events"][1:]:
            event["data"]["zone"] = "U"
        self.decision(case, "fail", list(range(1, 65)))
        case["events"][-1]["data"]["ticket"]["code"] = [1]
        self.decision(case, "unknown", list(range(1, 65)))

    def test_step_constraints_apply_to_nested_shared_fields_and_keys(self):
        for source, parent, field in product(("where", "expect"), (False, True), ("id", "team")):
            with self.subTest(source=source, parent=parent, field=field):
                baseline = task()
                steps = [{"where": {"type": name}} for name in ("dispatch", "result")]
                target = 0 if field == "id" else 1
                value = 1 if field == "id" else "Billing"
                path = f"data.job.{field}"
                constraint = {"data.job": {field: value}} if parent else {path: value}
                steps[target].setdefault(source, {}).update(constraint)
                baseline["checks"][0].update(critical=True, owner="Dispatch", steps=steps,
                                             key=path if field == "id" else "data.id",
                                             same_fields=[path if field == "team" else "data.team"])
                other = {"team": "Billing"} if field == "id" else {"id": 1}
                baseline["events"] = [dict(type=name, name="route", data={**other, "job": {field: value}})
                                      for name in ("dispatch", "result")]
                self.decision(baseline, "pass", [1, 2])
                case = deepcopy(baseline)
                del case["events"][target]["data"]["job"]
                self.decision(case, "unknown", [target + 1])
                case["events"][1 - target]["data"]["job"][field] = 2 if field == "id" else "Returns"
                self.decision(case, "critical", [1, 2])
                result = report({"baseline": [baseline], "candidate": [case]})
                self.assertEqual(result["summary"]["critical"], 1)
                self.assertEqual(result["rows"][0]["change"], "regressed")
                self.assertEqual(analyze(result)["paired"]["comparable"], 1)
                self.assertNotIn("job", case["events"][target]["data"])

    def test_each_possible_step_respects_its_own_field_constraint(self):
        case = task()
        case["checks"][0]["steps"] = [
            {"where": {"type": "tool"}},
            {"where": {"type": "result", "data.phase": "done", "data.ticket": "A"}},
            {"where": {"type": "result", "data.phase": "audit"}, "expect": {"data.call": 1}}]
        case["events"] = [hop("tool", 1, "A"), hop("result", 1, "A"), hop("result", 1, "A")]
        for event in case["events"][1:]:
            del event["data"]["ticket"]
            del event["data"]["call"]
        self.decision(case, "unknown", [2, 3])
        case["events"][0]["data"]["call"] = "1"
        self.decision(case, "fail", [1, 2, 3])
        case["events"][0]["data"]["call"] = 1
        case["events"][0]["data"]["ticket"] = "B"
        self.decision(case, "fail", [1, 2, 3])

    def test_optional_incompatible_receipt_need_not_belong_to_a_group(self):
        case = task()
        first, second = case["checks"][0]["steps"]
        first["expect"]["data.call"] = 1
        second["where"]["data.phase"] = "received"
        case["events"] = [hop("tool", 1, "A"), hop("result", 1, "A"), hop("result", 2, "B")]
        case["events"][1]["data"]["phase"] = "received"
        self.decision(case, "unknown", [3])
        case["events"][2]["agent"] = "other"
        self.decision(case, "unknown", [3])

    def test_missing_expected_field_still_constrains_the_same_group(self):
        baseline = task()
        baseline["checks"][0].update(critical=True, key="data.id", same_fields=["data.team"],
                                     steps=[{"where": {"type": "dispatch"}},
                                            {"where": {"type": "result"}, "expect": {"data.team": "Billing"}}])
        baseline["events"] = [dict(type=kind, name="route", data={"id": 1, "team": "Billing"})
                              for kind in ("dispatch", "result")]
        case = deepcopy(baseline)
        del case["events"][1]["data"]["team"]
        self.decision(case, "unknown", [2])
        case["events"][0]["data"]["team"] = "Returns"
        self.decision(case, "critical", [1, 2])
        result = report({"baseline": [baseline], "candidate": [case]})
        self.assertEqual(result["summary"]["critical"], 1)
        self.assertEqual(result["rows"][0]["change"], "regressed")
        self.assertEqual(analyze(result)["paired"]["comparable"], 1)
        missing_source = deepcopy(case)
        del missing_source["events"][0]["data"]["id"]
        self.decision(missing_source, "critical", [1, 2])
        del case["events"][1]["data"]["id"]
        self.decision(case, "critical", [1, 2])
        case["events"][0]["data"]["team"] = "Billing"
        self.decision(case, "unknown", [2])

    def test_confirmed_request_cannot_be_skipped_when_another_selector_is_uncertain(self):
        baseline = task()
        check = baseline["checks"][0]
        check["critical"] = True
        check["steps"][1]["where"] = {"data.phase": "received"}
        request, receipt = hop("tool", 1, "A"), hop("result", 1, "A")
        request["data"]["phase"], receipt["data"]["phase"] = "sent", "received"
        baseline["events"] = [request, receipt]
        missing_phase = hop("tool", 1, "A")
        self.decision(baseline, "pass", [1, 2])
        self.decision(dict(baseline, events=[missing_phase, receipt]), "unknown", [1])
        self.decision(dict(baseline, events=[missing_phase], complete=False), "unknown", [1])
        for events, evidence in [([missing_phase], [1]), ([request, receipt, missing_phase], [1, 3]),
                                 ([missing_phase, request, receipt], [1, 2])]:
            with self.subTest(evidence=evidence):
                candidate = dict(baseline, events=events)
                self.decision(candidate, "critical", evidence)
                result = report({"baseline": [baseline], "candidate": [candidate]})
                self.assertEqual(result["summary"]["critical"], 1)
                self.assertEqual(result["rows"][0]["change"], "regressed")
                self.assertEqual(analyze(result)["paired"]["comparable"], 1)
        self.decision(dict(baseline, events=[request, receipt, missing_phase], complete=False),
                      "critical", [1, 3])
        self.decision(dict(baseline, events=[request, hop("result", 1, "A")]), "unknown", [2])
        self.decision(dict(baseline, events=[request, receipt, hop("result", 1, "A")]), "unknown", [3])

    def test_mixed_selectors_with_missing_keys_do_not_create_a_receipt(self):
        case = task()
        case["checks"][0]["steps"] = [{"where": {"type": "tool"}}, {"where": {"data.phase": "received"}}]
        case["events"] = [hop("tool", None, "A"), hop("tool", None, "A")]
        self.decision(case, "fail", [1, 2])
        case["events"][1] = hop("result", 1, "A")
        self.decision(case, "unknown", [1, 2])

    def test_search_limit_keeps_the_gate_closed(self):
        case = task()
        case["events"] = [hop(kind, None, None) for kind in ("tool", "result") for _ in range(400)]
        result = report([case], lang="en")
        self.assertFalse(result["summary"]["gate"])
        run = result["rows"][0]["candidate"]
        self.assertEqual(run["status"], "unknown")
        self.assertIn("search limit", run["checks"][0]["reason"])

    def test_multiple_steps_nested_fields_and_overlap(self):
        case = task()
        check = case["checks"][0]
        check["steps"].append({"where": {"type": "audit"}})
        case["events"].extend([hop("audit", 1, "A"), hop("audit", "1", "B")])
        self.decision(case, "pass", list(range(1, 7)))
        case["events"][-1]["data"]["ticket"] = {"ticket": "B"}
        self.decision(case, "fail", [2, 6])
        case = task()
        case["checks"][0]["steps"][1]["where"] = {"name": "send"}
        self.decision(case, "unknown", [1, 2])
        case["events"] = [hop("tool", 1, "A"), hop("result", 1, "A"), hop("tool", 1, "A")]
        self.decision(case, "fail", [1, 2, 3])

    def test_bad_config_fails_before_any_judge(self):
        for invalid in [{"same_field": ["data.ticket"]}, {"key": ".id"}, {"owner": " "}, {"same_fields": ["x", "x"]},
                        {"steps": [{}]}, {"steps": [{"where": {"type": "x"}}] * 2},
                        {"steps": [{"where": {"type": "x"}}, {"where": {"type": "y"}, "extra": 1}]},
                        {"steps": [{"where": {"type": "x"}}, {"where": {"type": "y"}, "expect": []}]}]:
            case = task()
            case["checks"].insert(0, {"id": "a", "kind": "judge", "label": "A", "rubric": "Check"})
            case["checks"][1].update(invalid)
            calls = []
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                experiment([case], judge=lambda *args: calls.append(args))
            self.assertFalse(calls)

    def test_english_chain_errors_do_not_include_user_values(self):
        step = {"where": {"type": "private-value"}}
        for invalid, hint in [({"key": ".private-value"}, "valid key path"),
                              ({"same_fields": ["private-value"] * 2}, "unique field paths"),
                              ({"steps": [step, {}]}, "where selector"),
                              ({"steps": [step, step]}, "different where")]:
            case = task()
            case["checks"][0].update(invalid, id="private-value")
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, hint) as error:
                    evaluate(case, lang="en")
                self.assertNotIn("private-value", str(error.exception))
