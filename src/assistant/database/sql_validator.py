"""SQL validator (README sections 12.4 and 19.1, layers 2 and 3).

Checks, before any execution, that the SQL is:
  - not empty and not too long
  - parseable (SQLite dialect)
  - exactly ONE statement
  - a SELECT (or WITH ... SELECT, or UNION of SELECTs), with no write node inside
  - using only allowed tables (no system tables, no schema prefix)

The validator never executes anything. It returns the cleaned SQL or raises
SQLValidationError. Row limit and timeout are handled by the executor.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

# The 8 project tables (README section 6.2). `geolocation` is skipped in the MVP.
ALLOWED_TABLES = frozenset(
    {
        "customers",
        "orders",
        "sellers",
        "category_translation",
        "products",
        "order_items",
        "order_payments",
        "order_reviews",
    }
)

MAX_SQL_CHARS = 5000

# A top-level statement must be one of these (SELECT, or UNION / INTERSECT / EXCEPT of SELECTs).
_ALLOWED_ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except)

# If one of these nodes appears ANYWHERE in the parsed tree, the query is rejected.
_FORBIDDEN_NODE_NAMES = (
    "Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter", "AlterTable",
    "TruncateTable", "Command", "Pragma", "Attach", "Detach", "Transaction",
    "Commit", "Rollback", "Set", "Use",
)
_FORBIDDEN_NODES = tuple(
    getattr(exp, name) for name in _FORBIDDEN_NODE_NAMES if hasattr(exp, name)
)


class SQLValidationError(ValueError):
    """The SQL is not allowed. Not repairable by the LLM (README section 12.6)."""


def validate_sql(sql: str, allowed_tables: frozenset[str] = ALLOWED_TABLES) -> str:
    """Return the cleaned SQL (one statement, no trailing ';') or raise SQLValidationError."""
    if not isinstance(sql, str) or not sql.strip():
        raise SQLValidationError("The query is empty.")
    if len(sql) > MAX_SQL_CHARS:
        raise SQLValidationError(f"The query is too long (max {MAX_SQL_CHARS} characters).")
    if "\x00" in sql:
        raise SQLValidationError("The query contains an invalid character.")

    # 1) Parse (SQLite dialect). Comments are ignored by the parser.
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except Exception as error:
        raise SQLValidationError(f"The query could not be parsed: {error}") from error

    # 2) Exactly one statement ("SELECT 1;" is fine: the empty part after ';' is dropped).
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SQLValidationError("Only one SQL statement is allowed.")
    tree = statements[0]

    # 3) Only SELECT-like statements.
    if not isinstance(tree, _ALLOWED_ROOT_TYPES):
        raise SQLValidationError("Only read-only SELECT queries are allowed.")
    if tree.find(*_FORBIDDEN_NODES) is not None:
        raise SQLValidationError("The query contains a forbidden operation.")

    # 4) Table allowlist. Names defined by WITH (CTE) are allowed.
    cte_names = {cte.alias.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = (table.name or "").lower()
        if table.db or table.catalog:
            raise SQLValidationError("Schema-qualified table names are not allowed.")
        if not name:
            raise SQLValidationError("This kind of table expression is not allowed.")
        if name in cte_names:
            continue
        if name not in allowed_tables:
            raise SQLValidationError(f"Table not allowed: {name}")

    # 5) Cleaned SQL: strip spaces and trailing semicolons. We run the ORIGINAL text
    #    (not a regenerated one), so the executed SQL is what the user/LLM wrote.
    return sql.strip().rstrip(";").strip()