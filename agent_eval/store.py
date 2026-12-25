"""Versioned SQLite datasets and a single local evaluation worker per database."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import RLock

from .inputs import compact_json, validate_json
from .reporting import experiment

MAX_BYTES = 2 * 1024 * 1024
_DATASETS = "SELECT id, name, revision, created_at"
_TASKS = """
SELECT t.id, t.name, t.dataset_id, d.name AS dataset_name, d.revision,
       t.status, t.created_at, t.error"""
_JOIN = " FROM tasks t JOIN datasets d ON d.id = t.dataset_id"


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 128:
        raise ValueError("名称应为 1 到 128 个字符")
    return value.strip()


def _id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("编号须为正整数")
    return value


def _encode_matrix(result):
    """One copy of each baseline. Leave SDK reports untouched."""
    first, *others = result["reports"]
    runs = [first]
    for run in others:
        rows = [{**row, "baseline": None} for row in run["rows"]]
        runs.append({**run, "rows": rows})
    return ["matrix-v1", {**result, "reports": runs}]


def _decode_result(raw):
    value = json.loads(raw)
    # Older workbenches and custom evaluators store plain JSON objects.
    if isinstance(value, dict):
        return value
    version, result = value
    if version != "matrix-v1":
        raise ValueError("Unsupported stored report version")
    first, *others = result["reports"]
    baseline = {row["id"]: row["candidate"] for row in first["rows"]}
    for run in others:
        for row in run["rows"]:
            row["baseline"] = baseline[row["id"]]
    return result


class DatasetTooLarge(ValueError):
    """Saved data must fit a subsequent workbench evaluation request."""


class Store:
    """Use one instance per file. No executable objects are loaded from storage."""

    def __init__(self, path, evaluate):
        if not callable(evaluate):
            raise ValueError("需要评分函数")
        Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=0.5)
        self.db.row_factory = sqlite3.Row
        self.lock = RLock()
        self.evaluate = evaluate
        self.closed = False
        try:
            self._initialize()
        except sqlite3.Error:
            self.db.close()
            raise
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="evaluation")

    def _initialize(self):
        # Hold the SQLite file for this server's lifetime. A second server must
        # not mark live tasks as interrupted or consume the same history.
        self.db.executescript("""
            PRAGMA locking_mode = EXCLUSIVE;
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS datasets(
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, revision INTEGER NOT NULL,
                data TEXT NOT NULL, created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                UNIQUE(name,revision));
            CREATE TABLE IF NOT EXISTS tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                dataset_id INTEGER NOT NULL REFERENCES datasets(id),
                status TEXT NOT NULL, error TEXT, result TEXT,
                created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            UPDATE tasks SET status='failed', error='服务中断，请重新运行'
                WHERE status IN ('queued','running');
        """)

    def _one(self, query, key):
        row = self.db.execute(query, (_id(key),)).fetchone()
        if row is None:
            raise KeyError(key)
        return dict(row)

    def save_dataset(self, name, data):
        name = _name(name)
        if not isinstance(data, (list, dict)) or not data:
            raise ValueError("数据集须为非空数组或对象")
        validate_json(data)
        payload = compact_json(data)
        if len(payload.encode("utf-8")) > MAX_BYTES:
            raise DatasetTooLarge("数据集展开后超过 2 MiB，无法在工作台重评，请使用命令行")
        with self.lock, self.db:
            key = self.db.execute("""
                INSERT INTO datasets(name,revision,data)
                SELECT ?, COALESCE(MAX(revision),0)+1, ? FROM datasets WHERE name=?
            """, (name, payload, name)).lastrowid
            return self._one(_DATASETS + " FROM datasets WHERE id=?", key)

    def datasets(self):
        with self.lock:
            return [dict(r) for r in self.db.execute(_DATASETS + " FROM datasets ORDER BY id DESC")]

    def dataset(self, key):
        with self.lock:
            row = self._one(_DATASETS + ", data FROM datasets WHERE id=?", key)
        row["data"] = json.loads(row["data"])
        return row

    def submit(self, name, dataset_id, *, lang="zh"):
        name = _name(name)
        if lang not in ("zh", "en"):
            raise ValueError("Expected lang='zh' or lang='en'")
        with self.lock:
            if self.closed:
                raise ValueError("工作台已关闭")
            self._one("SELECT id FROM datasets WHERE id=?", dataset_id)
            with self.db:
                key = self.db.execute(
                    "INSERT INTO tasks(name,dataset_id,status) VALUES (?,?,'queued')",
                    (name, dataset_id),
                ).lastrowid
            self.worker.submit(self._run, key, dataset_id, lang)
            return self._one(_TASKS + _JOIN + " WHERE t.id=?", key)

    def _run(self, key, dataset_id, lang):
        with self.lock, self.db:
            if not self.db.execute(
                "UPDATE tasks SET status='running' WHERE id=? AND status='queued'", (key,)
            ).rowcount:
                return
        # Keep scoring outside the DB lock so history and cancellation stay responsive.
        try:
            data = self.dataset(dataset_id)["data"]
            # Keep the default path compatible with single-argument evaluators.
            report = self.evaluate(data) if lang == "zh" else self.evaluate(data, lang=lang)
            if not isinstance(report, dict):
                raise TypeError("评分结果须为对象")
            if self.evaluate is experiment and len(report["reports"]) > 1:
                report = _encode_matrix(report)
            validate_json(report)
            status, result, error = "completed", compact_json(report), None
        except Exception as exc:
            status, result, error = "failed", None, f"评分失败 ({type(exc).__name__})"
        with self.lock, self.db:
            # Cancellation or deletion takes precedence over a late result.
            self.db.execute("""
                UPDATE tasks SET status=?, result=?, error=?
                WHERE id=? AND status='running'
            """, (status, result, error, key))

    def tasks(self):
        with self.lock:
            return [dict(r) for r in self.db.execute(_TASKS + _JOIN + " ORDER BY t.id DESC")]

    def task(self, key):
        with self.lock:
            row = self._one(_TASKS + ", t.result" + _JOIN + " WHERE t.id=?", key)
        if row["result"] is not None:
            row["result"] = _decode_result(row["result"])
        return row

    def cancel(self, key):
        with self.lock, self.db:
            self.db.execute("""
                UPDATE tasks SET status='cancelled' WHERE id=? AND status IN ('queued','running')
            """, (_id(key),))
            return self._one(_TASKS + _JOIN + " WHERE t.id=?", key)

    def delete(self, key):
        with self.lock, self.db:
            row = self._one("SELECT status FROM tasks WHERE id=?", key)
            if row["status"] in ("queued", "running"):
                raise ValueError("请先取消任务")
            self.db.execute("DELETE FROM tasks WHERE id=?", (key,))
            return {"ok": True}

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
        self.worker.shutdown(wait=True)
        with self.lock:
            self.db.close()
