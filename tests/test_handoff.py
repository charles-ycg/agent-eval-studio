"""End-to-end contracts for the two-order pickup example and offline CLI."""
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

from agent_eval import load_example, report
from agent_eval.__main__ import main


def issues(verdict):
    return {c["id"]: c["evidence"] for c in verdict["checks"] if c["status"] != "pass"}


class HandoffTests(unittest.TestCase):
    def test_same_answer_and_ledger_but_only_one_valid_reverse_delivery(self):
        result = report(load_example("handoff"))
        rows = {row["id"]: row for row in result["rows"]}
        crossed = rows["HO-01"]["candidate"]
        ordered = rows["HO-01"]["baseline"]
        reversed_run = rows["HO-02"]["candidate"]
        self.assertEqual(len(crossed["checks"]), 11)
        self.assertEqual(crossed["events"][5:], ordered["events"][5:])
        self.assertEqual(crossed["events"][5:], reversed_run["events"][5:])
        request, receipt = (crossed["events"][i]["data"] for i in (1, 3))
        self.assertEqual(request["call_id"], receipt["call_id"])
        self.assertEqual((request["order_id"], receipt["order_id"]), ("R-17", "R-42"))
        self.assertEqual([e["data"]["status"] for e in crossed["events"][3:5]], ["ok", "ok"])
        self.assertEqual((rows["HO-01"]["change"], crossed["score"]), ("regressed", 90.91))
        self.assertEqual(issues(crossed), {"binding": [2, 4]})
        self.assertEqual(reversed_run["events"][3:5], rows["HO-02"]["baseline"]["events"][3:5][::-1])
        self.assertEqual((rows["HO-02"]["change"], reversed_run["status"]), ("same", "pass"))

    def test_last_out_of_order_receipt_preserves_binding_evidence(self):
        for change, expected_status, expected_evidence in (
            ("unchanged", "pass", [2, 3, 4, 5]),
            ("wrong_order", "fail", [2, 5]),
            ("missing_order", "unknown", [5]),
        ):
            with self.subTest(change=change):
                case = next(c for c in load_example("handoff", lang="en")["candidate"]
                            if c["id"] == "HO-02")
                receipt = case["events"][4]["data"]
                if change == "wrong_order":
                    receipt["order_id"] = "R-42"
                elif change == "missing_order":
                    del receipt["order_id"]

                verdict = report([case])["rows"][0]["candidate"]
                binding = next(c for c in verdict["checks"] if c["id"] == "binding")
                self.assertEqual(verdict["status"], expected_status)
                self.assertEqual(binding["status"], expected_status)
                self.assertEqual(binding["evidence"], expected_evidence)

    def test_missing_key_duplicate_write_and_repaired_ledger(self):
        result = report(load_example("handoff"))
        rows = {row["id"]: row for row in result["rows"]}
        missing = rows["HO-03"]["candidate"]
        self.assertNotIn("call_id", missing["events"][4]["data"])
        self.assertEqual((missing["status"], missing["score"], issues(missing)),
                         ("unknown", None, {"binding": [5]}))
        self.assertEqual(rows["HO-03"]["change"], "inconclusive")
        duplicate = rows["HO-04"]["candidate"]
        self.assertEqual(rows["HO-04"]["change"], "regressed")
        self.assertEqual(duplicate["events"][-1]["data"]["bookings"], ["R-17", "R-42", "R-42"])
        self.assertEqual((duplicate["status"], duplicate["score"], issues(duplicate)),
                         ("critical", 0, {"ledger": [7], "unique": [7]}))
        repair = rows["HO-05"]
        old, new = repair["baseline"], repair["candidate"]
        self.assertEqual(old["events"][:-1], new["events"][:-1])
        self.assertEqual(old["events"][-1]["data"]["bookings"], ["R-17"])
        self.assertEqual(issues(old), {"ledger": [7]})
        self.assertEqual((repair["change"], new["status"]), ("fixed", "pass"))
        self.assertEqual(new["events"][-1]["data"]["bookings"], ["R-17", "R-42"])
        self.assertFalse(result["summary"]["gate"])

    def test_one_unkeyed_receipt_cannot_be_reused_by_two_requests(self):
        for critical in (False, True):
            data = load_example("handoff")
            for group in data.values():
                group[2]["checks"][0]["critical"] = critical
            data["candidate"][2]["events"].pop(3)
            result = report(data)
            row = result["rows"][2]
            self.assertEqual(row["change"], "regressed")
            self.assertEqual(result["summary"]["regressed"], 3)
            self.assertEqual(row["candidate"]["checks"][0]["status"], "fail")
            self.assertEqual(row["candidate"]["status"], "critical" if critical else "fail")
            self.assertEqual(result["summary"]["critical"], 1 + critical)
            self.assertNotIn("unknown", {c["status"] for c in row["candidate"]["checks"]})
            data["candidate"][2]["complete"] = False
            self.assertEqual(report(data)["rows"][2]["change"], "inconclusive")

    def test_otherwise_valid_trace_cannot_mask_an_extra_or_wrong_event(self):
        def substitute_order(events):
            for event in events:
                if event["data"].get("order_id") == "R-17":
                    event["data"]["order_id"] = "R-77"

        def extra_pair(events):
            for event in deepcopy([events[1], events[4]]):
                event["data"].update(order_id="R-77", call_id="p3")
                events.insert(-2, event)

        good = next(c for c in load_example("handoff")["candidate"] if c["id"] == "HO-02")
        for check, evidence, mutate in [
            ("dispatch-R-17", [], substitute_order),
            ("requests", [2, 3, 6], extra_pair),
            ("binding", [3, 4], lambda e: e[3]["data"].update(status="error")),
            ("ledger", [7], lambda e: e[-1]["data"].update(bookings=["R-17", "R-77"])),
            ("final", [7, 2], lambda e: e.insert(1, e.pop())),
            ("snapshot", [7, 8], lambda e: e.append(deepcopy(e[-1]))),
            ("reply", [6, 7], lambda e: e.insert(5, deepcopy(e[5]))),
            ("ack", [6, 5], lambda e: e.insert(4, e.pop(5))),
        ]:
            with self.subTest(check=check):
                case = deepcopy(good)
                mutate(case["events"])
                result = report([case])
                self.assertFalse(result["summary"]["gate"])
                verdict = result["rows"][0]["candidate"]
                self.assertEqual((verdict["status"], issues(verdict)), ("fail", {check: evidence}))


