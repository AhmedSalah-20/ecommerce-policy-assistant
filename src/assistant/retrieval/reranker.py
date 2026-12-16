"""Cross-encoder reranking on top of any policy retriever (order only, threshold unchanged)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

from assistant.config import PROJECT_ROOT
from assistant.retrieval.base import PolicySearchResponse, Retriever
from assistant.retrieval.bm25_retriever import MAX_TOP_K

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
DEFAULT_CANDIDATES = 8
DEFAULT_MODEL_CACHE = PROJECT_ROOT / "data" / "processed" / "reranker_model"


class CrossEncoder(Protocol):
    """Scores (query, text) pairs; higher means more relevant."""

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedCrossEncoder:
    """Local ONNX cross-encoder (no API, no quota). The model is downloaded once."""

    def __init__(self, model_name: str = DEFAULT_MODEL, cache_dir: Path = DEFAULT_MODEL_CACHE) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # imported lazily: optional dependency

        self.name = model_name
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._model = TextCrossEncoder(model_name, cache_dir=str(cache_dir))

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [float(value) for value in self._model.rerank(query, texts)]


class RerankingRetriever:
    """Fetch ``candidates`` results from a base retriever and reorder them with a cross-encoder.

    The base retriever still decides whether any policy is relevant, and each result keeps
    its original similarity ``score``; only the order changes. If scoring fails, the base
    results are returned unchanged.
    """

    def __init__(self, base: Retriever, cross_encoder: CrossEncoder, candidates: int = DEFAULT_CANDIDATES) -> None:
        if isinstance(candidates, bool) or not isinstance(candidates, int) or candidates < 1:
            raise ValueError("candidates must be a positive integer.")
        self._base = base
        self._cross_encoder = cross_encoder
        self._candidates = candidates

    def search(self, query: str, top_k: int = 3, doc_id: str | None = None) -> PolicySearchResponse:
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise ValueError(f"top_k must be an integer between 1 and {MAX_TOP_K}.")
        pool = min(max(self._candidates, top_k), MAX_TOP_K)
        response = self._base.search(query, top_k=pool, doc_id=doc_id)
        if not response.results:
            return response
        try:
            scores = self._cross_encoder.score(query, [result.text for result in response.results])
            if len(scores) != len(response.results):
                raise ValueError(f"expected {len(response.results)} scores, got {len(scores)}")
        except Exception as error:  # model or ONNX failure: keep the base order, don't crash
            logger.warning("Reranking failed (%s); using the base retriever order.", error)
            return PolicySearchResponse(results=response.results[:top_k], no_relevant_policy=False)
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
        return PolicySearchResponse(
            results=tuple(response.results[i] for i in order[:top_k]),
            no_relevant_policy=False,
        )
