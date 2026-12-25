import json
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from agent_eval import experiment
from agent_eval.__main__ import main
from agent_eval.store import Store
from agent_eval.support import paired_runs
from agent_eval.web import Handler


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.store = Store(":memory:", experiment)
        self.addCleanup(self.server.store.close)

    def request(self, path, payload=None, headers=None, *, view=False):
        with_connection = HTTPConnection(*self.server.server_address, timeout=4)
        try:
            with_connection.request("GET" if payload is None else "POST", path, body=payload,
                                    headers={"Content-Type": "application/json", **(headers or {})})
            res = with_connection.getresponse()
            data = res.read()
            if view:
                return res.status, data, res.getheader("X-Agent-Eval-View")
            return res.status, data
        finally:
            with_connection.close()

    def test_cli_reads_only_the_explicit_input_once(self):
        self.assertEqual(self.request("/input.json")[0], 404)
        output = StringIO()
        with TemporaryDirectory() as folder:
            f = Path(folder) / "sample.json"
            raw = json.dumps(paired_runs()).encode()
            f.write_bytes(raw)
            with patch.object(ThreadingHTTPServer, "serve_forever", autospec=True) as run, redirect_stdout(output):
                self.assertEqual(main(["serve", str(f), "--db", ":memory:", "--lang", "en", "--port", "0"]), 0)
            started = run.call_args.args[0]
            self.assertEqual(output.getvalue(), f"http://127.0.0.1:{started.server_port}/?input=1&lang=en\n")
            f.write_text("changed after startup")
        with patch.object(self.server, "startup_input", started.startup_input, create=True):
            self.assertEqual(self.request("/input.json"), (200, raw))
            self.assertEqual(self.request("/input.json?path=other.json")[0], 404)
            self.assertEqual(self.request("/input.json", headers={"Host": "example.org"})[0], 404)
            self.assertEqual(self.api("datasets"), [])
            self.assertEqual(self.api("tasks"), [])

    def test_import_scored_report_keeps_original_verdict_without_rescoring_or_saving(self):
        raw = json.dumps(paired_runs())
        path = "/api/preview?lang=en"
        status, body, kind = self.request(path, raw, view=True)
        self.assertEqual((status, kind), (200, None))
        matrix = json.loads(body)
        self.assertEqual(matrix, experiment(paired_runs(), lang="en"))
        with patch("agent_eval.web.experiment", side_effect=AssertionError("rescored report")):
            for document in (matrix, matrix["reports"][1]):
                status, body, kind = self.request(path, json.dumps(document), view=True)
                self.assertEqual((status, kind), (200, "report"))
                self.assertEqual(json.loads(body)["reports"], matrix["reports"])
            matrix["variants"][0]["summary"]["total"] += 1
            for invalid in (matrix, {"schema": "agent-eval.aggregate.v1", "groups": []}):
                status, body = self.request(path, json.dumps(invalid))
                self.assertEqual(status, 400)
                self.assertIn("full", json.loads(body)["error"])
        self.assertEqual(self.api("datasets"), [])
        self.assertEqual(self.api("tasks"), [])

    def test_startup_accepts_read_only_report(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "experiment.json"
            raw = json.dumps(experiment(paired_runs()), indent=2).encode()
            path.write_bytes(raw)
            with (patch.object(ThreadingHTTPServer, "serve_forever", autospec=True) as run,
                  patch("agent_eval.web.prepare", side_effect=AssertionError("parsed as input")),
                  redirect_stdout(StringIO())):
                self.assertEqual(main(["serve", str(path), "--db", ":memory:", "--port", "0"]), 0)
            self.assertEqual(run.call_args.args[0].startup_input, raw)

    def test_bind_to_loopback_unless_container_explicitly_enabled(self):
        for setting, host in [("", "127.0.0.1"), ("0", "127.0.0.1"), ("1", "0.0.0.0")]:
            with self.subTest(setting=setting), patch.dict("os.environ", {"AGENT_EVAL_CONTAINER": setting}), \
                    patch("agent_eval.web.ThreadingHTTPServer") as start, redirect_stdout(StringIO()):
                self.assertEqual(main(["serve", "--db", ":memory:", "--port", "9867"]), 0)
                start.assert_called_once_with((host, 9867), Handler)

    def test_rejects_bad_cli_inputs_before_starting_the_server(self):
        with TemporaryDirectory() as folder, patch("agent_eval.web.ThreadingHTTPServer") as start:
            path = Path(folder) / "input.json"
            for data in [b"{", b"[]", b" " * (2097152 + 1), b'{"variants":[]}', b'{"rows":[],"summary":{}}']:
                path.write_bytes(data)
                with redirect_stderr(StringIO()):
                    self.assertEqual(main(["serve", str(path), "--db", ":memory:"]), 2)
            start.assert_not_called()

    def test_empty_body_is_not_reported_as_too_large(self):
        status, message = self.request("/api/experiment", b"")
        self.assertEqual(status, 400)
        self.assertIn("nonempty", json.loads(message)["error"])
        status, message = self.request("/api/experiment", b"x", {"Content-Length": "2097153"})
        self.assertEqual(status, 413)
        self.assertIn("2 MiB", json.loads(message)["error"])

    def test_replay_and_local_target(self):
        for path, n in (("/demo.json", 7), ("/support.json", 1)):
            status, data = self.request(path)
            self.assertEqual(status, 200)
            status, report = self.request("/api/evaluate", data)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(report)["summary"]["total"], n)
        for path in ("/", "/?example=handoff", "/app.js", "/history.js", "/style.css",
                     "/replay.js", "/replay.css", "/logo.svg"):
            self.assertEqual(self.request(path)[0], 200)

    def api(self, path, payload=None, expected=200):
        body = None if payload is None else json.dumps(payload).encode()
        status, data = self.request("/api/" + path, body)
        self.assertEqual(status, expected, data[:240])
        return json.loads(data)

    def completed_task(self, path):
        deadline = time.monotonic() + 3
        detail = self.api(path)
        while detail["status"] in ("queued", "running") and time.monotonic() < deadline:
            time.sleep(0.01)
            detail = self.api(path)
        self.assertEqual(detail["status"], "completed")
        return detail

    def test_replay_save_run_and_history(self):
        data = {"variants": [{"name": key, "cases": rows} for key, rows in paired_runs().items()]}
        expected = self.api("experiment", data)
        self.assertEqual(expected["variants"][1]["summary"]["regressed"], 1)
        self.assertEqual(self.api("datasets"), [])
        data["request_id"] = 9934567890123456789
        saved = self.api("datasets", {"name": "工单", "data": data})
        newer = self.api("datasets", {"name": "工单", "data": data["variants"][0]["cases"]})
        self.assertEqual(self.api("datasets"), [newer, saved])
        self.assertEqual(self.api(f"datasets/{saved['id']}")["data"], data)
        status, editable = self.request(f"/api/datasets/{saved['id']}/input")
        self.assertEqual(status, 200)
        self.assertIn(b'\n  "variants"', editable)
        self.assertEqual(json.loads(editable), data)
        task = self.api("tasks", {"name": "验证", "dataset_id": saved["id"]})
        path = f"tasks/{task['id']}"
        detail = self.completed_task(path)
        self.assertEqual(detail["revision"], 1)
        self.assertEqual(detail.pop("result"), expected)
        self.assertEqual(self.api(path + "/result"), expected)
        self.assertEqual(self.api("tasks"), [detail])
        self.assertEqual(self.api(path + "/cancel", {}), detail)
        self.assertEqual(self.api(path + "/delete", {}), {"ok": True})
        self.api(path, expected=404)
        self.assertEqual(self.api("tasks"), [])

    def test_export_preserves_large_ids(self):
        pair = paired_runs()
        key = 9007199254740993
        pair["candidate"][0]["events"][2]["data"]["external_id"] = key
        result = self.api("experiment", pair)
        self.assertEqual(result["reports"][1]["rows"][0]["candidate"]["events"][2]["data"]["external_id"], key)
        self.api("tasks/99999/result", expected=404)

    def test_invalid_requests_do_not_persist(self):
        before = self.api("datasets")
        self.api("datasets", {"name": "bad", "data": {"variants": []}}, expected=400)
        self.assertEqual(self.api("datasets"), before)
        self.api("tasks", {"name": "bad", "dataset_id": True}, expected=400)
        self.api("tasks", {"name": "bad", "dataset_id": 9999}, expected=404)
        self.api("tasks/1/delete", expected=404)

    def test_invalid_task_language_is_rejected_before_queueing(self):
        saved = self.api("datasets", {"name": "support", "data": paired_runs()})
        for lang in ("fr", "", None, True, [], {}):
            with self.subTest(lang=lang):
                self.api("tasks", {"name": "bad", "dataset_id": saved["id"], "lang": lang}, expected=400)
        self.assertEqual(self.api("tasks"), [])

    def test_every_ingress_rejects_a_mixed_experiment(self):
        pair = paired_runs()
        mixed = {"candidate": pair["baseline"], "variants": [{"name": "bad", "cases": pair["candidate"]}]}
        before = self.api("datasets")
        for endpoint in ("evaluate", "experiment"):
            self.api(endpoint, mixed, expected=400)
        self.api("datasets", {"name": "mixed", "data": mixed}, expected=400)
        self.assertEqual(before, self.api("datasets"))

    def test_compare_scored_rows_without_rescoring_or_saving(self):
        old = [{"id": "a", "status": "fail", "complete": True},
               {"id": "b", "status": "pass", "complete": True}]
        new = [{**old[1], "status": "unknown"}, {**old[0], "status": "pass"}]
        before = self.api("datasets"), self.api("tasks")
        view = self.api("compare", {"baseline": old, "candidate": new})
        self.assertEqual(view["rows"], [{"id": "b", "change": "inconclusive"},
                                         {"id": "a", "change": "fixed"}])
        self.assertEqual(view["summary"]["fixed"], 1)
        self.assertFalse(view["summary"]["gate"])
        self.assertEqual(before, (self.api("datasets"), self.api("tasks")))
        for payload in ({"baseline": old}, {"candidate": new}, {"baseline": old, "candidate": new[:1]},
                        {"baseline": old, "candidate": old + new}, paired_runs()):
            self.api("compare", payload, expected=400)

    def test_history_comparison_uses_selected_candidates_in_both_directions(self):
        good, bad = paired_runs().values()
        tasks, refs = [], []
        for model, base, selected in (("old", good, bad), ("new", bad, good)):
            data = {"variants": [{"name": "original", "cases": base},
                                 {"name": "pick", "model": model, "prompt": "p", "version": "v1",
                                  "cases": selected}]}
            dataset = self.api("datasets", {"name": "orders", "data": data})
            key = self.api("tasks", {"name": "orders", "dataset_id": dataset["id"]})["id"]
            tasks.append(self.completed_task(f"tasks/{key}"))
            refs.append({"task_id": key, "variant": "pick"})
        before = self.server.store.db.total_changes
        with (patch("agent_eval.reporting.score_validated", side_effect=AssertionError),
              patch("agent_eval.rules._check", side_effect=AssertionError)):
            for i, change in enumerate(("fixed", "regressed")):
                left, right = tasks[i], tasks[1-i]
                choices = self.api(f"tasks/{left['id']}/variants?lang=en")
                self.assertEqual(choices, [{"name": v["name"], "summary": v["summary"]}
                                           for v in left["result"]["variants"]])
                body = {"baseline": refs[i], "candidate": refs[1-i]}
                status, raw, kind = self.request("/api/compare-tasks?lang=en", json.dumps(body), view=True)
                self.assertEqual((status, kind), (200, "report"))
                pair = json.loads(raw)
                self.assertEqual(self.api("preview", pair), pair)
                base, current = pair["reports"]
                self.assertEqual(base["rows"][0]["change"], "single")
                self.assertIsNone(base["summary"]["baseline_pass"])
                self.assertEqual(current["rows"][0]["change"], change)
                self.assertEqual(current["summary"][change], 1)
                for variant, task, side in zip(pair["variants"], (left, right), ("baseline", "candidate")):
                    source = task["result"]
                    self.assertEqual(variant["name"], f"#{task['id']} · pick")
                    for field in ("model", "prompt", "version"):
                        self.assertEqual(variant[field], source["variants"][1][field])
                    self.assertEqual(current["rows"][0][side], source["reports"][1]["rows"][0]["candidate"])
        self.assertEqual(self.server.store.db.total_changes, before)
        self.assertEqual([self.api(f"tasks/{t['id']}") for t in tasks], tasks)

    def test_task_selection_is_strict_and_separate_from_compact_outcomes(self):
        ref = {"task_id": 1, "variant": "pick"}
        body = {"baseline": ref, "candidate": {**ref, "task_id": 2}}
        self.api("tasks/1/variants", expected=404)
        self.api("compare-tasks", body, expected=404)
        self.api("compare", body, expected=400)
        error = self.api("compare-tasks?lang=en", {"PRIVATE": float("nan")}, expected=400)["error"]
        self.assertIn("valid JSON", error)
        self.assertNotIn("PRIVATE", error)
        rows = [{"id": "a", "status": "pass", "complete": True}]
        for invalid in ([], {}, {"baseline": rows, "candidate": rows}, {**body, "trace": []},
                        {**body, "candidate": {**ref, "variant": "other"}},
                        {**body, "baseline": {**ref, "extra": 1}}, {**body, "baseline": {"task_id": 1}}):
            self.api("compare-tasks", invalid, expected=400)
        for key in (True, 1.0, "1", 0, -1, 2**63):
            self.api("compare-tasks", {**body, "baseline": {**ref, "task_id": key}}, expected=400)
        with patch.object(self.server.store, "task", return_value={"status": "completed",
                                                                  "result": experiment(paired_runs())}):
            error = self.api("compare-tasks?lang=en", body, expected=400)["error"]
            self.assertIn("variant", error)
            self.assertNotIn("pick", error)

    def test_task_comparison_rejects_unfinished_legacy_and_inconsistent_results(self):
        matrix = experiment(paired_runs(), lang="en")
        body = {"baseline": {"task_id": 1, "variant": "Candidate"},
                "candidate": {"task_id": 2, "variant": "Candidate"}}
        for state in ("queued", "running", "cancelled", "failed", "completed"):
            if state == "completed":
                del matrix["reports"][0]["rows"][0]["candidate"]["lineage"]
            with patch.object(self.server.store, "task", return_value={"status": state, "result": matrix}):
                hint = "lineage" if state == "completed" else "completed"
                self.assertIn(hint, self.api("tasks/1/variants?lang=en", expected=400)["error"])
                self.api("compare-tasks", body, expected=400)
        changed = paired_runs()
        for group in changed.values():
            group[0]["events"][0]["data"]["text"] = "PRIVATE_REQUEST"
        for suffix, hint in (("", "用户输入"), ("?lang=en", "user inputs")):
            results = [{"status": "completed", "result": experiment(data, lang="en")}
                       for data in (paired_runs(), changed)]
            with patch.object(self.server.store, "task", side_effect=results):
                error = self.api("compare-tasks" + suffix, body, expected=400)["error"]
                self.assertIn(hint, error)
                self.assertNotIn("PRIVATE_REQUEST", error)

    def test_english_handoff_includes_local_evidence(self):
        status, data = self.request("/handoff.json?lang=en")
        self.assertEqual(status, 200)
        data = json.loads(data)
        result = self.api("experiment?lang=en", data)
        self.assertEqual([v["name"] for v in result["variants"]], ["Baseline", "Candidate"])
        candidate = result["reports"][1]
        self.assertEqual(candidate["breakdown"]["covered"], 4)
        check = candidate["rows"][0]["candidate"]["checks"][0]
        self.assertEqual(check["evidence"], [2, 4])
        self.assertTrue(check["reason"].isascii(), check["reason"])

        saved = self.api("datasets", {"name": "pickups", "data": data})
        payload = {"name": "replay", "dataset_id": saved["id"]}
        english = self.api("tasks", {**payload, "lang": "en"})
        default = self.api("tasks", payload)
        chinese = self.api("tasks", {**payload, "lang": "zh"})
        zh = self.api("experiment", data)
        self.assertEqual([v["name"] for v in zh["variants"]], ["基线版", "候选版"])
        for task, expected in ((english, result), (default, zh), (chinese, zh)):
            path = f"tasks/{task['id']}"
            self.assertEqual(self.completed_task(path)["result"], expected)
            self.assertEqual(self.api(path + "/result"), expected)

    def test_matrix_examples_run_from_the_workbench(self):
        for path, expected in [("/team.json", [2, 3, 2, 2, 3, 3]), ("/handoff.json", [4, 2]), ("/swarm.json", [4, 4, 4, 4, 4, 4, 6, 7]),
                               ("/order.json", [9, 4, 12, 13]), ("/retry.json", [2, 2, 2, 3])]:
            with self.subTest(path=path):
                status, data = self.request(path)
                self.assertEqual(status, 200)
                report = self.api("experiment", json.loads(data))
                self.assertEqual([v["summary"]["pass"] for v in report["variants"]], expected)

    def test_saved_input_near_limit_can_be_previewed(self):
        data = paired_runs()["candidate"]
        data[0]["events"][0]["data"]["samples"] = ["test"] * 280000
        body = json.dumps({"name": "紧凑数据", "data": data}, separators=(",", ":")).encode()
        status, saved = self.request("/api/datasets", body)
        self.assertEqual(status, 200)
        status, raw = self.request(f"/api/datasets/{json.loads(saved)['id']}/input")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), data)
        self.assertEqual(self.request("/api/experiment", raw)[0], 200)

    def test_exponents_must_fit_the_preview_limit_after_serialization(self):
        data = paired_runs()["candidate"]
        data[0]["events"][0]["data"]["samples"] = "SAMPLES"
        template = json.dumps({"name": "数字", "data": data}, separators=(",", ":")).encode()
        before = self.api("datasets")
        for count, expected in [(150001, 413), (149000, 200)]:
            body = template.replace(b'"SAMPLES"', b'[' + b'1e10,' * (count-1) + b'1e10]')
            self.assertLess(len(body), 2 * 1024 * 1024)
            status, reply = self.request("/api/datasets", body)
            self.assertEqual(status, expected)
            if expected == 413:
                self.assertIn("2 MiB", json.loads(reply)["error"])
                self.assertEqual(self.api("datasets"), before)
            else:
                saved = json.loads(reply)
                self.assertEqual(saved["revision"], 1)
                status, raw = self.request(f"/api/datasets/{saved['id']}/input")
                self.assertEqual(status, 200)
                self.assertEqual(self.request("/api/experiment", raw)[0], 200)

    def test_history_keeps_original_but_marks_unreliable_comparisons(self):
        base = paired_runs()["baseline"][0]
        incomplete = {**base, "complete": False, "checks": [
            {"id": "resume", "label": "不恢复工单", "kind": "absent", "where": {"type": "resume"}, "critical": True}
        ]}
        complete = {**incomplete, "complete": True, "events": [base["events"][0]]}
        result = experiment({"variants": [{"name": key, "cases": [run]}
                             for key, run in (("a", incomplete), ("b", complete), ("c", complete))]})

        def review():
            with patch.object(self.server.store, "task", return_value={"result": result}):
                conn = HTTPConnection(*self.server.server_address, timeout=4)
                try:
                    conn.request("GET", "/api/tasks/1/result")
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read()), result)
                    return response.getheader("X-Comparison")
                finally:
                    conn.close()

        self.assertIsNone(review())
        row = result["reports"][2]["rows"][0]
        self.assertEqual(row["baseline"]["status"], "critical")
        self.assertEqual(row["candidate"]["status"], "pass")
        self.assertEqual(row["change"], "inconclusive")
        # An earlier version classified interrupted critical traces as ordinary fixes.
        row["change"] = "fixed"
        self.assertEqual(review(), "unavailable")
        row["change"] = "inconclusive"
        row["candidate"]["events"][0]["data"]["text"] = "另一项任务"
        self.assertEqual(review(), "unavailable")

    def test_limits(self):
        self.assertEqual(self.request("/../LICENSE")[0], 404)
        self.assertEqual(self.request("/", headers={"Host": "external.invalid"})[0], 404)
        self.assertEqual(self.request("/api/evaluate", b"{}", {"Origin":"https://external.invalid"})[0], 403)
        self.assertEqual(self.request("/api/evaluate", b"{}", {"Content-Type":"text/plain"})[0], 415)
        self.assertEqual(self.request("/api/evaluate", b"{")[0], 400)
