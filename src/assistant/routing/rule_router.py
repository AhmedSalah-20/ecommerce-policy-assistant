"""Deterministic keyword-and-pattern baseline router."""

from __future__ import annotations

import re
from typing import Pattern

from assistant.routing.base import RouteLabel, RoutePrediction


_SQL_CUES = (
    r"\bhow many\b(?!\s+days?\b)",
    r"\bhow much\b",
    r"\bcount\b",
    r"\bnumber of\b",
    r"\btotal\b",
    r"\baverage\b",
    r"\bmean\b",
    r"\bsum\b",
    r"\bmost\b",
    r"\bhighest\b",
    r"\blowest\b",
    r"\btop(?:\s+\d+)?\b",
    r"\bper (?:month|year|state|category)\b",
    r"\bby (?:state|category|seller|month|year|status|city)\b",
    r"\bpercentage\b",
    r"\bpercent\b",
    r"\blist\b",
    r"\bshow me\b",
    r"\bin 20\d{2}\b",
    r"\bwhich (?:state|city|seller|category|product)\b",
)

_POLICY_CUES = (
    r"\bpolicy\b",
    r"\brules?\b",
    r"\bterms?\b",
    r"\bprocedure\b",
    r"\b(?:can|could|may)\b.{0,45}\bcancel\w*\b",
    r"\bcancel\w*\b.{0,35}\b(?:can|could|may|allowed)\b",
    r"\bcan (?:a|the|my) customer\b",
    r"\b(?:can|could|may) i\b(?!\s+(?:see|view|show|list|count|know|get a (?:list|count|breakdown))\b)",
    r"\bam i (?:allowed|eligible)\b",
    r"\beligible\b",
    r"\ballowed\b",
    r"\bhow long\b.{0,45}\b(?:have|take|wait)\b",
    r"\bhow many days do i have\b",
    r"\bdeadline\b",
    r"\bwhat happens if\b",
    r"\bwhat should\b",
    r"\brefund\b",
    r"\breturn\b",
    r"\bwho pays\b.{0,45}\b(?:shipping|return)\b",
    r"\baccepted payment methods?\b",
    r"\bpayment methods?\b.{0,30}\baccepted\b",
    r"\b(?:when|how long).{0,35}\brefund\b",
    r"\bboleto\b.{0,35}\bexpire\b",
    r"\b(?:estimated|expected) delivery\b",
    r"\bdelivery estimate\b",
    r"\bwarranty\b",
    r"\bsupport\b",
    r"\bescalat(?:e|ion)\b",
    r"\bcomplaint\b",
)

_COMPILED_SQL_CUES: tuple[Pattern[str], ...] = tuple(
    re.compile(pattern) for pattern in _SQL_CUES
)
_COMPILED_POLICY_CUES: tuple[Pattern[str], ...] = tuple(
    re.compile(pattern) for pattern in _POLICY_CUES
)
_NON_WORD_CHARACTERS = re.compile(r"[^\w\s]")
_WHITESPACE = re.compile(r"\s+")


class RuleBasedRouter:
    """Route questions using transparent lexical cues and a safe fallback."""

    def __init__(self, default_route: RouteLabel = "both") -> None:
        if default_route not in {"sql", "policy", "both"}:
            raise ValueError("default_route must be 'sql', 'policy', or 'both'.")
        self.default_route = default_route

    def predict(self, question: str) -> RoutePrediction:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string.")

        normalized = _WHITESPACE.sub(
            " ",
            _NON_WORD_CHARACTERS.sub(" ", question.casefold()),
        ).strip()
        sql_score = sum(bool(pattern.search(normalized)) for pattern in _COMPILED_SQL_CUES)
        policy_score = sum(
            bool(pattern.search(normalized)) for pattern in _COMPILED_POLICY_CUES
        )

        if sql_score and policy_score:
            label: RouteLabel = "both"
            evidence_score = min(sql_score, policy_score)
        elif sql_score:
            label = "sql"
            evidence_score = sql_score
        elif policy_score:
            label = "policy"
            evidence_score = policy_score
        else:
            label = self.default_route
            evidence_score = 0

        confidence = min(1.0, evidence_score / 2)
        return RoutePrediction(label=label, confidence=confidence)
