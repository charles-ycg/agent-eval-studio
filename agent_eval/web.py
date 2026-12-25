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
from .inputs import compact_json, loads
from .reporting import InputError, comparable_history, compare_outcomes, experiment, prepare, report
from .store import MAX_BYTES, DatasetTooLarge, Store

ROOT = Path(__file__).parent


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Avoid logging paths and user-supplied content.

    def _send(self, data, mime="application/json", code=200, *, comparable=True):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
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
                 "/logo.svg": ("ui/logo.svg", "image/svg+xml"),
                 "/app.js": ("ui/app.js", "text/javascript"),
                 "/style.css": ("ui/style.css", "text/css"),
                 "/order.json": ("order.json", "application/json"),
                 "/swarm.json": ("swarm.json", "application/json"),
                 "/demo.json": ("demo.json", "application/json")}
        route = "/" if self.path.startswith("/?") else self.path
        if route not in files:
            return self.send_error(404)
        path, mime = files[route]
        self._send((ROOT / path).read_bytes(), mime)

    def do_POST(self):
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
            data = loads(self.rfile.read(size))
        except (ValueError, RecursionError, OverflowError) as exc:
            return self._error(exc)
        self._api("POST", data)

    def _error(self, exc, code=400):
        self._send(json.dumps({"error": str(exc)[:240]}).encode(), code=code)

    def _api(self, method, data):
        try:
            result = self._route(method, data)
            comparable = not self.path.endswith("/result") or comparable_history(result["reports"])
            editable = self.path.endswith("/input")
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2 if editable else None).encode()
            if editable and len(payload) > MAX_BYTES:
                # Keep a previously accepted input small enough to preview again.
                payload = compact_json(result).encode()
            self._send(payload, comparable=comparable)
        except KeyError:
            self._error("未找到该记录", 404)
        except DatasetTooLarge as exc:
            self._error(exc, 413)
        except (ValueError, RecursionError, OverflowError, TypeError) as exc:
            self._error(exc)

    def _route(self, method, data):
        if method == "POST":
            if self.path == "/api/evaluate":
                return report(data)
            if self.path in ("/api/experiment", "/api/experiment?lang=en"):
                return experiment(data, lang="en" if self.path.endswith("?lang=en") else "zh")
            if not isinstance(data, dict):
                raise ValueError("请求须为对象")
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
                    prepare(data.get("data"))
                    return store.save_dataset(data.get("name"), data["data"])
                return store.submit(data.get("name"), data.get("dataset_id"), lang=data.get("lang", "zh"))
            if resource == "tasks" and action == "cancel":
                return store.cancel(key)
            if resource == "tasks" and action == "delete":
                return store.delete(key)
        raise KeyError(self.path)


def serve(port, db=None, *, path=None, lang="zh"):
    """Serve a snapshot of the chosen input. URL parameters never specify a file path."""
    query = {}
    raw = None
    if path is not None:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise InputError("Input exceeds 2 MiB. Use score or compare." if lang == "en"
                             else "输入超过 2 MiB，请使用 score 或 compare")
        prepare(loads(raw), lang=lang)
        query["input"] = "1"
    if lang == "en":
        query["lang"] = lang
    suffix = "?" + urlencode(query) if query else ""
    db = db or Path.home() / ".agent-eval-studio" / "studio.sqlite3"
    # The container publishes this port on the host loopback interface only.
    host = "0.0.0.0" if os.environ.get("AGENT_EVAL_CONTAINER") == "1" else "127.0.0.1"
    with ThreadingHTTPServer((host, port), Handler) as httpd:
        httpd.startup_input = raw
        try:
            store = Store(db, experiment)
        except sqlite3.Error as exc:
            raise OSError(f"无法打开工作台数据库，请检查路径和其他工作台进程 ({exc})") from exc
        with closing(store) as httpd.store:
            print(f"http://127.0.0.1:{httpd.server_port}/{suffix}", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
