"""Shared types for interchangeable query routers."""

from dataclasses import dataclass
from typing import Literal, Protocol


RouteLabel = Literal["sql", "policy", "both"]


@dataclass(frozen=True)
class RoutePrediction:
    label: RouteLabel
    confidence: float


class Router(Protocol):
    """Interface implemented by rule-based and trained query routers."""

    def predict(self, question: str) -> RoutePrediction:
        """Return the source route and an estimated confidence."""
