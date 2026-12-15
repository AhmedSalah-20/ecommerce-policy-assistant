"""FastMCP server exposing exactly the three project tools over stdio."""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from assistant.database.schema_catalog import SchemaCatalogError
from assistant.logging_setup import setup_logging
from assistant.mcp_server.tools import ToolHandlers, create_tool_handlers

logger = logging.getLogger(__name__)


def _tool_error(error_type: str, message: str, hint: str) -> ToolError:
    return ToolError(
        json.dumps(
            {"error": {"type": error_type, "message": message, "hint": hint}},
            ensure_ascii=False,
        )
    )


def _create_server_from_handlers(handlers: ToolHandlers) -> FastMCP:
    server = FastMCP(
        name="ecommerce-policy-assistant",
        instructions=(
            "Use run_sql for read-only Olist database queries, search_policies for "
            "fictional marketplace policy passages, and explain_schema for database "
            "structure. Ground answers only in returned tool results."
        ),
    )

    @server.tool(
        name="run_sql",
        description=(
            "Execute one validated, read-only SQLite SELECT query against the Olist "
            "e-commerce database. Returns columns, rows, row count, truncation status, "
            "and the executed SQL. Write or administrative statements are rejected."
        ),
    )
    def run_sql(query: str, max_rows: int = handlers.default_max_rows) -> dict[str, Any]:
        try:
            result = handlers.run_sql(query, max_rows=max_rows)
        except ValueError as error:
            logger.warning("MCP run_sql argument rejected: %s", error)
            raise _tool_error(
                "validation_error",
                str(error),
                f"max_rows must be between 1 and {handlers.max_rows_cap}.",
            ) from error
        except FileNotFoundError as error:
            logger.error("MCP run_sql setup failure: %s", error)
            raise _tool_error(
                "database_error",
                "The configured database is not available.",
                "Check the database path in configs/settings.yaml.",
            ) from error

        if "error" in result:
            raise ToolError(json.dumps(result, ensure_ascii=False))
        return result

    @server.tool(
        name="search_policies",
        description=(
            "Retrieve the most relevant passages from the project's fictional policy "
            "documents. Returns source metadata and relevance scores; does not answer "
            "or summarize the question."
        ),
    )
    def search_policies(
        query: str,
        top_k: int = handlers.default_top_k,
        doc_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            return handlers.search_policies(query, top_k=top_k, doc_id=doc_id)
        except ValueError as error:
            logger.warning("MCP search_policies argument rejected: %s", error)
            raise _tool_error(
                "validation_error",
                str(error),
                f"top_k must be between 1 and {handlers.top_k_cap}; query must be non-empty.",
            ) from error

    @server.tool(
        name="explain_schema",
        description=(
            "Describe the Olist database schema. Omit table_name for a compact overview, "
            "or provide a table name for full column, key, relationship, and business "
            "convention details. Returns metadata only, not business rows."
        ),
    )
    def explain_schema_tool(table_name: str | None = None) -> dict[str, Any]:
        try:
            return handlers.explain_schema(table_name=table_name)
        except SchemaCatalogError as error:
            logger.error("MCP explain_schema catalog failure: %s", error)
            raise _tool_error(
                "schema_error",
                "The schema catalog does not match the live database.",
                "Check configs/schema_descriptions.yaml against the database schema.",
            ) from error
        except ValueError as error:
            logger.warning("MCP explain_schema argument rejected: %s", error)
            raise _tool_error(
                "validation_error",
                str(error),
                "Use a table name returned by explain_schema without a table filter.",
            ) from error
        except FileNotFoundError as error:
            logger.error("MCP explain_schema setup failure: %s", error)
            raise _tool_error(
                "schema_error",
                "The configured database or schema catalog is not available.",
                "Check database.path and database.schema_catalog in configs/settings.yaml.",
            ) from error

    return server


def create_server(config: dict[str, Any] | None = None) -> FastMCP:
    """Create the MCP server and validate dependencies before serving requests."""
    return _create_server_from_handlers(create_tool_handlers(config))


def main() -> None:
    """Run the MCP server over stdio; protocol traffic uses stdout."""
    setup_logging()
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
