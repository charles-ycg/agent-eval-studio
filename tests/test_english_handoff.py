"""English and Chinese versions of the same two-return experiment."""
import json
import unittest

from agent_eval import report
from agent_eval.handoff import dataset


class EnglishHandoffTests(unittest.TestCase):
    def test_translation_preserves_requests_receipts_and_bookings(self):
        original = dataset()
        english = dataset(lang="en")
        self.assertEqual(original, dataset(lang="zh"))
        self.assertNotRegex(json.dumps(english, ensure_ascii=False), r"[一-鿿]")
        for side in ("baseline", "candidate"):
            for zh, en in zip(original[side], english[side], strict=True):
                self.assertEqual(zh["id"], en["id"])
                self.assertEqual(len(en["events"]), 7)
                self.assertEqual(len(en["checks"]), 11)
                for a, b in zip(zh["events"], en["events"], strict=True):
                    if a["type"] in ("user", "answer"):
                        self.assertNotEqual(a["name"], b["name"])
                        self.assertNotEqual(a["data"]["text"], b["data"]["text"])
                        b = dict(b, name=a["name"], data=dict(b["data"], text=a["data"]["text"]))
                    self.assertEqual(a, b)

    def test_verdicts_and_evidence_are_identical(self):
        zh = report(dataset())
        en = report(dataset(lang="en"))
        self.assertEqual(zh["summary"], en["summary"])
        for a, b in zip(zh["rows"], en["rows"], strict=True):
            self.assertEqual(a["change"], b["change"])
            for side in ("baseline", "candidate"):
                def verdict(row):
                    run = row[side]
                    return run["status"], run["score"], [
                        (c["id"], c["status"], c["evidence"]) for c in run["checks"]
                    ]
                self.assertEqual(verdict(a), verdict(b))

    def test_final_answer_must_come_from_the_main_agent(self):
        data = dataset(lang="en")
        case = data["candidate"][1]
        next(e for e in case["events"] if e["type"] == "answer")["agent"] = "Billing"
        run = report(data)["rows"][1]["candidate"]
        self.assertNotEqual(run["status"], "pass")
        self.assertEqual([c["id"] for c in run["checks"] if c["status"] != "pass"], ["summary"])

    def test_unsupported_language(self):
        with self.assertRaises(ValueError):
            dataset(lang="fr")