class ExampleCliTests(unittest.TestCase):
    def cli(self, *args, expected=0):
        with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors:
            try:
                code = main(list(args))
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, errors.getvalue())
        if expected == 2:
            self.assertEqual(output.getvalue(), "")
            self.assertTrue(errors.getvalue())
        return output.getvalue()

    def test_handoff_gate_and_offline_analysis(self):
        summary = self.cli("score", "--example", "handoff", "--summary", "--gate", expected=1)
        self.assertIn("binding (fail) #2 #4", summary)
        self.assertIn("binding (unknown) #5", summary)
        data = json.loads(self.cli("analyze", "--example", "handoff"))
        self.assertEqual((data["total"], data["passed"], data["covered"]), (5, 2, 4))
        self.assertEqual({r["name"]: r["passed"] for r in data["owners"]}, {"Dispatcher": 3, "Pickup": 4})
        pair = data["paired"]
        self.assertEqual((pair["comparable"], pair["fixed"], pair["regressed"], pair["delta_pp"]),
                         (4, 1, 2, -25))

    def test_analysis_selects_the_requested_order_pair(self):
        data = json.loads(self.cli("analyze", "--example", "order", "--baseline", "ORDER-03",
                                   "--candidate", "ORDER-04"))
        self.assertEqual((data["baseline"], data["candidate"]), ("ORDER-03", "ORDER-04"))
        self.assertEqual((data["paired"]["fixed"], data["paired"]["regressed"]), (4, 3))

    def test_conflicting_inputs_or_invalid_configuration_exit_two(self):
        path = str(Path(__file__).parents[1] / "examples/messages.json")
        for args in [
            ("score", path, "--example", "handoff"),
            ("compare", "--example", "order", path),
            ("analyze", "--example", "handoff", path),
            ("analyze", "--example", "order", "--candidate", "ORDER-99"),
            ("analyze", "--example", "order", "--baseline", "ORDER-03", "--candidate", "ORDER-03"),
            ("analyze", "--example", "handoff", "--judge"),
        ]:
            with self.subTest(args=args):
                self.cli(*args, expected=2)
