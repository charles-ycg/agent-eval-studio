"""Exercise the same offline library and case selection routes as the browser."""

import json
import re
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from agent_eval import experiment
from agent_eval.examples import load_example
from agent_eval.inputs import compact_json
from agent_eval.store import Store
from agent_eval.web import ROOT, Handler


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.server.store = Store(":memory:", experiment)
        self.addCleanup(self.server.store.close)

    def request(self, path, data=None, *, status=200, mime="application/json", **headers):
        with closing(HTTPConnection(*self.server.server_address, timeout=4)) as conn:
            body = compact_json(data).encode() if data is not None else None
            conn.request("POST" if body else "GET", path, body, {"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.status, status, path)
            if status == 200:
                self.assertEqual(response.headers.get_content_type(), mime)
            return raw

    def test_navigation_and_assets(self):
        page = (ROOT / "ui/index.html").read_bytes()
        for path in ("/?view=annotation", "/?view=datasets&lang=en", "/?view=playground"):
            self.assertEqual(self.request(path, mime="text/html"), page)
        assets = set(re.findall(r'(?:src|href)="/([^"]+\.(?:css|js))"', page.decode()))
        self.assertTrue({"shell.js", "home.js", "lab.js", "annotation.js", "catalog.js"} <= assets)
        for file in sorted(assets):
            mime = "text/css" if file.endswith(".css") else "text/javascript"
            self.assertEqual(self.request("/" + file, mime=mime), (ROOT / "ui" / file).read_bytes())

    def test_container_includes_every_local_asset_referenced_by_the_pages(self):
        dockerfile = (ROOT.parent / "Dockerfile").read_text(encoding="utf-8").split()
        allowed = (ROOT.parent / ".dockerignore").read_text(encoding="utf-8").splitlines()
        pages = ("index.html", "models.html")
        files = {"ui/" + file for file in pages}
        for file in pages:
            source = (ROOT / "ui" / file).read_text(encoding="utf-8")
            files.update("ui/" + path for path in re.findall(r'(?:src|href)="/([^"]+\.(?:css|js|svg))"', source))
        files.update(("datasets/cli-regression.json", "datasets/creative-prompts.json"))
        for asset in sorted(files):
            self.assertIn("agent_eval/" + asset, dockerfile)
            self.assertIn("!agent_eval/" + asset, allowed)

    def test_library_is_fixed_read_only_and_local(self):
        for key, file in (("creative", "creative-prompts.json"), ("regression", "cli-regression.json")):
            path = "/api/library/" + key
            self.assertEqual(self.request(path), (ROOT / "datasets" / file).read_bytes())
            self.request(path, status=404, Host="external.invalid")
            self.request(path, {}, status=404)
        for path in ("/api/library", "/api/library/../team.json", "/api/library/creative?file=private"):
            self.request(path, status=404)
        self.assertEqual(self.server.store.datasets(), [])
        self.assertEqual(self.server.store.tasks(), [])

    def test_single_is_a_replay_of_the_original_run(self):
        team = load_example("team")
        single = json.loads(self.request("/single.json"))
        expected = next(v for v in team["variants"] if v["name"] == "single")
        self.assertEqual(single, {**team, "variants": [expected]})
        scored = json.loads(self.request("/api/experiment", single))
        self.assertEqual(scored["reports"], [experiment(team)["reports"][0]])
        self.assertEqual(json.loads(self.request("/team.json")), team)

    def test_agent_tools_replay_preserves_both_sides_of_single_agent_cases(self):
        traces = json.loads(self.request("/tools.json"))
        demo = load_example("demo")
        for side in ("baseline", "candidate"):
            expected = [case for case in demo[side] if not any(
                event["type"] == "dispatch" for event in case["events"])]
            self.assertEqual(traces[side], expected)
        result = json.loads(self.request("/api/experiment", traces))["reports"][-1]
        rows = {row["id"]: row for row in result["rows"]}
        self.assertEqual(rows["CS-01"]["candidate"]["status"], "critical")
        self.assertEqual(rows["WH-01"]["change"], "fixed")
        self.assertEqual(rows["WH-02"]["candidate"]["status"], "pass")
        self.assertEqual(self.server.store.datasets(), [])
        self.assertEqual(self.server.store.tasks(), [])

    def test_subset_keeps_all_variants_and_does_not_replace_the_source(self):
        data = load_example("team")
        data["variants"][1]["cases"].reverse()
        data["variants"][0]["cases"][0]["events"][-1]["data"]["request_id"] = 9007199254740993
        original = json.loads(self.request("/api/datasets", {"name": "audit", "data": data}))
        task = json.loads(self.request("/api/tasks", {"name": "before", "dataset_id": original["id"]}))
        ids = ["CODE-2", "DATA-1"]
        saved = json.loads(self.request("/api/datasets", {"name": "audit", "data": data, "case_ids": ids}))
        self.assertEqual(saved["revision"], original["revision"] + 1)
        self.assertEqual(json.loads(self.request(f"/api/datasets/{original['id']}/input")), data)
        selected = json.loads(self.request(f"/api/datasets/{saved['id']}/input"))
        expected = [{**v, "cases": [c for c in v["cases"] if c["id"] in ids]} for v in data["variants"]]
        self.assertEqual(selected, {**data, "variants": expected})
        scored = json.loads(self.request("/api/experiment", selected))
        self.assertEqual(len(scored["reports"]), len(expected))
        for report in scored["reports"]:
            self.assertCountEqual([row["id"] for row in report["rows"]], ids)
        history = json.loads(self.request("/api/tasks"))
        self.assertEqual([(t["id"], t["dataset_id"]) for t in history], [(task["id"], original["id"])])

    def test_subset_preserves_exact_ids_and_input_format(self):
        pair = load_example("handoff")
        for cases in pair.values():
            cases[1]["id"] = " HO-01 "
        candidates = pair["candidate"]
        for data, expected in (
            (candidates, candidates[1:2]),
            ({"candidate": candidates}, {"candidate": candidates[1:2]}),
            (pair, {key: rows[1:2] for key, rows in pair.items()}),
        ):
            body = {"name": "pair", "data": data, "case_ids": [" HO-01 "]}
            saved = json.loads(self.request("/api/datasets", body))
            self.assertEqual(json.loads(self.request(f"/api/datasets/{saved['id']}/input")), expected)

    def test_invalid_selections_and_misaligned_sources_do_not_write(self):
        body = {"name": "test", "data": load_example("handoff")}
        for value in (None, "HO-01", [], [{}], [1], ["  "], ["HO-01", "HO-01"], ["HO-01", "missing"]):
            with self.subTest(value=value):
                self.request("/api/datasets", {**body, "case_ids": value}, status=400)
        self.request("/api/datasets", {**body, "case_id": "HO-01"}, status=400)
        body["data"]["baseline"].pop()
        self.request("/api/datasets", {**body, "case_ids": ["HO-01"]}, status=400)
        self.assertEqual(self.server.store.datasets(), [])
        self.assertEqual(self.server.store.tasks(), [])
