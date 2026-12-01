"""SQL executor: validate -> read-only connection -> execute -> structured result.

Implements the `run_sql` core logic (README sections 10.1, 12.4 to 12.6, 19.1).
It never raises for a bad query: it returns a dict, exactly the format of
README section 10.1, so the MCP tool (Phase 7) can return it as is.

Success: {"columns": [...], "rows": [[...]], "row_count": n,
          "truncated": bool, "executed_sql": "..."}
Error:   {"error": {"type": "validation_error" | "sql_error" | "timeout",
                    "message": "...", "hint": "..."}}

Row limit: we fetch at most max_rows + 1 rows. If the extra row exists, the
result is cut to max_rows and `truncated` is True. The SQL is never rewritten.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

from assistant.database.connection import DEFAULT_TIMEOUT_S, read_only_connection
from assistant.database.sql_validator import SQLValidationError, validate_sql

logger = logging.getLogger(__name__)

DEFAULT_MAX_ROWS = 100
MAX_ROWS_CAP = 1000  # hard cap, whatever the caller asks

# SQLite messages that mean "the safety layers said no" (not a repairable SQL mistake).
_DENIED_MARKERS = ("not authorized", "authorization denied", "is prohibited", "readonly")


def _error(error_type: str, message: str, hint: str) -> dict[str, Any]:
    return {"error": {"type": error_type, "message": message, "hint": hint}}


def _to_json_value(value: Any) -> Any:
    """SQLite returns int, float, str, None or bytes. Bytes are not JSON-friendly."""
    if isinstance(value, bytes):
        return f"<binary {len(value)} bytes>"
    return value


def _clamp_max_rows(max_rows: Any) -> int:
    try:
        value = int(max_rows)
    except (TypeError, ValueError):
        value = DEFAULT_MAX_ROWS
    return max(1, min(value, MAX_ROWS_CAP))


def _error_from_sqlite(error: sqlite3.Error) -> dict[str, Any]:
    message = str(error)
    lowered = message.lower()
    if "interrupted" in lowered:
        return _error(
            "timeout",
            "The query took too long and was stopped.",
            "Try a narrower question (add filters or a smaller date range).",
        )
    if any(marker in lowered for marker in _DENIED_MARKERS):
        return _error(
            "validation_error",
            "This operation is not allowed.",
            "Only read-only SELECT queries on the project tables are allowed.",
        )
    return _error(
        "sql_error",
        message,
        "Check table and column names (explain_schema lists them) and the SQLite syntax.",
    )


def execute_query(
    sql: str,
    db_path: str | Path,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Validate and run one read-only query. Returns a result dict or an error dict.

    Raises FileNotFoundError only if the database file is missing (a setup problem,
    not a query problem).
    """
    started = time.monotonic()
    max_rows = _clamp_max_rows(max_rows)

    # 1) Validation. A refusal here is final: no repair attempt (README section 12.6).
    try:
        clean_sql = validate_sql(sql)
    except SQLValidationError as error:
        logger.warning("run_sql rejected: %s | sql=%r", error, sql)
        return _error(
            "validation_error",
            str(error),
            "Only a single read-only SELECT on the project tables is allowed.",
        )

    # 2) Execution on a read-only connection (one connection per query).
    try:
        with read_only_connection(db_path, timeout_s=timeout_s) as conn:
            cursor = conn.execute(clean_sql)
            columns = [column[0] for column in cursor.description or []]
            fetched = cursor.fetchmany(max_rows + 1)
    except sqlite3.Error as error:
        result = _error_from_sqlite(error)
        logger.warning("run_sql failed (%s): %s | sql=%r", result["error"]["type"], error, clean_sql)
        return result

    truncated = len(fetched) > max_rows
    rows = [[_to_json_value(v) for v in row] for row in fetched[:max_rows]]

    logger.info(
        "run_sql ok: %d rows, truncated=%s, %d ms | sql=%r",
        len(rows), truncated, round((time.monotonic() - started) * 1000), clean_sql,
    )
    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "executed_sql": clean_sql,
    }