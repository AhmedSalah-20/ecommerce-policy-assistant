"""LangChain tool adapters over the existing MCP tool handlers (no duplicated logic)."""

from __future__ import annotations

import functools
from typing import Any, Callable, Optional, Protocol

from langchain_core.tools import StructuredTool, ToolException
from pydantic import BaseModel, Field


class ToolBackend(Protocol):
    """Anything exposing the three project tools (``ToolHandlers`` or an MCP client wrapper)."""

    def run_sql(self, query: str, max_rows: int | None = None) -> dict[str, Any]: ...

    def search_policies(
        self, query: str, top_k: int | None = None, doc_id: str | None = None
    ) -> dict[str, Any]: ...

    def explain_schema(self, table_name: str | None = None) -> dict[str, Any]: ...


class RunSQLInput(BaseModel):
    query: str = Field(description="One read-only SQLite SELECT query.")
    max_rows: Optional[int] = Field(default=None, description="Maximum rows to return.")


class SearchPoliciesInput(BaseModel):
    query: str = Field(description="Question to search in the policy documents.")
    top_k: Optional[int] = Field(default=None, description="Number of passages to return.")
    doc_id: Optional[str] = Field(default=None, description="Restrict to one policy document.")


class ExplainSchemaInput(BaseModel):
    table_name: Optional[str] = Field(
        default=None, description="Table to describe; omit for an overview of all tables."
    )


def _as_tool_errors(func: Callable[..., Any]) -> Callable[..., Any]:
    """Turn argument/setup errors into ToolException so they become tool messages."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except (ValueError, FileNotFoundError) as error:
            raise ToolException(str(error)) from error

    return wrapper


def build_tools(backend: ToolBackend) -> list[StructuredTool]:
    """Wrap the backend's three tools as LangChain tools; errors become tool messages."""
    return [
        StructuredTool.from_function(
            func=_as_tool_errors(backend.run_sql),
            name="run_sql",
            description="Execute one validated, read-only SQL SELECT on the Olist database.",
            args_schema=RunSQLInput,
            handle_tool_error=True,
        ),
        StructuredTool.from_function(
            func=_as_tool_errors(backend.search_policies),
            name="search_policies",
            description="Retrieve relevant policy passages for a question (no answer generated).",
            args_schema=SearchPoliciesInput,
            handle_tool_error=True,
        ),
        StructuredTool.from_function(
            func=_as_tool_errors(backend.explain_schema),
            name="explain_schema",
            description="Describe the database tables, columns, relationships and conventions.",
            args_schema=ExplainSchemaInput,
            handle_tool_error=True,
        ),
    ]
