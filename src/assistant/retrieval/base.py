"""Shared policy retrieval response types and interface."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True)
class PolicySearchResult:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    text: str
    score: float

    def to_dict(self) -> dict[str, str | float]:
        return asdict(self)


@dataclass(frozen=True)
class PolicySearchResponse:
    results: tuple[PolicySearchResult, ...]
    no_relevant_policy: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "results": [result.to_dict() for result in self.results],
            "no_relevant_policy": self.no_relevant_policy,
        }


class Retriever(Protocol):
    """Minimal interface implemented by policy retrievers."""

    def search(
        self,
        query: str,
        top_k: int = 3,
        doc_id: str | None = None,
    ) -> PolicySearchResponse:
        """Return the most relevant policy chunks and the no-answer decision."""
