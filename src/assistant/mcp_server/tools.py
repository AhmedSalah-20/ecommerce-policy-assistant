"""Validated MCP tool handlers delegating to the tested core modules."""

from __future__ import annotations

import logging
import math
import time
from pathlib import Path
from typing import Any

from assistant.config import PROJECT_ROOT, load_config
from assistant.database.executor import DEFAULT_MAX_ROWS, MAX_ROWS_CAP, execute_query
from assistant.database.schema_catalog import (
    DEFAULT_SCHEMA_CATALOG,
    explain_schema,
    introspect_schema,
    load_schema_catalog,
    merge_schema_catalog,
)
from assistant.retrieval.base import Retriever
from assistant.retrieval.bm25_retriever import MAX_TOP_K
from assistant.retrieval.factory import create_retriever

logger = logging.getLogger(__name__)


def _resolve_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Configuration '{label}' must be a non-empty path.")
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _positive_integer(value: Any, label: str, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"Configuration '{label}' must be an integer between 1 and {maximum}.")
    return value


class ToolHandlers:
    """Prepared application dependencies and direct, testable tool functions."""

    def __init__(
        self,
        db_path: Path,
        catalog_path: Path,
        retriever: Retriever,
        default_max_rows: int,
        max_rows_cap: int,
        timeout_seconds: float,
        default_top_k: int,
        top_k_cap: int,
    ) -> None:
        self.db_path = db_path
        self.catalog_path = catalog_path
        self.retriever = retriever
        self.default_max_rows = default_max_rows
        self.max_rows_cap = max_rows_cap
        self.timeout_seconds = timeout_seconds
        self.default_top_k = default_top_k
        self.top_k_cap = top_k_cap

    def run_sql(self, query: str, max_rows: int | None = None) -> dict[str, Any]:
        """Validate and execute one read-only SQL query."""
        effective_max_rows = self.default_max_rows if max_rows is None else max_rows
        if (
            isinstance(effective_max_rows, bool)
            or not isinstance(effective_max_rows, int)
            or not 1 <= effective_max_rows <= self.max_rows_cap
        ):
            raise ValueError(
                f"max_rows must be an integer between 1 and {self.max_rows_cap}."
            )

        started = time.monotonic()
        logger.info(
            "MCP run_sql called: query=%r max_rows=%d",
            query,
            effective_max_rows,
        )
        result = execute_query(
            query,
            self.db_path,
            max_rows=effective_max_rows,
            timeout_s=self.timeout_seconds,
        )
        outcome = "error" if "error" in result else "success"
        logger.info(
            "MCP run_sql finished: outcome=%s duration_ms=%d",
            outcome,
            round((time.monotonic() - started) * 1000),
        )
        return result

    def search_policies(
        self,
        query: str,
        top_k: int | None = None,
        doc_id: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve relevant policy chunks without generating an answer."""
        effective_top_k = self.default_top_k if top_k is None else top_k
        if (
            isinstance(effective_top_k, bool)
            or not isinstance(effective_top_k, int)
            or not 1 <= effective_top_k <= self.top_k_cap
        ):
            raise ValueError(f"top_k must be an integer between 1 and {self.top_k_cap}.")

        started = time.monotonic()
        logger.info(
            "MCP search_policies called: query=%r top_k=%d doc_id=%r",
            query,
            effective_top_k,
            doc_id,
        )
        result = self.retriever.search(
            query,
            top_k=effective_top_k,
            doc_id=doc_id,
        ).to_dict()
        logger.info(
            "MCP search_policies finished: results=%d no_relevant_policy=%s duration_ms=%d",
            len(result["results"]),
            result["no_relevant_policy"],
            round((time.monotonic() - started) * 1000),
        )
        return result

    def explain_schema(self, table_name: str | None = None) -> dict[str, Any]:
        """Return the catalog merged with live database metadata."""
        started = time.monotonic()
        logger.info("MCP explain_schema called: table_name=%r", table_name)
        result = explain_schema(
            self.db_path,
            catalog_path=self.catalog_path,
            table_name=table_name,
        )
        logger.info(
            "MCP explain_schema finished: outcome=success duration_ms=%d",
            round((time.monotonic() - started) * 1000),
        )
        return result


def create_tool_handlers(config: dict[str, Any] | None = None) -> ToolHandlers:
    """Validate runtime configuration and prepare core dependencies once."""
    settings = load_config() if config is None else config
    if not isinstance(settings, dict):
        raise ValueError("Application configuration must be a mapping.")

    database_config = settings.get("database")
    policy_config = settings.get("policy")
    if not isinstance(database_config, dict) or not isinstance(policy_config, dict):
        raise ValueError("Configuration must include database and policy mappings.")

    db_path = _resolve_path(database_config.get("path"), "database.path")
    catalog_value = database_config.get("schema_catalog", str(DEFAULT_SCHEMA_CATALOG))
    catalog_path = _resolve_path(catalog_value, "database.schema_catalog")
    chunks_path = _resolve_path(policy_config.get("chunks_path"), "policy.chunks_path")

    if not db_path.is_file():
        raise FileNotFoundError(f"Database file not found: {db_path}")
    if not chunks_path.is_file():
        raise FileNotFoundError(
            f"Policy chunk file not found: {chunks_path}. Build it with "
            "'python data_prep/build_policy_index.py'."
        )

    max_rows_cap = _positive_integer(
        database_config.get("max_rows_cap", MAX_ROWS_CAP),
        "database.max_rows_cap",
        MAX_ROWS_CAP,
    )
    default_max_rows = _positive_integer(
        database_config.get("max_rows", DEFAULT_MAX_ROWS),
        "database.max_rows",
        max_rows_cap,
    )
    timeout_seconds = database_config.get("timeout_seconds", 5)
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0
    ):
        raise ValueError("Configuration 'database.timeout_seconds' must be positive and finite.")

    top_k_cap = _positive_integer(
        policy_config.get("top_k_cap", MAX_TOP_K),
        "policy.top_k_cap",
        MAX_TOP_K,
    )
    default_top_k = _positive_integer(
        policy_config.get("top_k", 3),
        "policy.top_k",
        top_k_cap,
    )

    retriever = create_retriever(policy_config, chunks_path)
    catalog = load_schema_catalog(catalog_path)
    merge_schema_catalog(catalog, introspect_schema(db_path))

    return ToolHandlers(
        db_path=db_path,
        catalog_path=catalog_path,
        retriever=retriever,
        default_max_rows=default_max_rows,
        max_rows_cap=max_rows_cap,
        timeout_seconds=float(timeout_seconds),
        default_top_k=default_top_k,
        top_k_cap=top_k_cap,
    )
