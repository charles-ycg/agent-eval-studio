import unittest

from agent_eval import report
from examples.support import paired_runs


class SupportExampleTest(unittest.TestCase):
    def test_same_answer_but_lost_ticket(self):
        result = report(paired_runs())
        row, = result["rows"]
        a, b = row["baseline"], row["candidate"]
        self.assertEqual(a["events"][-1], b["events"][-1])
        self.assertEqual((a["score"], b["score"]), (100, 66.67))
        self.assertEqual((a["status"], b["status"], row["change"]), ("pass", "fail", "regressed"))
        failed, = [c for c in b["checks"] if c["status"] == "fail"]
        self.assertEqual(failed["id"], "ticket")
        self.assertEqual([b["events"][i-1]["data"]["ticket"] for i in failed["evidence"]],
                         ["R-914", "NEW"])
        self.assertFalse(result["summary"]["gate"])

    def test_two_bad_resumes_cannot_combine_into_one_good_handoff(self):
        for position in (7, 8):
            with self.subTest(second_resume=position + 1):
                pair = paired_runs()
                baseline = pair["baseline"][0]
                events = baseline["events"]
                events[6]["data"]["device"] = "PJ-99"  # Correct ticket, wrong device.
                # Wrong ticket, correct device. Try before and after the first receipt.
                events[position:position] = pair["candidate"][0]["events"][6:position]
                result = report([baseline])
                self.assertFalse(result["summary"]["gate"])
                run = result["rows"][0]["candidate"]
                self.assertEqual(run["status"], "fail")
                failed, = [c for c in run["checks"] if c["status"] == "fail"]
                self.assertEqual((failed["id"], failed["evidence"]), ("resume_once", [7, position + 1]))

    def test_missing_ticket_is_inconclusive(self):
        case = paired_runs()["baseline"][0]
        del case["events"][6]["data"]["ticket"]
        result = report([case])
        run = result["rows"][0]["candidate"]
        self.assertFalse(result["summary"]["gate"])
        self.assertEqual((run["status"], run["score"]), ("unknown", None))
