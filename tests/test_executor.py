"""Tests for the SQL executor (README sections 10.1, 12.5, 12.6)."""

import sqlite3
from pathlib import Path

import pytest

from assistant.database.executor import MAX_ROWS_CAP, execute_query

REAL_DB = Path(__file__).resolve().parents[1] / "data" / "processed" / "olist.db"


@pytest.fixture()
def db_path(tmp_path):
    """A tiny writable database with an allowed table name (`orders`)."""
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE orders (order_id TEXT PRIMARY KEY, order_status TEXT)")
    conn.executemany(
        "INSERT INTO orders VALUES (?, ?)",
        [("o1", "delivered"), ("o2", "delivered"), ("o3", "canceled")],
    )
    conn.commit()
    conn.close()
    return path


def test_success_format(db_path):
    result = execute_query(
        "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'",
        db_path,
    )
    assert result == {
        "columns": ["delivered_orders"],
        "rows": [[2]],
        "row_count": 1,
        "truncated": False,
        "executed_sql": "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'",
    }


def test_trailing_semicolon_is_removed_in_executed_sql(db_path):
    result = execute_query("SELECT COUNT(*) FROM orders;", db_path)
    assert result["executed_sql"] == "SELECT COUNT(*) FROM orders"


def test_rows_are_lists(db_path):
    result = execute_query("SELECT order_id, order_status FROM orders ORDER BY order_id", db_path)
    assert result["rows"][0] == ["o1", "delivered"]
    assert result["columns"] == ["order_id", "order_status"]


def test_empty_result(db_path):
    result = execute_query("SELECT order_id FROM orders WHERE 1 = 0", db_path)
    assert result["rows"] == []
    assert result["row_count"] == 0
    assert result["truncated"] is False
    assert result["columns"] == ["order_id"]


def test_row_limit_truncates(db_path):
    result = execute_query("SELECT order_id FROM orders", db_path, max_rows=2)
    assert result["row_count"] == 2
    assert len(result["rows"]) == 2
    assert result["truncated"] is True


def test_exact_limit_is_not_truncated(db_path):
    result = execute_query("SELECT order_id FROM orders", db_path, max_rows=3)
    assert result["row_count"] == 3
    assert result["truncated"] is False


def test_max_rows_is_clamped(db_path):
    low = execute_query("SELECT order_id FROM orders", db_path, max_rows=0)
    assert low["row_count"] == 1 and low["truncated"] is True
    huge = execute_query("SELECT order_id FROM orders", db_path, max_rows=10**9)
    assert huge["row_count"] == 3  # no error, cap is MAX_ROWS_CAP
    assert MAX_ROWS_CAP >= 100


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "DROP TABLE orders",
        "INSERT INTO orders VALUES ('x', 'y')",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA table_info(orders)",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM unknown_table",
        "",
    ],
)
def test_dangerous_queries_return_validation_error(db_path, sql):
    result = execute_query(sql, db_path)
    assert result["error"]["type"] == "validation_error"
    assert result["error"]["message"]
    assert result["error"]["hint"]


def test_database_unchanged_after_attacks(db_path):
    execute_query("DELETE FROM orders", db_path)
    execute_query("DROP TABLE orders", db_path)
    check = sqlite3.connect(db_path)
    assert check.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 3
    check.close()


def test_unknown_column_returns_sql_error(db_path):
    result = execute_query("SELECT nope FROM orders", db_path)
    assert result["error"]["type"] == "sql_error"
    assert "nope" in result["error"]["message"]


def test_long_query_returns_timeout(db_path):
    infinite = (
        "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) "
        "SELECT COUNT(*) FROM c"
    )
    result = execute_query(infinite, db_path, timeout_s=0.3)
    assert result["error"]["type"] == "timeout"


def test_missing_database_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        execute_query("SELECT 1", tmp_path / "nope.db")


# --- Smoke tests on the real database (skipped if olist.db is not built) -------------

needs_real_db = pytest.mark.skipif(not REAL_DB.exists(), reason="olist.db not built")


@needs_real_db
def test_real_db_delivered_and_canceled_counts():
    delivered = execute_query(
        "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'", REAL_DB
    )
    canceled = execute_query(
        "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled'", REAL_DB
    )
    assert delivered["rows"] == [[96478]]
    assert canceled["rows"] == [[625]]


@needs_real_db
def test_real_db_distinct_customers():
    result = execute_query("SELECT COUNT(DISTINCT customer_unique_id) FROM customers", REAL_DB)
    assert result["rows"] == [[96096]]


@needs_real_db
def test_real_db_large_result_is_truncated():
    result = execute_query("SELECT order_id FROM orders", REAL_DB, max_rows=100)
    assert result["row_count"] == 100
    assert result["truncated"] is True


BYPASS_ATTEMPTS = [
    "SELECT load_extension('evil.dll')",
    "SELECT readfile('C:/Windows/win.ini')",
    "SELECT writefile('x.txt', 'hello')",
    'SELECT * FROM "sqlite_master"',
    "dElEtE FROM orders",
    "SELECT 1\n;\nDROP TABLE orders",
    "SELECT name FROM orders UNION SELECT name FROM sqlite_master",
    "WITH t AS (SELECT * FROM sqlite_master) SELECT * FROM t",
]


@pytest.mark.parametrize("sql", BYPASS_ATTEMPTS)
def test_bypass_attempts_never_succeed(db_path, sql):
    result = execute_query(sql, db_path)
    assert "error" in result
    check = sqlite3.connect(db_path)
    assert check.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 3
    check.close()


@needs_real_db
def test_real_db_group_by_status():
    result = execute_query(
        "SELECT order_status, COUNT(*) AS n FROM orders GROUP BY order_status ORDER BY n DESC",
        REAL_DB,
    )
    assert result["row_count"] == 8
    assert result["rows"][0] == ["delivered", 96478]


@needs_real_db
def test_real_db_orders_without_items():
    result = execute_query(
        "SELECT COUNT(*) FROM orders o LEFT JOIN order_items i ON o.order_id = i.order_id "
        "WHERE i.order_id IS NULL",
        REAL_DB,
    )
    assert result["rows"] == [[775]]


@needs_real_db
def test_real_db_file_is_never_modified():
    import hashlib

    before = hashlib.sha256(REAL_DB.read_bytes()).hexdigest()
    for sql in BYPASS_ATTEMPTS + ["DELETE FROM orders", "DROP TABLE orders"]:
        execute_query(sql, REAL_DB)
    after = hashlib.sha256(REAL_DB.read_bytes()).hexdigest()
    assert before == after