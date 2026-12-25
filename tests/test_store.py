import json
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_eval import experiment, load_example
from agent_eval.store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local" / "test.db"

    def open_store(self, evaluate=lambda data: {"seen": data}):
        store = Store(self.path, evaluate)
        self.addCleanup(store.close)
        return store

    def test_matrix_saves_one_baseline_by_id_and_reads_old_rows(self):
        data = load_example("order")
        data["variants"][1]["cases"].reverse()
        expected = experiment(data)
        s = self.open_store(experiment)
        dataset = s.save_dataset("routing", data)
        key = s.submit("replay", dataset["id"])["id"]
        s.close()

        s = self.open_store(experiment)
        raw, = s.db.execute("SELECT result FROM tasks WHERE id=?", (key,)).fetchone()
        plain = json.dumps(expected, ensure_ascii=False, separators=(",", ":"))
        self.assertLess(len(raw), len(plain))
        self.assertEqual(s.task(key)["result"], expected)
        with s.db:
            s.db.execute("UPDATE tasks SET result=? WHERE id=?", (plain, key))
        self.assertEqual(s.task(key)["result"], expected)

    def test_snapshots_survive_reopen(self):
        s = self.open_store()
        original = [{"name": "甲"}]
        d1 = s.save_dataset(" Set ", original)
        task = s.submit("score", d1["id"])
        original[0]["name"] = "乙"
        d2 = s.save_dataset("Set", original)
        s.close()
        s = self.open_store()
        self.assertEqual(s.datasets(), [d2, d1])
        self.assertEqual([d1["revision"], d2["revision"]], [1, 2])
        self.assertEqual(s.dataset(d2["id"])["data"], original)
        row = s.task(task["id"])
        self.assertEqual(row["revision"], 1)
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["result"], {"seen": [{"name": "甲"}]})
        self.assertNotIn("result", s.tasks()[0])
        self.assertEqual(s.cancel(row["id"])["status"], "completed")
        self.assertEqual(s.delete(row["id"]), {"ok": True})
        self.assertFalse(s.tasks())
        self.assertEqual(len(s.datasets()), 2)

    def test_second_service_cannot_overwrite_history(self):
        s = self.open_store()
        d = s.save_dataset("only", [1])
        with self.assertRaises(sqlite3.OperationalError):
            self.open_store()
        self.assertEqual(s.datasets(), [d])

    def test_revision_concurrency(self):
        s = self.open_store()
        with ThreadPoolExecutor(4) as pool:
            entries = list(pool.map(lambda i: s.save_dataset("v", [i]), range(10)))
        self.assertEqual(sorted(d["revision"] for d in entries), list(range(1, 11)))
        self.assertEqual([s.dataset(d["id"])["data"][0] for d in entries], list(range(10)))

    def test_cancel_running_and_queued(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def evaluate(data):
            calls.append(data)
            entered.set()
            if not release.wait(5):
                raise RuntimeError
            return {"ok": True}

        s = self.open_store(evaluate)
        self.addCleanup(release.set)
        d = s.save_dataset("v", [1])
        first = s.submit("one", d["id"])["id"]
        self.assertTrue(entered.wait(3))
        second = s.submit("two", d["id"])["id"]
        self.assertEqual([t["status"] for t in s.tasks()], ["queued", "running"])
        for key in [first, second]:
            with self.assertRaises(ValueError):
                s.delete(key)
            self.assertEqual(s.cancel(key)["status"], "cancelled")
        s.delete(second)
        last = s.submit("three", d["id"])["id"]
        self.assertGreater(last, second)
        release.set()
        s.close()
        s = self.open_store()
        self.assertEqual(calls, [[1], [1]])
        self.assertEqual(s.task(first)["status"], "cancelled")
        self.assertIsNone(s.task(first)["result"])
        self.assertEqual(s.task(last)["status"], "completed")

    def test_failure_and_interruption(self):
        def broken(data):
            raise RuntimeError("private provider response")
        s = self.open_store(broken)
        d = s.save_dataset("v", [1])
        key = s.submit("first", d["id"])["id"]
        s.close()
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                for status in ("running", "queued"):
                    conn.execute("INSERT INTO tasks(name,dataset_id,status) VALUES ('old',?,?)",
                                 (d["id"], status))
        finally:
            conn.close()
        s = self.open_store()
        self.assertEqual([r["status"] for r in s.tasks()], ["failed"] * 3)
        self.assertNotIn("private", s.task(key)["error"])
        self.assertIsNone(s.task(key)["result"])

    def test_bad_arguments(self):
        s = self.open_store()
        for bad in (None, " ", 1, "x" * 129):
            with self.assertRaises(ValueError):
                s.save_dataset(bad, [1])
        for bad in (None, [], {}, [float("nan")], [set()], [{"nested": (1, 2)}], [{"s": "\ud800"}]):
            with self.assertRaises(ValueError):
                s.save_dataset("ok", bad)
        with self.assertRaises(KeyError):
            s.submit("no dataset", 72)
        for fn in (s.dataset, s.task, s.cancel, s.delete):
            with self.assertRaises(KeyError):
                fn(73)
            for key in (True, -1, "2", 2**63, None):
                with self.assertRaises(ValueError):
                    fn(key)
