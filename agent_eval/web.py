"""Local-only report workbench. Only explicit saves persist. No remote judge."""
import json
import os
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

from .examples import load_example
from .inputs import InputError, compact_json, loads
from .likelihood import perplexity
from .model_data import SCHEMA
from .model_eval import attach_files, model_report
from .playground import OFFLINE, Playground
from .public_benchmarks import catalog
from .reporting import (
    comparable_history,
    compare_outcomes,
    experiment,
    is_report,
    prepare,
    report,
)
from .review import compare_tasks, review, task_runs
from .selectors import text
from .store import MAX_BYTES, DatasetTooLarge, Store

ROOT = Path(__file__).parent
LIBRARY = {
    "/api/library/creative": "creative-prompts.json",
    "/api/library/regression": "cli-regression.json",
}


def _subset(data, requested):
    """Filter validated, aligned inputs by exact ID, keeping each variant's original order."""
    if (not isinstance(requested, list) or not requested
            or not all(text(key) for key in requested) or len(set(requested)) != len(requested)):
        raise InputError("Select unique case IDs. 请选择不重复的用例编号。")
    keep = set(requested)

    def pick(cases):
        selected = [case for case in cases if case["id"] in keep]
        if len(selected) != len(keep):
            raise InputError("Check the selected case IDs. 请核对所选用例编号。")
        return selected

    if isinstance(data, list):
        return pick(data)
    if "variants" in data:
        return {**data, "variants": [{**v, "cases": pick(v["cases"])} for v in data["variants"]]}
    return {**data, **{k: pick(data[k]) for k in ("baseline", "candidate") if k in data}}


_COMPARE_TASKS = ("/api/compare-tasks", "/api/compare-tasks?lang=en")
_PLAYGROUND = ("/api/playground", "/api/playground?lang=en")


