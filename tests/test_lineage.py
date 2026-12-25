"""A matching call ID is evidence of a link, never a verdict or a root cause."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from agent_eval import experiment, lineage, load_example, report
from agent_eval.inputs import loads


def event(kind, **fields):
    return {"type": kind, "name": "pickup", **fields}


def graph(*events, failed=()):
    return lineage({"events": list(events), "checks": [{"status": "fail", "evidence": list(failed)}]})


def links(view):
    return [(e["source"], e["target"], e["kind"]) for e in view["edges"]]


class LineageTests(unittest.TestCase):
    def test_crossed_reversed_and_missing_receipts(self):
        rows = report(load_example("handoff"))["rows"]
        crossed, reverse, missing, duplicate, fixed = [lineage(r["candidate"]) for r in rows]
        self.assertEqual(links(crossed), [(2, 4, "call"), (3, 5, "call")])
        self.assertEqual((crossed["first_failure"], crossed["failure_evidence"]), (2, [2, 4]))
        self.assertEqual((crossed["errors"], crossed["downstream"]), ([], []))
        self.assertEqual(links(reverse), [(3, 4, "call"), (2, 5, "call")])
        self.assertEqual(links(missing), [(2, 4, "call")])
        self.assertIsNone(missing["first_failure"])
        self.assertEqual(missing["issues"], [{"event": 3, "code": "unpaired_call"},
                                              {"event": 5, "code": "missing_call_id"}])
        self.assertEqual(duplicate["failure_evidence"], [7])
        self.assertEqual(fixed["recovered"], [])

    def test_framework_exports(self):
        folder = Path(__file__).resolve().parents[1] / "integrations"
        for path, expected in [
            ("openai_agents", [(2, 3, "call"), (4, 5, "call")]),
            ("spring-ai", [(2, 3, "call")]),
            ("langgraph/parallel", [(3, 4, "call"), (2, 5, "call")]),
        ]:
            with self.subTest(path=path):
                sample = loads((folder / path / "sample.json").read_bytes())
                run = experiment(sample)["reports"][0]["rows"][0]["candidate"]
                self.assertEqual(links(lineage(run)), expected)
                self.assertEqual(lineage(run)["issues"], [])
                if path == "openai_agents":
                    del run["events"][2]["data"]["target_agent"]
                    self.assertEqual(links(lineage(run)), expected[1:])

    def test_no_guessing_or_reuse(self):
        ask = event("tool", data={"call_id": 1})
        reply = event("result", data={"call_id": 1})
        for events in [
            [reply, ask], [ask, ask], [ask, reply, reply], [ask, reply, ask, reply],
            [ask, dict(reply, turn=2)], [ask, dict(reply, name="other")],
            [ask, dict(reply, type="dispatch")], [ask, dict(reply, data={})],
            [ask, reply, dict(ask, turn=2), dict(reply, turn=2)],
            *[[ask, dict(reply, data={"call_id": k})] for k in ("1", True, 1.0, " ", None, [], {})],
        ]:
            with self.subTest(events=events):
                view = graph(*events)
                self.assertEqual(view["edges"], [])
                self.assertEqual(len(view["issues"]), len(events))
        keyed = {"call_id": "1"}
        view = graph(ask, dict(ask, data=keyed), dict(reply, data=keyed), dict(reply, parents=[1]))
        self.assertEqual(links(view), [(2, 3, "call"), (1, 4, "call")])

    def test_failure_evidence_and_downstream_are_distinct(self):
        events = [event("tool", data={"call_id": "private", "text": "private"}),
                  event("message"), event("result", data={"call_id": "private"}),
                  event("answer", parents=[3]), event("audit", parents=[3, 4])]
        run = {"events": events, "checks": [{"status": "unknown", "evidence": [2]},
                                            {"status": "fail", "evidence": [4, 1, 4]}]}
        original = deepcopy(run)
        view = lineage(run)
        self.assertEqual((view["first_failure"], view["failure_evidence"]), (1, [1, 4]))
        self.assertEqual(view["downstream"], [3, 5])
        self.assertEqual((view["errors"], view["propagated"]), ([], []))
        self.assertNotIn("private", json.dumps(view))
        self.assertEqual(run, original)

    def test_only_recorded_propagation_and_recovery(self):
        view = graph(event("tool", data={"call_id": 0}),
                     event("result", data={"call_id": 0, "status": "timeout"}),
                     event("error", parents=[2], propagated_from=2),
                     event("message", parents=[3]),
                     event("audit", parents=[3], recovered_from=3, data={"status": "ok"}),
                     event("answer", parents=[5]), event("answer", parents=[4, 5]))
        self.assertEqual(links(view), [(1, 2, "call"), (2, 3, "propagation"), (3, 4, "parent"),
                                       (3, 5, "recovery"), (5, 6, "parent"),
                                       (4, 7, "parent"), (5, 7, "parent")])
        self.assertEqual((view["errors"], view["propagated"], view["recovered"]), ([2, 3], [3], [3]))
        self.assertEqual(view["downstream"], [4, 7])
        self.assertIsNone(view["first_failure"])
        self.assertEqual(view["issues"], [])

    def test_reject_contradictory_links_and_unconfirmed_retries(self):
        view = graph(event("answer"), event("error", propagated_from=1),
                     event("recovery", recovered_from=1, data={"status": "success"}),
                     event("recovery", recovered_from=2),
                     event("recovery", recovered_from=2, data={"state": "error", "status": "ok"}),
                     event("error", propagated_from=2, recovered_from=2),
                     event("error", propagated_from=2, turn=2),
                     event("result", data={"state": "error"}),
                     event("result", data={"status": "success"}),
                     event("answer", propagated_from=8, data={"status": "error"}), failed=[1])
        self.assertEqual(view["errors"], [2, 6, 7, 8])
        for key in ("propagated", "recovered", "downstream", "edges"):
            self.assertEqual(view[key], [])
        self.assertEqual({i["event"] for i in view["issues"]}, set(range(2, 11)))

    def test_invalid_optional_metadata_cannot_create_cycles_or_break_scoring(self):
        for parents in (1, None, {}, [False], [1.0], ["1"], [[]], [1, 1], [1, 0], [-1], [2], [3]):
            with self.subTest(parents=parents):
                case = {"id": "r", "title": "r", "group": "r",
                        "events": [event("error", parents=[2]), event("answer", parents=parents)],
                        "checks": [{"id": "a", "label": "a", "kind": "exists", "where": {"type": "answer"}}]}
                run = report([case])["rows"][0]["candidate"]
                self.assertEqual(run["status"], "pass")
                self.assertEqual(lineage(run)["edges"], [])
                self.assertEqual([i["event"] for i in lineage(run)["issues"]], [1, 2])
        self.assertFalse(graph(event("error"), event("answer", parents=[1], turn=2))["edges"])

    def test_incomplete_capture_preserves_explicit_facts(self):
        case = {"id": "r", "title": "r", "group": "r", "complete": False,
                "events": [event("tool", data={"call_id": "p1"}), event("result", data={"call_id": "p1"}),
                           event("error"), event("recovery", recovered_from=True, data={"status": "ok"})],
                "checks": [{"id": "a", "label": "a", "kind": "absent", "where": {"type": "tool"}}]}
        run = report([case])["rows"][0]["candidate"]
        self.assertEqual(run["status"], "unknown")
        view = lineage(run)
        self.assertEqual(links(view), [(1, 2, "call")])
        self.assertEqual(view["failure_evidence"], [1])
        self.assertEqual(view["downstream"], [2])
        self.assertEqual(view["errors"], [3])
        self.assertEqual(view["issues"], [{"event": 4, "code": "invalid_recovery"}])

    def test_bad_run_or_forged_evidence(self):
        for run in (None, {}, {"checks": [], "events": [None]}, {"checks": [], "events": [event("x", agent=[])]},
                    {"checks": [{}], "events": []}, {"checks": [], "events": [event("x", turn=True)]}):
            with self.assertRaises(ValueError):
                lineage(run)
        for ref in (True, 0, -1, 2, 1.0, "1", [], {}):
            with self.assertRaises(ValueError):
                graph(event("error"), failed=[ref])

    def test_long_chain_does_not_recurse(self):
        view = graph(event("error"), *(event("message", parents=[n]) for n in range(1, 5000)))
        self.assertEqual(view["downstream"], list(range(2, 5001)))
