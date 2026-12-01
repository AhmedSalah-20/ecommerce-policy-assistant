"""Tests for the SQL validator (README sections 12.4 and 19.1, layers 2 and 3)."""

import pytest

from assistant.database.sql_validator import SQLValidationError, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'",
        "select count(*) from ORDERS",
        "SELECT COUNT(*) FROM orders;",
        "SELECT c.customer_state, COUNT(*) AS n "
        "FROM orders o JOIN customers c ON o.customer_id = c.customer_id "
        "GROUP BY c.customer_state ORDER BY n DESC LIMIT 5",
        "WITH d AS (SELECT * FROM orders WHERE order_status = 'canceled') "
        "SELECT COUNT(*) FROM d",
        "SELECT order_id FROM orders WHERE order_id IN (SELECT order_id FROM order_items)",
        "SELECT order_status FROM orders UNION SELECT payment_type FROM order_payments",
        "SELECT COUNT(*) FROM orders /* a harmless comment */",
        "SELECT COUNT(*) FROM orders -- a harmless comment",
    ],
)
def test_valid_queries_are_accepted(sql):
    cleaned = validate_sql(sql)
    assert cleaned
    assert not cleaned.endswith(";")


def test_trailing_semicolon_is_removed():
    assert validate_sql("SELECT COUNT(*) FROM orders;  ") == "SELECT COUNT(*) FROM orders"


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   ",
        "INSERT INTO orders VALUES ('x', 'y')",
        "UPDATE orders SET order_status = 'canceled'",
        "DELETE FROM orders",
        "DROP TABLE orders",
        "ALTER TABLE orders ADD COLUMN x TEXT",
        "CREATE TABLE evil (x TEXT)",
        "REPLACE INTO orders VALUES ('x', 'y')",
        "PRAGMA table_info(orders)",
        "PRAGMA writable_schema = ON",
        "ATTACH DATABASE 'other.db' AS other",
        "VACUUM",
        "EXPLAIN SELECT * FROM orders",
        "BEGIN",
        "WITH x AS (SELECT 1) DELETE FROM orders",
    ],
)
def test_non_select_statements_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1; DROP TABLE orders",
        "SELECT * FROM orders; SELECT * FROM customers",
        "SELECT 1; SELECT 2;",
        "SELECT 1;; DROP TABLE orders",
    ],
)
def test_multiple_statements_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "/* hide */ DROP TABLE orders",
        "-- hide\nDROP TABLE orders",
        "DR/**/OP TABLE orders",
        "SELECT 1 /* x */; /* y */ DELETE FROM orders",
    ],
)
def test_comment_tricks_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM sqlite_master",
        "SELECT name FROM sqlite_schema",
        "SELECT * FROM unknown_table",
        "SELECT * FROM geolocation",
        "SELECT * FROM main.orders",
        "SELECT * FROM orders o JOIN secret s ON o.order_id = s.order_id",
        "SELECT * FROM pragma_table_info('orders')",
        "SELECT order_id FROM orders WHERE order_id IN (SELECT x FROM hidden_table)",
    ],
)
def test_forbidden_tables_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


def test_too_long_query_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_sql("SELECT 1 " + "-- x" * 5000)


def test_non_string_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_sql(None)  # type: ignore[arg-type]

@pytest.mark.parametrize(
    "sql",
    [
        'SELECT * FROM "sqlite_master"',
        "SELECT * FROM [sqlite_master]",
        "SELECT * FROM `sqlite_master`",
        "SELECT * FROM main.sqlite_master",
        "SELECT * FROM temp.sqlite_temp_master",
        "SELECT name FROM orders UNION SELECT name FROM sqlite_master",
        "SELECT * FROM orders WHERE order_id IN (SELECT tbl_name FROM sqlite_master)",
        "WITH t AS (SELECT * FROM sqlite_master) SELECT * FROM t",
        "dElEtE FROM orders",
        "  \n\t DROP TABLE orders",
        "SELECT 1\n;\nDROP TABLE orders",
    ],
)
def test_obfuscated_and_system_table_attacks_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)