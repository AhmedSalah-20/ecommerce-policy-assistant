"""BM25 policy search with a configurable minimum relevance score."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from assistant.retrieval.base import PolicySearchResponse, PolicySearchResult
from assistant.retrieval.chunker import PolicyChunk

DEFAULT_MIN_SCORE = 1.0
MAX_TOP_K = 10
_TOKEN_PATTERN = re.compile(r"\w+", flags=re.UNICODE)
_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
        "could", "did", "do", "does", "for", "from", "give", "has", "have", "he",
        "her", "hers", "him", "his", "how", "i", "if", "in", "into", "is", "it",
        "its", "me", "my", "of", "on", "or", "our", "please", "she", "that", "the",
        "their", "them", "there", "these", "they", "this", "those", "to", "us",
        "was", "we", "were", "what", "when", "where", "which", "who", "why", "will",
        "with", "would", "you", "your", "s",
    }
)
_TOKEN_ALIASES = {
    "cancellation": "cancel",
    "cancellations": "cancel",
    "cancelled": "cancel",
    "canceled": "cancel",
    "cancelling": "cancel",
    "canceling": "cancel",
    "shipping": "ship",
    "shipped": "ship",
    "ships": "ship",
    "delivery": "deliver",
    "delivered": "deliver",
    "days": "day",
    "methods": "method",
    "accepted": "accept",
    "expires": "expire",
    "refunded": "refund",
    "refunds": "refund",
}


# Every document is a policy, so these words say nothing about which one is meant.
_GENERIC_QUERY_WORDS = frozenset({"policy", "policies"})


# Policy-domain thesaurus: everyday wording -> the words the policies use. Extra terms are
# appended to the query, so the original words still count.
_QUERY_EXPANSIONS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), extra)
    for pattern, extra in (
        (r"\bmoney back\b|\breimburs\w*|\bget my money\b|\bpaid back\b", "refund"),
        (r"\b(?:broken|faulty|defect\w*|damag\w*|not working|stopped working)\b", "defective damaged replacement"),
        (r"\bwrong (?:item|product)\b|\bnot what i ordered\b", "different description defective"),
        (r"\b(?:delete|remove|stop|undo|abort)\b", "cancel"),
        (r"\bsend(?:ing)? \w*\s?back\b|\bgive back\b", "return"),
        (r"\b(?:parcel|shipment)\b", "package"),
        (r"\bcourier\b", "carrier"),
        (r"\b(?:delay\w*|arrive late)\b", "late delivery"),
        (r"\b(?:contact|call|phone|speak|talk|reach)\b", "support"),
        (r"\b(?:complain\w*|unhappy|dissatisfied)\b", "complaint escalation"),
        (r"\bbank slip\b", "boleto"),
        (r"\b(?:delivery|shipping) (?:fees?|costs?)\b", "freight"),
        (r"\b(?:monthly payments?|instal+ments?)\b", "installments"),
    )
)


def expand_query(text: str) -> str:
    """Append policy wording for everyday phrases, e.g. 'money back' -> 'refund'."""
    extras = [extra for pattern, extra in _QUERY_EXPANSIONS if pattern.search(text)]
    return " ".join([text, *extras])


def tokenize_query(text: str, expand: bool = True) -> list[str]:
    """Tokenize a query, dropping generic words unless they are all the query contains."""
    tokens = tokenize(expand_query(text) if expand else text)
    specific = [token for token in tokens if token not in _GENERIC_QUERY_WORDS]
    return specific or tokens


def stem(token: str) -> str:
    """Light suffix stripping so 'returned', 'returns' and 'return' share one index term."""
    if len(token) <= 4 or not token.isalpha():
        return token
    if token.endswith("ies"):
        token = token[:-3] + "y"
    elif token.endswith("ing") and len(token) > 6:
        token = token[:-3]
    elif token.endswith("ed") and len(token) > 5:
        token = token[:-2]
    elif token.endswith("s") and not token.endswith("ss"):
        token = token[:-1]
    if token.endswith("e") and len(token) > 4:
        token = token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    """Lowercase, normalize common policy inflections, and remove query filler words."""
    tokens = []
    for token in _TOKEN_PATTERN.findall(text.lower()):
        if token in _STOP_WORDS:
            continue
        token = _TOKEN_ALIASES.get(token) or stem(token)
        if token:
            tokens.append(token)
    return tokens


class BM25Retriever:
    """In-memory BM25 index over policy chunks loaded from JSONL or Python objects."""

    def __init__(
        self,
        chunks: list[PolicyChunk],
        min_score: float = DEFAULT_MIN_SCORE,
        expand_queries: bool = True,
    ) -> None:
        if not chunks:
            raise ValueError("At least one policy chunk is required.")
        if not math.isfinite(min_score) or min_score <= 0:
            raise ValueError("min_score must be a finite number greater than zero.")

        self._chunks = tuple(chunks)
        self._min_score = min_score
        self._expand_queries = expand_queries
        self._index = BM25Okapi([tokenize(chunk.text) for chunk in chunks])

    @classmethod
    def from_jsonl(
        cls,
        path: str | Path,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> BM25Retriever:
        """Load policy chunks from a JSON Lines file with actionable line errors."""
        jsonl_path = Path(path)
        if not jsonl_path.is_file():
            raise FileNotFoundError(f"Policy chunk file not found: {jsonl_path}")

        chunks: list[PolicyChunk] = []
        with jsonl_path.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    record: Any = json.loads(line)
                    if not isinstance(record, dict):
                        raise ValueError("record must be a JSON object")
                    chunks.append(PolicyChunk.from_dict(record))
                except (json.JSONDecodeError, ValueError) as error:
                    raise ValueError(
                        f"Invalid policy chunk at {jsonl_path}:{line_number}: {error}"
                    ) from error

        return cls(chunks, min_score=min_score)

    def search(
        self,
        query: str,
        top_k: int = 3,
        doc_id: str | None = None,
    ) -> PolicySearchResponse:
        """Rank chunks and reject results below the minimum BM25 score."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise ValueError(f"top_k must be an integer between 1 and {MAX_TOP_K}.")
        if doc_id is not None and (not isinstance(doc_id, str) or not doc_id.strip()):
            raise ValueError("doc_id must be a non-empty string when provided.")

        query_tokens = tokenize_query(query, expand=self._expand_queries)
        if not query_tokens:
            return PolicySearchResponse(results=(), no_relevant_policy=True)

        scores = self._index.get_scores(query_tokens)
        ranked_indices = sorted(
            (
                index
                for index, chunk in enumerate(self._chunks)
                if doc_id is None or chunk.doc_id == doc_id
            ),
            key=lambda index: (-float(scores[index]), index),
        )

        results: list[PolicySearchResult] = []
        for index in ranked_indices:
            score = float(scores[index])
            if score < self._min_score:
                continue
            chunk = self._chunks[index]
            results.append(
                PolicySearchResult(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    title=chunk.title,
                    section=chunk.section_heading,
                    text=chunk.text,
                    score=score,
                )
            )
            if len(results) == top_k:
                break

        return PolicySearchResponse(
            results=tuple(results),
            no_relevant_policy=not results,
        )
