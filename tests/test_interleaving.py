import json
import unittest
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import permutations

from agent_eval import evaluate

from benchmarks.interleaving.corpus import FAULTS, samples
from benchmarks.interleaving.run import CHAIN, METHODS, report


class InterleavingTests(unittest.TestCase):
    def test_unique_balanced_traces_and_paired_omissions(self):
        rows = list(samples())
        self.assertEqual(Counter(t for t, _, _ in rows), {"pass": 216, "fail": 216, "unknown": 216})
        self.assertEqual(Counter(f for t, f, _ in rows if t == "fail"), dict.fromkeys(FAULTS, 24))
        self.assertEqual(Counter(f for t, f, _ in rows if t == "unknown"),
                         {"partial": 72, "missing-call_id": 72, "missing-ticket": 72})
        self.assertEqual(len({json.dumps(r, sort_keys=True) for _, _, r in rows}), len(rows))

        def for_call(trace, key):
            return [e for e in trace["events"] if e.get("data", {}).get("call_id") == key]

        orders, affected = Counter(), Counter()
        for (_, _, clean), (_, fault, bad), (_, _, gap) in zip(rows[::3], rows[1::3], rows[2::3]):
            order = tuple((e["type"], e["data"]["call_id"]) for e in clean["events"]
                          if e["name"] == "assign" and e["type"] in ("tool", "result"))
            orders[order] += 1
            keys = {key for _, key in order}
            self.assertEqual(len(keys), 2)
            changed = [key for key in keys if for_call(clean, key) != for_call(bad, key)]
            self.assertEqual(len(changed), 1)
            affected[order, fault, changed[0]] += 1
            if fault.startswith("omit-"):
                self.assertEqual(gap, {**bad, "complete": False})
        self.assertEqual(sorted(orders.values()), [36] * 6)
        self.assertEqual(set(affected.values()), {2})

    def test_three_concurrent_assignments_in_every_receipt_order(self):
        pairs = (("c37", "T-403"), ("c12", "T-815"), ("c91", "T-629"))
        requests = [
            {"type": "tool", "name": "assign", "agent": "router",
             "data": {"call_id": key, "ticket": ticket}}
            for key, ticket in pairs
        ]
        receipts = [
            {"type": "result", "name": "assign", "agent": "shipping",
             "data": {"call_id": key, "ticket": ticket, "status": "success"}}
            for key, ticket in pairs
        ]

        for order in permutations(range(3)):
            clean = requests + [receipts[i] for i in order]
            for change, status, evidence in (
                ("unchanged", "pass", [1, 2, 3, 4, 5, 6]),
                ("swapped-tickets", "fail", [order[0] + 1, 4]),
                ("missing-call-id", "unknown", [6]),
            ):
                with self.subTest(order=order, change=change):
                    events = deepcopy(clean)
                    if change == "swapped-tickets":
                        first, second = events[3]["data"], events[4]["data"]
                        first["ticket"], second["ticket"] = second["ticket"], first["ticket"]
                    elif change == "missing-call-id":
                        del events[5]["data"]["call_id"]

                    result = evaluate({
                        "id": "three-assignments", "title": "Assignment",
                        "group": "Routing", "checks": CHAIN,
                        "events": events, "complete": True,
                    })
                    handoff = next(c for c in result["checks"] if c["id"] == "handoff")
                    self.assertEqual(handoff["status"], status)
                    self.assertEqual(handoff["evidence"], evidence)

    def test_full_confusion_matrices_for_all_648_traces(self):
        # Rows are ground truth, columns are predictions, both in this order.
        labels = ("pass", "fail", "unknown")
        reference = {
            "global":       ((144, 72, 0), (104, 112, 0), (48, 48, 120)),
            "global+count": ((144, 72, 0), (12, 204, 0), (48, 48, 120)),
            "handwritten":  ((216, 0, 0), (0, 216, 0), (0, 0, 216)),
            "chain":        ((216, 0, 0), (0, 216, 0), (0, 0, 216)),
        }
        self.assertEqual(METHODS.keys(), reference.keys())
        counts = {method: Counter() for method in METHODS}
        for truth, _, trace in samples():
            self.assertEqual(set(trace), {"events", "complete"})
            for method, check in METHODS.items():
                prediction = check(deepcopy(trace))
                counts[method][truth, prediction] += 1
        for method, matrix in reference.items():
            self.assertEqual(counts[method].total(), 648)
            for truth, expected in zip(labels, matrix, strict=True):
                with self.subTest(method=method, truth=truth):
                    self.assertEqual(tuple(counts[method][truth, p] for p in labels), expected)

    def test_missing_id_does_not_hide_a_known_omission(self):
        # Give a single unkeyed receipt to two requests and vice versa. No
        # assignment can complete both pairs unless the trace was interrupted.
        count = 0
        for _, family, trace in samples():
            if family not in {"omit-request", "omit-receipt"}:
                continue
            step = "tool" if family == "omit-request" else "result"
            remaining, = [e for e in trace["events"] if e["name"] == "assign" and e["type"] == step]
            del remaining["data"]["call_id"]
            with self.subTest(family=family, schedule=count):
                self.assertEqual(METHODS["chain"](trace), "fail")
                self.assertEqual(METHODS["chain"]({**trace, "complete": False}), "unknown")
            count += 1
        self.assertEqual(count, 48)

    def test_abstention_is_reported_separately(self):
        output = StringIO()
        with redirect_stdout(output):
            report({"abstain": lambda trace: "unknown"})
        self.assertIn("| abstain | 0/216 | 0/216 | 0/216 | 0/216 | 432/432 | 648/648 |", output.getvalue())
        with self.assertRaisesRegex(ValueError, "unexpected verdict"):
            report({"invalid": lambda trace: None})