def _recorded(data):
    return is_report(data) or (isinstance(data, dict) and data.get("schema") == "agent-eval.aggregate.v1"
                               and not {"candidate", "variants"}.intersection(data))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Avoid logging paths and user-supplied content.

    def _send(self, data, mime="application/json", code=200, *, comparable=True, recorded=False, session=None):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if session:
            self.send_header("X-Playground-Session", session)
        if recorded:
            self.send_header("X-Agent-Eval-View", "report")
        if not comparable:
            self.send_header("X-Comparison", "unavailable")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        addr = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get("Host") == addr
                and self.headers.get("Origin") in (None, "http://" + addr))

    def do_GET(self):
        if not self._local():
            return self.send_error(404)
        if self.path in _PLAYGROUND:
            lab = getattr(self.server, "playground", None)
            return self._send(compact_json(lab.info if lab else OFFLINE).encode(),
                              session=lab.session if lab else None)
        if self.path in LIBRARY:
            return self._send((ROOT / "datasets" / LIBRARY[self.path]).read_bytes())
        if self.path == "/single.json":
            team = load_example("team")
            single = next(v for v in team["variants"] if v["name"] == "single")
            return self._send(compact_json({**team, "variants": [single]}).encode())
        if self.path == "/tools.json":
            cases = _subset(load_example("demo"), ["CS-01", "WH-01", "CS-02", "KB-01", "WH-02"])
            return self._send(compact_json(cases).encode())
        if self.path == "/api/model/catalog":
            return self._send(compact_json(catalog()).encode())
        if self.path in ("/api/model/demo", "/api/model/language-demo"):
            path = "model_demo.json" if self.path.endswith("/demo") else "language_demo.json"
            return self._send((ROOT / path).read_bytes())
        if self.path.startswith("/api/"):
            return self._api("GET", None)
        if self.path == "/input.json" and getattr(self.server, "startup_input", None) is not None:
            self._send(self.server.startup_input)
            return
        if self.path in ("/support.json", "/retry.json", "/handoff.json", "/handoff.json?lang=en"):
            resource, _, query = self.path.partition("?")
            data = load_example(resource[1:-5], lang="en" if query == "lang=en" else "zh")
            self._send(json.dumps(data, ensure_ascii=False, indent=2).encode())
            return
        files = {"/": ("ui/index.html", "text/html"),
                 "/models": ("ui/models.html", "text/html"),
                 "/models.css": ("ui/models.css", "text/css"),
                 "/models.js": ("ui/models.js", "text/javascript"),
                 "/logo.svg": ("ui/logo.svg", "image/svg+xml"),
                 "/history.js": ("ui/history.js", "text/javascript"),
                 "/home.js": ("ui/home.js", "text/javascript"),
                 "/replay.js": ("ui/replay.js", "text/javascript"),
                 "/replay.css": ("ui/replay.css", "text/css"),
                 "/team.json": ("team.json", "application/json"),
                 "/app.js": ("ui/app.js", "text/javascript"),
                 "/style.css": ("ui/style.css", "text/css"),
                 "/order.json": ("order.json", "application/json"),
                 "/swarm.json": ("swarm.json", "application/json"),
                 "/demo.json": ("demo.json", "application/json")}
        for module in ("shell", "lab", "annotation", "catalog"):
            files[f"/{module}.js"] = (f"ui/{module}.js", "text/javascript")
            files[f"/{module}.css"] = (f"ui/{module}.css", "text/css")
        route = self.path.split("?", 1)[0] if self.path.startswith(("/?", "/models?")) else self.path
        if route not in files:
            return self.send_error(404)
        path, mime = files[route]
        self._send((ROOT / path).read_bytes(), mime)

    def do_POST(self):
        if self.path in _PLAYGROUND:
            try:
                return self._playground()
            except ConnectionError:
                return  # The user may stop waiting while the model is still working.
        if not self._local() or not self.path.startswith("/api/"):
            return self.send_error(403)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size <= 0:
                return self._error("Send a nonempty JSON request body.")
            if size > MAX_BYTES:
                return self._error("Input exceeds 2 MiB. Use score or compare.", 413)
            data = loads(self.rfile.read(size), lang="en" if self.path.endswith("?lang=en") else "zh")
        except (ValueError, RecursionError, OverflowError) as exc:
            if self.path in _COMPARE_TASKS:
                return self._error("Send valid JSON with baseline and candidate." if self.path.endswith("?lang=en")
                                   else "请提供包含 baseline 和 candidate 的有效 JSON。")
            return self._error(exc)
        self._api("POST", data)

    def _playground(self):
        en = self.path.endswith("?lang=en")
        addr = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [addr] or self.headers.get_all("Origin") != ["http://" + addr]:
            return self._error("Use the local workbench URL." if en else "请从本机工作台地址发送。", 403)
        lab = getattr(self.server, "playground", None)
        if not lab:
            return self._error("Set EVAL_MODEL_URL and EVAL_MODEL_NAME, then restart with serve --playground."
                               if en else "请设置 EVAL_MODEL_URL 和 EVAL_MODEL_NAME，再用 serve --playground 启动。", 403)
        if self.headers.get_all("X-Playground-Session") != [lab.session]:
            return self._error("Reload and confirm the destination again." if en else "请刷新页面并重新确认目标。", 403)
        if len(self.headers.get_all("Content-Type", [])) != 1 or self.headers.get_content_type() != "application/json":
            return self._error("Send application/json." if en else "请发送 application/json。", 415)
        sizes = self.headers.get_all("Content-Length", [])
        if len(sizes) != 1 or not re.fullmatch("[0-9]{1,10}", sizes[0]) or "Transfer-Encoding" in self.headers:
            return self._error("Send one JSON body with Content-Length." if en else "请发送带 Content-Length 的 JSON。")
        size = int(sizes[0])
        if size > 96 * 1024:
            return self._error("Request exceeds 96 KiB." if en else "请求超过 96 KiB。", 413)
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError
            data = loads(raw)
        except (ValueError, RecursionError, OverflowError):
            return self._error("Send valid UTF-8 JSON." if en else "请发送有效的 UTF-8 JSON。")
        code, result = lab.send(data, en)
        self._send(compact_json(result).encode(), code=code)

    def _error(self, exc, code=400):
        self._send(json.dumps({"error": str(exc)[:240]}).encode(), code=code)

    def _api(self, method, data):
        lang = "en" if self.path.endswith("?lang=en") else "zh"
        try:
            if method == "POST" and self.path in ("/api/model/attach", "/api/model/attach?lang=en"):
                raw = compact_json(attach_files(data)).encode()
                if len(raw) > MAX_BYTES:
                    return self._error("Combined runs exceed 2 MiB. Use model attach and model score.", 413)
                return self._send(raw)
            if method == "POST" and self.path in ("/api/model/preview", "/api/model/preview?lang=en"):
                return self._send(compact_json(model_report(data, lang=lang, web=True)).encode())
            if method == "POST" and self.path in ("/api/model/ppl", "/api/model/ppl?lang=en"):
                return self._send(compact_json(perplexity(data, lang=lang)).encode())
            if method == "POST" and self.path in ("/api/preview", "/api/preview?lang=en"):
                recorded = _recorded(data)
                view = review(data, lang=lang) if recorded else experiment(data, lang=lang)
                return self._send(compact_json(view).encode(), recorded=recorded)
            if method == "POST" and self.path in _COMPARE_TASKS:
                view = self._compare_tasks(data, lang)
                return self._send(compact_json(view).encode(), recorded=True)
            variants = re.fullmatch(r"/api/tasks/([0-9]{1,19})/variants(?:\?lang=en)?", self.path)
            if method == "GET" and variants:
                runs = self._task_runs(int(variants[1]), lang)
                choices = [{"name": name, "summary": config["summary"]} for name, (config, _, _) in runs.items()]
                return self._send(compact_json(choices).encode())
            result = self._route(method, data, lang)
            comparable = not self.path.endswith("/result") or comparable_history(result["reports"])
            editable = self.path.endswith("/input")
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2 if editable else None).encode()
            if editable and len(payload) > MAX_BYTES:
                # Keep a previously accepted input small enough to preview again.
                payload = compact_json(result).encode()
            self._send(payload, comparable=comparable)
        except KeyError:
            self._error("Record not found. Refresh the list." if lang == "en" else "未找到该记录，请刷新列表。", 404)
        except DatasetTooLarge as exc:
            self._error(exc, 413)
        except (ValueError, RecursionError, OverflowError, TypeError) as exc:
            self._error(exc)

    def _task_runs(self, key, lang):
        try:
            task = self.server.store.task(key)
            if task["status"] == "completed":
                return task_runs(task["result"])
        except (KeyError, ValueError, TypeError, RecursionError, OverflowError) as exc:
            if isinstance(exc, KeyError) and exc.args == (key,):
                raise
            raise InputError("Choose a task with a full report including lineage. "
                             "Rerun older inputs before comparing." if lang == "en" else
                             "请选择含完整事件关联的任务。旧版任务请用原始输入重新评测后对照。") from None
        raise InputError("Select a completed task." if lang == "en" else "请选择已完成的任务。")

    def _compare_tasks(self, data, lang):
        if (not isinstance(data, dict) or data.keys() != {"baseline", "candidate"}
                or any(not isinstance(ref, dict) or ref.keys() != {"task_id", "variant"}
                       or type(ref["task_id"]) is not int or not 0 < ref["task_id"] < 2**63
                       or not text(ref["variant"]) for ref in data.values())
                or data["baseline"]["task_id"] == data["candidate"]["task_id"]):
            raise InputError("Choose two different tasks. Provide task_id and variant for baseline and candidate."
                             if lang == "en" else "请选择两个不同的任务，分别提供 baseline 和 candidate 的 task_id 和 variant。")
        selected = []
        for ref in (data["baseline"], data["candidate"]):
            key, name = ref["task_id"], ref["variant"]
            runs = self._task_runs(key, lang)
            if name not in runs:
                raise InputError("Refresh and select a variant from each task." if lang == "en"
                                 else "请刷新列表，并从各自任务中选择已有配置。")
            config, cases, outcomes = runs[name]
            selected.append(({**config, "name": f"#{key} · {name}"}, cases, outcomes))
        return compare_tasks(*selected, lang=lang)

    def _route(self, method, data, lang):
        if method == "POST":
            if self.path in ("/api/evaluate", "/api/evaluate?lang=en"):
                return report(data, lang=lang)
            if self.path in ("/api/experiment", "/api/experiment?lang=en"):
                return experiment(data, lang=lang)
            if not isinstance(data, dict):
                raise ValueError("Send a JSON object." if lang == "en" else "请求须为对象")
            if self.path == "/api/compare":
                return compare_outcomes(data.get("baseline"), data.get("candidate"))
        route = re.fullmatch(r"/api/(datasets|tasks)(?:/([0-9]{1,19})(?:/(cancel|delete|input|result))?)?", self.path)
        if not route:
            raise KeyError(self.path)
        resource, raw_id, action = route.groups()
        store = self.server.store
        key = int(raw_id) if raw_id is not None else None
        if method == "GET" and resource == "datasets" and action == "input":
            return store.dataset(key)["data"]
        if method == "GET" and resource == "tasks" and action == "result":
            result = store.task(key)["result"]
            if result is None:
                raise KeyError(key)
            return result
        if method == "GET" and action is None:
            if resource == "datasets":
                return store.datasets() if key is None else store.dataset(key)
            return store.tasks() if key is None else store.task(key)
        if method == "POST":
            if key is None:
                if resource == "datasets":
                    if data.keys() - {"name", "data", "case_ids"}:
                        raise InputError("Use only name, data and optional case_ids. "
                                         "仅支持 name、data 和可选的 case_ids。")
                    inputs = data.get("data")
                    prepare(inputs)
                    if "case_ids" in data:
                        inputs = _subset(inputs, data["case_ids"])
                    return store.save_dataset(data.get("name"), inputs)
                return store.submit(data.get("name"), data.get("dataset_id"), lang=data.get("lang", "zh"))
            if resource == "tasks" and action == "cancel":
                return store.cancel(key)
            if resource == "tasks" and action == "delete":
                return store.delete(key)
        raise KeyError(self.path)


