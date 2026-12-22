"""bootstrap_db.stale_auth_seed_reason 测试：旧权限目录检测（只读，不修改数据）。"""

import sqlite3

from bootstrap_db import stale_auth_seed_reason


def _conn_with(perm_rows, role_rows):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE permissions (id INTEGER PRIMARY KEY, code TEXT)")
    conn.execute("CREATE TABLE roles (id INTEGER PRIMARY KEY, code TEXT)")
    conn.executemany("INSERT INTO permissions (code) VALUES (?)", [(c,) for c in perm_rows])
    conn.executemany("INSERT INTO roles (code) VALUES (?)", [(c,) for c in role_rows])
    return conn


def test_detects_wildcard_codes():
    conn = _conn_with(["agent:*", "model:*", "agent:read"], ["admin", "operator", "viewer"])
    reason = stale_auth_seed_reason(conn)
    assert reason is not None and "*" in reason


def test_detects_missing_viewer_role():
    conn = _conn_with(["agent:read"], ["admin", "operator"])
    assert stale_auth_seed_reason(conn) is not None


def test_healthy_catalog_returns_none():
    conn = _conn_with(["agent:read", "system:role:list"], ["admin", "operator", "viewer"])
    assert stale_auth_seed_reason(conn) is None


def test_missing_tables_return_none():
    conn = sqlite3.connect(":memory:")
    assert stale_auth_seed_reason(conn) is None


def test_function_does_not_modify_database():
    conn = _conn_with(["agent:*"], ["admin"])
    before = conn.execute("SELECT COUNT(*) FROM permissions").fetchone()
    stale_auth_seed_reason(conn)
    assert conn.execute("SELECT COUNT(*) FROM permissions").fetchone() == before
