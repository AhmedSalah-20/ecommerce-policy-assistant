"""Typed LangGraph state."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from assistant.orchestration.models import PolicySource, ToolTrace


class AssistantState(TypedDict, total=False):
    question: str
    route: str
    route_confidence: float
    route_fallback: bool  # 'both' chosen because the router was unsure, not because the question needs both
    refused: bool  # a data-modification request was refused before any tool or LLM call
    sql_question: str
    policy_question: str
    # SQL branch
    sql: str
    sql_attempts: int  # executions so far
    sql_status: str  # "ok" | "unsupported" | "failed"
    sql_reason: str
    sql_error: dict[str, Any]
    sql_result: dict[str, Any]
    # policy branch
    policy_found: bool
    policy_chunks: list[dict[str, Any]]
    policy_sources: list[PolicySource]
    # output
    answer: str
    status: str
    error_message: str
    warnings: Annotated[list[str], operator.add]
    trace: Annotated[list[ToolTrace], operator.add]
