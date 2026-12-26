# -*- coding: utf-8 -*-
"""数据库访问层：连接管理、事务控制与初始化。

SQLite 在"单进程 + 多线程"场景下要求每个线程使用独立连接，这里用
threading.local 保存连接；写操作统一用 BEGIN IMMEDIATE 开启事务，
保证"名额校验 + 插入报名"这类复合操作在并发下不会超额。
"""

import os
import sqlite3
import threading
from contextlib import contextmanager

import config


class Database:
    def __init__(self, path: str = None):
        self.path = path or config.DB_PATH
        self._local = threading.local()

    # ---------------------------------------------------------------- 连接
    def connection(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=15, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                conn.execute("PRAGMA journal_mode = WAL")
            except sqlite3.DatabaseError:
                pass
            self._local.conn = conn
        return conn

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # ---------------------------------------------------------------- 查询
    def query(self, sql: str, args=()) -> list:
        cur = self.connection().execute(sql, tuple(args))
        return [dict(row) for row in cur.fetchall()]

    def query_one(self, sql: str, args=()):
        rows = self.query(sql, args)
        return rows[0] if rows else None

    def scalar(self, sql: str, args=(), default=None):
        row = self.connection().execute(sql, tuple(args)).fetchone()
        if row is None:
            return default
        value = row[0]
        return default if value is None else value

    # ---------------------------------------------------------------- 写入
    def execute(self, sql: str, args=()) -> int:
        cur = self.connection().execute(sql, tuple(args))
        return cur.lastrowid

    def execute_many(self, sql: str, rows) -> None:
        self.connection().executemany(sql, rows)

    @contextmanager
    def transaction(self, immediate: bool = True):
        """事务上下文：immediate=True 时立即取得写锁，适合"先查后写"。"""
        conn = self.connection()
        depth = getattr(self._local, "depth", 0)
        if depth:                      # 嵌套调用复用外层事务
            self._local.depth = depth + 1
            try:
                yield conn
            finally:
                self._local.depth -= 1
            return
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        self._local.depth = 1
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            self._local.depth = 0

    # ---------------------------------------------------------------- 初始化
    def init_schema(self, schema_path: str = None) -> None:
        schema_path = schema_path or os.path.join(config.BASE_DIR, "database", "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as fp:
            script = fp.read()
        # executescript 会先隐式提交，随后逐条执行；建表语句均带 IF NOT EXISTS，可重复执行
        self.connection().executescript(script)

    def table_names(self) -> list:
        return [row["name"] for row in self.query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


_db = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
