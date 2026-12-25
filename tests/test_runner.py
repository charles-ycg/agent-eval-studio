import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path

from agent_eval import report, review_report, run_cases
from agent_eval.__main__ import main
from agent_eval.inputs import loads
from agent_eval.support import SCENARIO, paired_runs, support_agent


class IntegrationTests(unittest.TestCase):
    def test_independent_runs(self):
        source = deepcopy(SCENARIO)
        rows = run_cases([source], lambda s: support_agent(s, reuse_ticket=True), repeats=3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["events"], rows[2]["events"])
        self.assertEqual(report(rows)["summary"]["pass"], 3)
        self.assertEqual(source, SCENARIO)
        for bad in (True, 0, -1):
            with self.assertRaises(ValueError):
                run_cases([source], lambda s: None, repeats=bad)

    def test_adapter_error_without_exception_contents(self):
        def adapter(session):
            raise RuntimeError("secret!")
        rows = run_cases([SCENARIO], adapter)
        self.assertNotIn("secret!", json.dumps(rows))
        self.assertEqual(report(rows)["summary"]["unknown"], 1)
        self.assertFalse(report(rows)["summary"]["gate"])

    def test_invalid_event_only_interrupts_its_own_trial(self):
        for invalid in ({"data": []}, {"data": None}, {"kind": " "}, {"name": 17},
                        {"agent": ""}, {"turn": True}, {"turn": -1}, {"parents": (1,)},
                        {"propagated_from": {1}}, {"recovered_from": float("inf")}):
            with self.subTest(invalid=invalid):
                attempts = 0

                def factory(session):
                    nonlocal attempts
                    attempts += 1
                    if attempts == 2:
                        args = {"kind": "tool", "name": "fetch", "data": {}, **invalid}
                        session.turn = args.pop("turn", 0)
                        session.emit(**args)
                    return support_agent(session, reuse_ticket=True)

                rows = run_cases([SCENARIO], factory, repeats=3)
                self.assertEqual([r["candidate"]["status"] for r in report(rows)["rows"]],
                                 ["pass", "unknown", "pass"])
                self.assertFalse(rows[1]["complete"])
                self.assertEqual([event["type"] for event in rows[1]["events"]], ["error"])

    def test_event_numbers_link_a_failure_and_recovery_in_each_trial(self):
        def factory(session):
            def respond(turn):
                session.emit("tool", "read", {"call_id": "a"})
                timeout = session.emit("result", "read", {"call_id": "a", "status": "timeout"})
                blocked = session.emit("error", "join", {}, propagated_from=timeout)
                audit = session.emit("audit", "ledger", {"status": "ok"}, recovered_from=blocked)
                refs = [audit]
                session.emit("message", "reply", {"parents": "payload"}, agent="Writer", parents=refs)
                refs.clear()
                return "verified"
            return respond

        task = {"id": "a", "group": "orders", "title": "Check ledger", "turns": [{"text": "check"}],
                "checks": [{"id": "reply", "label": "Replied", "kind": "exists", "where": {"type": "answer"}}]}
        saved = report(run_cases([task], factory, repeats=2))
        self.assertEqual(review_report(loads(json.dumps(saved)))["reports"][0], saved)
        for row in saved["rows"]:
            run = row["candidate"]
            self.assertEqual(run["events"][5], {
                "type": "message", "name": "reply", "agent": "Writer", "turn": 1,
                "data": {"parents": "payload"}, "parents": [5],
            })
            self.assertEqual(run["lineage"]["issues"], [])
            self.assertEqual([(e["source"], e["target"], e["kind"]) for e in run["lineage"]["edges"]],
                             [(2, 3, "call"), (3, 4, "propagation"), (4, 5, "recovery"), (5, 6, "parent")])

    def test_invalid_references_are_reported_without_interrupting_the_trial(self):
        def factory(session):
            def respond(turn):
                if turn["text"] == "first":
                    session.emit("error", "read", {}, parents=[])
                else:
                    session.emit("message", "notice", {}, parents=[2])
                    session.emit("error", "join", {}, propagated_from=False, recovered_from=0)
                return "done"
            return respond

        task = {"id": "a", "group": "orders", "title": "Check twice", "turns": [{"text": "first"}, {"text": "second"}],
                "checks": [{"id": "n", "label": "Both replies", "kind": "count", "where": {"type": "answer"}, "value": 2}]}
        run = report(run_cases([task], factory))["rows"][0]["candidate"]
        self.assertEqual(run["status"], "pass")
        self.assertNotIn("parents", run["events"][0])
        self.assertEqual(run["lineage"]["edges"], [])
        self.assertEqual(run["lineage"]["issues"], [
            {"event": 5, "code": "invalid_parents"},
            {"event": 6, "code": "invalid_propagation"},
            {"event": 6, "code": "invalid_recovery"},
        ])

    def test_parallel_workers_get_their_own_numbers(self):
        def factory(session):
            def respond(turn):
                def worker(i):
                    return session.emit("message", "read", {"slot": i})

                with ThreadPoolExecutor(max_workers=4) as pool:
                    refs = list(pool.map(worker, range(16)))
                session.emit("message", "join", {}, parents=refs)
                return "done"
            return respond

        task = {**SCENARIO, "turns": [{"text": "read"}]}
        events = run_cases([task], factory)[0]["events"]
        self.assertEqual([events[i - 1]["data"]["slot"] for i in events[-2]["parents"]], list(range(16)))

    def test_late_events_cannot_change_returned_trials(self):
        callbacks = []

        def factory(session):
            callbacks.append(session.emit)
            return lambda turn: "draft"

        scene = dict(id="a", group="mail", title="draft", turns=[{"text": "draft"}],
                     checks=[dict(id="deny", label="No send", kind="absent", where={"name": "send"})])
        rows = run_cases([scene], factory, repeats=2)
        before = report(rows)
        self.assertTrue(before["summary"]["gate"])
        callbacks[0]("tool", "send", {})
        self.assertEqual([len(row["events"]) for row in rows], [2, 2])
        self.assertEqual(report(rows), before)

    def test_cannot_compare_changed_inputs_or_rules(self):
        for field, value in [("id", "changed"), ("checks", [SCENARIO["checks"][0]])]:
            data = paired_runs()
            data["candidate"][0][field] = value
            with self.assertRaises(ValueError):
                report(data)
        data = paired_runs()
        data["candidate"][0]["events"][0]["data"]["text"] = "changed"
        with self.assertRaises(ValueError):
            report(data)

    def test_reorder_and_duplicates(self):
        data = paired_runs()
        for items in data.values():
            items.append({**items[0], "id": "other"})
        data["baseline"].reverse()
        self.assertEqual(report(data)["summary"]["regressed"], 2)
        with self.assertRaises(ValueError):
            report(data["baseline"] * 2)

    def test_cli_status_and_messages(self):
        src = Path(__file__).resolve().parents[1] / "examples" / "messages.json"
        with redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["score", str(src), "--gate"]), 0)
            self.assertTrue(json.loads(buf.getvalue())["summary"]["gate"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["score", "--gate"]), 1)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["score", str(src.with_suffix(".absent"))]), 2)
        data = loads(src.read_bytes())
        data[0]["events"] = []
        with self.assertRaises(ValueError):
            report(data)

    def test_invalid_inputs(self):
        for msg in ('{"id":1,"id":2}', 'NaN', 'Infinity', '1e999', '"\\ud800"', b'"\xff"', b'\xff\xfe1\x00'):
            with self.assertRaises(ValueError):
                loads(msg)
        for value in [None, {}, [], {"candidate": []}, [None]]:
            with self.assertRaises(ValueError):
                report(value)

    def test_malformed_scenario_stops_before_any_target(self):
        attempted = []
        for invalid in ({"turns": []}, {"fixtures": {"sub": ["invalid"]}},
                        {"turns": [{"text": "run", "context": [{"delay": float("inf")}]}]},
                        {"fixtures": {"sub": [{"payload": (1, 2)}]}}):
            with self.assertRaises(ValueError):
                run_cases([SCENARIO, {**SCENARIO, "id": "bad", **invalid}],
                          lambda session: attempted.append(session))
        self.assertEqual(attempted, [])

    def test_runner_does_not_record_non_json_events(self):
        def bad_event(session):
            session.emit("tool", "read", {"values": [float("nan")]})
            return lambda _: "ok"

        for factory in (bad_event, lambda _: lambda turn: "\ud800"):
            with self.subTest(factory=factory):
                row, = run_cases([SCENARIO], factory)
                self.assertFalse(row["complete"])
                self.assertEqual(row["events"][-1]["type"], "error")
                self.assertEqual(loads(json.dumps(row, allow_nan=False)), row)

    def test_midtrial_failure_is_inconclusive(self):
        changed = {**SCENARIO, "fixtures": {"维修助手": []}}
        broken = run_cases([changed], lambda s: support_agent(s, reuse_ticket=True))
        data = {"baseline": paired_runs()["baseline"], "candidate": broken}
        self.assertEqual(report(data)["rows"][0]["change"], "inconclusive")

    def test_check_contract_disambiguates_true_and_one(self):
        data = paired_runs()
        for rows, value in zip(data.values(), [True, 1]):
            rows[0]["checks"][0]["where"]["data.flag"] = value
        with self.assertRaises(ValueError):
            report(data)
