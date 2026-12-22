"""Postgres access. The schema is applied once per process, under a lock, on first use."""
import os
import threading
from contextlib import contextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None
_lock = threading.Lock()


class NotConfigured(RuntimeError):
    pass


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool:
        return _pool
    with _lock:
        if _pool:
            return _pool
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise NotConfigured("DATABASE_URL is not set")
        # prepare_threshold=None: hosted poolers such as Neon's cannot keep prepared statements.
        pool = ConnectionPool(
            url,
            min_size=0,
            max_size=5,
            open=True,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
        )
        with pool.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(724001)")
            conn.execute((Path(__file__).parent / "schema.sql").read_text())
        _pool = pool
    return _pool


def close() -> None:
    global _pool
    if _pool:
        _pool.close()
        _pool = None


@contextmanager
def connect():
    with _get_pool().connection() as conn:
        yield conn


def all_rows(sql: str, params=()) -> list[dict]:
    with connect() as c:
        return c.execute(sql, params).fetchall()


def one(sql: str, params=()) -> dict | None:
    with connect() as c:
        return c.execute(sql, params).fetchone()


def run(sql: str, params=()) -> int:
    with connect() as c:
        return c.execute(sql, params).rowcount