def serve(port, db=None, *, path=None, lang="zh", playground=False):
    """Serve a snapshot of the chosen input. URL parameters never specify a file path."""
    query = {"view": "playground"} if playground and path is None else {}
    page = ""
    raw = None
    if path is not None:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise InputError("Input exceeds 2 MiB. Use score or compare." if lang == "en"
                             else "输入超过 2 MiB，请使用 score 或 compare")
        data = loads(raw, lang=lang)
        first = data[0] if isinstance(data, list) and data else data
        if isinstance(first, dict) and first.get("schema") == SCHEMA:
            model_report(data, lang=lang, web=True)
            page = "models"
        elif isinstance(first, dict) and first.keys() == {"dataset", "runs"}:
            raise InputError("To replay a model evaluation, open the raw file from model run, attach or demo."
                             if lang == "en" else "重评模型请打开 model run、attach 或 demo 导出的原始运行文件。")
        elif _recorded(data):
            review(data, lang=lang)
        else:
            prepare(data, lang=lang)
        query["input"] = "1"
    if lang == "en":
        query["lang"] = lang
    suffix = "?" + urlencode(query) if query else ""
    db = db or Path.home() / ".agent-eval-studio" / "studio.sqlite3"
    # The container publishes this port on the host loopback interface only.
    host = "0.0.0.0" if os.environ.get("AGENT_EVAL_CONTAINER") == "1" else "127.0.0.1"
    if playground and host != "127.0.0.1":
        raise InputError("Run --playground on the host with AGENT_EVAL_CONTAINER unset." if lang == "en" else
                         "请在宿主机上取消设置 AGENT_EVAL_CONTAINER 后再用 --playground 启动。")
    lab = Playground(lang) if playground else None
    with ThreadingHTTPServer((host, port), Handler) as httpd:
        httpd.startup_input = raw
        httpd.playground = lab
        try:
            store = Store(db, experiment)
        except sqlite3.Error as exc:
            raise OSError(f"无法打开工作台数据库，请检查路径和其他工作台进程 ({exc})") from exc
        with closing(store) as httpd.store:
            print(f"http://127.0.0.1:{httpd.server_port}/{page}{suffix}", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
