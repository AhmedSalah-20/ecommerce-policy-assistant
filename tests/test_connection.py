"""Tests for the read-only connection (README section 19.1, layers 4 to 7)."""

import sqlite3

import pytest

from assistant.database.connection import read_only_connection


@pytest.fixture()
def db_path(tmp_path):
    """A tiny writable database, built only for the tests."""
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


def test_select_works(db_path):
    with read_only_connection(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'"
        ).fetchone()[0]
    assert count == 2


def test_with_cte_select_works(db_path):
    with read_only_connection(db_path) as conn:
        rows = conn.execute(
            "WITH d AS (SELECT * FROM orders WHERE order_status = 'canceled') "
            "SELECT order_id FROM d"
        ).fetchall()
    assert rows == [("o3",)]


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO orders VALUES ('o9', 'created')",
        "UPDATE orders SET order_status = 'canceled'",
        "DELETE FROM orders",
        "DROP TABLE orders",
        "ALTER TABLE orders ADD COLUMN x TEXT",
        "CREATE TABLE evil (x TEXT)",
        "CREATE TEMP TABLE evil (x TEXT)",
        "ATTACH DATABASE ':memory:' AS other",
        "PRAGMA writable_schema = ON",
        "PRAGMA query_only = OFF",
        "VACUUM",
    ],
)
def test_write_and_admin_statements_are_blocked(db_path, sql):
    with read_only_connection(db_path) as conn:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute(sql)


def test_data_unchanged_after_attacks(db_path):
    with read_only_connection(db_path) as conn:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM orders")
    check = sqlite3.connect(db_path)
    assert check.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 3
    check.close()


def test_system_tables_are_blocked(db_path):
    with read_only_connection(db_path) as conn:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("SELECT name FROM sqlite_master").fetchall()


def test_load_extension_is_blocked(db_path):
    with read_only_connection(db_path) as conn:
        with pytest.raises(Exception):
            conn.execute("SELECT load_extension('x')").fetchall()


def test_long_query_is_interrupted(db_path):
    infinite = (
        "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) "
        "SELECT COUNT(*) FROM c"
    )
    with read_only_connection(db_path, timeout_s=0.3) as conn:
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            conn.execute(infinite).fetchall()


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        with read_only_connection(tmp_path / "nope.db"):
            pass


def test_path_with_space(tmp_path):
    folder = tmp_path / "my folder"
    folder.mkdir()
    path = folder / "t.db"
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE t (x INTEGER)")
    c.commit()
    c.close()
    with read_only_connection(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0