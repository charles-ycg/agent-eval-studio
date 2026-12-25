import json
import unittest

from agent_eval import report
from examples.safe_trace import JOBS, _project, dataset


class SafeTraceTests(unittest.TestCase):
    def test_replay_keeps_both_swaps_and_the_missing_call_id(self):
        cases = dataset()
        scored = report(cases)
        # All raw IDs, free text and the nested debug ID carry this marker.
        self.assertNotIn("demo", json.dumps([cases, scored]))
        matched, crossed, missing = [row["candidate"] for row in scored["rows"]]
        for run, status, evidence, pairs in [
            (matched, "pass", [1, 2, 3, 4], [(2, 3), (1, 4)]),
            (crossed, "fail", [2, 3], [(2, 3), (1, 4)]),
            (missing, "unknown", [3], [(1, 4)]),
        ]:
            self.assertEqual(run["status"], status)
            self.assertEqual(run["checks"][0]["evidence"], evidence)
            self.assertEqual([(e["source"], e["target"]) for e in run["lineage"]["edges"]], pairs)
        self.assertEqual(missing["events"][2]["data"], {"job_id": "job-2"})
        self.assertEqual(missing["lineage"]["issues"], [
            {"event": 2, "code": "unpaired_call"}, {"event": 3, "code": "missing_call_id"}])

        # Repair only the first mismatch. The second must still fail.
        cases[1]["events"][2]["data"]["job_id"] = "job-2"
        run = report([cases[1]])["rows"][0]["candidate"]
        self.assertEqual(run["lineage"]["failure_evidence"], [1, 4])

    def test_aliases_follow_first_use_per_field_and_checks_keep_their_targets(self):
        row = {"kind": "dispatch", "role": "Planner", "call_id": JOBS[0], "job_id": JOBS[1],
               "text": "omit", "metadata": {"job_id": "ignore"}, "parents": [1]}
        copy = _project([row, dict(row, call_id=JOBS[1], job_id=JOBS[0])])
        self.assertEqual(copy["events"][0], {"type": "dispatch", "agent": "Planner", "name": "render",
                                             "data": {"call_id": "call-1", "job_id": "job-1"}})
        self.assertEqual([c["where"]["data.job_id"] for c in copy["checks"][-2:]], ["job-2", "job-1"])

    def test_a_matching_receipt_for_an_unrelated_job_cannot_change_the_task(self):
        rows = []
        for job in (JOBS[0], "demo-other"):
            rows.append({"kind": "dispatch", "role": "Planner", "call_id": job, "job_id": job})
            rows.append(dict(rows[-1], kind="result", role="Renderer"))
        case = dataset()[0] | _project(rows)
        run = report([case])["rows"][0]["candidate"]
        self.assertEqual(run["status"], "fail")
        self.assertEqual([c["id"] for c in run["checks"] if c["status"] != "pass"], ["job-3"])

    def test_unknown_labels_and_invalid_ids_cannot_be_exported(self):
        row = {"kind": "result", "role": "Renderer", "call_id": "demo-call", "job_id": JOBS[0]}
        for change in [{"kind": "demo-note"}, {"role": "demo-role"}, {"call_id": " "}, {"job_id": True}]:
            with self.assertRaises(ValueError) as error:
                _project([row | change])
            self.assertNotIn("demo-", str(error.exception))
