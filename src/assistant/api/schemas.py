"""Pydantic request/response models for the HTTP API."""

from __future__ import annotations

import unicodedata
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_QUESTION_CHARS = 500

AnswerStatus = Literal["ok", "no_policy_found", "sql_failed", "unsupported", "refused", "error"]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(description="Natural-language question (1-500 characters).")
    debug: bool = Field(default=False, description="Include the full tool trace in the response.")

    @field_validator("question")
    @classmethod
    def _clean_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be empty.")
        if len(value) > MAX_QUESTION_CHARS:
            raise ValueError(f"question must be at most {MAX_QUESTION_CHARS} characters.")
        if any(unicodedata.category(character) == "Cc" for character in value):
            raise ValueError("question must not contain control characters.")
        return value


class RouteInfo(BaseModel):
    label: Literal["sql", "policy", "both"]
    confidence: float
    router: str


class SQLInfo(BaseModel):
    query: str
    columns: list[str]
    rows_preview: list[list[Any]]
    row_count: int
    truncated: bool
    attempts: int


class PolicySourceInfo(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    section: str
    score: float
    snippet: str


class ToolTraceInfo(BaseModel):
    tool: str
    arguments: dict[str, Any]
    outcome: str
    duration_ms: int


class ChatResponse(BaseModel):
    request_id: str
    status: AnswerStatus
    answer: str
    route: RouteInfo
    tools_used: list[str]
    sql: Optional[SQLInfo] = None
    policy_sources: list[PolicySourceInfo]
    warnings: list[str]
    latency_ms: int
    trace: Optional[list[ToolTraceInfo]] = Field(
        default=None, description="Only present when the request set debug=true."
    )


class ErrorResponse(BaseModel):
    status: Literal["error"] = "error"
    message: str
    request_id: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: str
    policy_index: str
    mcp_server: str
    llm: str
    router: str


class PolicyDocumentInfo(BaseModel):
    doc_id: str
    title: str
    version: str
    sections: int
