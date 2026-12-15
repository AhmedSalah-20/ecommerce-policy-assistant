"""Result and trace data classes returned by the assistant."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Status = Literal["ok", "no_policy_found", "sql_failed", "unsupported", "refused", "error"]


@dataclass
class ToolTrace:
    tool: str
    arguments: dict[str, Any]
    outcome: str  # "success" | "error"
    duration_ms: int


@dataclass
class PolicySource:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    score: float
    snippet: str


@dataclass
class SQLTrace:
    query: str
    columns: list[str] = field(default_factory=list)
    rows_preview: list[list[Any]] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    attempts: int = 1


@dataclass
class AssistantResult:
    question: str
    status: Status
    answer: str
    route: str
    route_confidence: float
    tools_used: list[str] = field(default_factory=list)
    sql: SQLTrace | None = None
    policy_sources: list[PolicySource] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    trace: list[ToolTrace] = field(default_factory=list)
    latency_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
