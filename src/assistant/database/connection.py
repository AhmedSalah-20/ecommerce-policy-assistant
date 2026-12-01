"""Read-only SQLite connection factory.

Implements the connection layers of README section 19.1:
  layer 4: file opened in read-only mode (URI mode=ro)
  layer 5: PRAGMA query_only = ON
  layer 6: authorizer callback (only read actions are allowed)
  layer 7: query timeout (progress handler); extension loading disabled

Usage (one connection per query, always closed):

    with read_only_connection(db_path) as conn:
        rows = conn.execute("SELECT COUNT(*) FROM orders").fetchall()

The timeout is counted from the moment the connection is opened, so
open one connection per query (README section 19.3).
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DEFAULT_TIMEOUT_S = 5.0

# SQLITE_RECURSIVE (needed for WITH RECURSIVE) = 33; older Pythons may not expose it.
_SQLITE_RECURSIVE = getattr(sqlite3, "SQLITE_RECURSIVE", 33)

# Authorizer action codes that a read-only SELECT needs.
_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    _SQLITE_RECURSIVE,
}

# Functions that must never run, even though FUNCTION is allowed.
_BLOCKED_FUNCTIONS = {"load_extension", "readfile", "writefile", "edit"}


def _authorizer(action, arg1, arg2, db_name, trigger_name):
    """Allow only read actions. Everything else is denied."""
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ and arg1 and str(arg1).lower().startswith("sqlite_"):
        return sqlite3.SQLITE_DENY  # system tables (sqlite_master, ...)
    if action == sqlite3.SQLITE_FUNCTION and arg2 and str(arg2).lower() in _BLOCKED_FUNCTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


@contextmanager
def read_only_connection(
    db_path: str | Path,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> Iterator[sqlite3.Connection]:
    """Open `db_path` read-only and close it automatically.

    Raises FileNotFoundError if the database file does not exist.
    A query running longer than `timeout_s` is interrupted by SQLite
    (sqlite3.OperationalError: interrupted).
    """
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database file not found: {path}")

    # as_uri() gives file:///C:/... on Windows and escapes spaces.
    uri = path.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        # Order matters: PRAGMA first, because the authorizer denies PRAGMA.
        conn.execute("PRAGMA query_only = ON")
        if hasattr(conn, "enable_load_extension"):
            conn.enable_load_extension(False)
        conn.set_authorizer(_authorizer)

        deadline = time.monotonic() + timeout_s

        def _stop_if_too_slow() -> int:
            # Called by SQLite every N VM instructions; non-zero aborts the query.
            return 1 if time.monotonic() > deadline else 0

        conn.set_progress_handler(_stop_if_too_slow, 10_000)
        yield conn
    finally:
        conn.close()