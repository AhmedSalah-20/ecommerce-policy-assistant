"""Choose the policy retriever from configuration, with a BM25 fallback."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from assistant.config import PROJECT_ROOT
from assistant.retrieval.base import Retriever
from assistant.retrieval.bm25_retriever import BM25Retriever

logger = logging.getLogger(__name__)

SUPPORTED_RETRIEVERS = ("bm25", "semantic")


def _path(value: Any, default: Path) -> Path:
    if not value:
        return default
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def create_retriever(policy_config: dict[str, Any], chunks_path: Path) -> Retriever:
    """``policy.retriever`` = ``semantic`` (embeddings) or ``bm25`` (keywords; the default).

    If the semantic model cannot be loaded (missing package, no network for the first
    download), BM25 is used instead and a warning is logged; the assistant keeps working.
    When ``policy.reranker.enabled`` is true, the retriever is wrapped with a cross-encoder.
    """
    retriever = _create_base_retriever(policy_config, chunks_path)
    reranker_config = policy_config.get("reranker") or {}
    if not reranker_config.get("enabled"):
        return retriever
    return _with_reranker(retriever, reranker_config)


def _with_reranker(retriever: Retriever, reranker_config: dict[str, Any]) -> Retriever:
    try:
        from assistant.retrieval import reranker

        cross_encoder = reranker.FastEmbedCrossEncoder(
            str(reranker_config.get("model") or reranker.DEFAULT_MODEL),
            _path(reranker_config.get("cache_dir"), reranker.DEFAULT_MODEL_CACHE),
        )
        return reranker.RerankingRetriever(
            retriever,
            cross_encoder,
            candidates=int(reranker_config.get("candidates", reranker.DEFAULT_CANDIDATES)),
        )
    except Exception as error:  # ImportError, download or ONNX failure: keep the base retriever
        logger.warning("Reranker unavailable (%s); using the retriever without reranking.", error)
        return retriever


def _create_base_retriever(policy_config: dict[str, Any], chunks_path: Path) -> Retriever:
    kind = str(policy_config.get("retriever", "bm25")).strip().lower()
    if kind not in SUPPORTED_RETRIEVERS:
        raise ValueError(
            f"Unsupported policy.retriever '{kind}'. Supported: {', '.join(SUPPORTED_RETRIEVERS)}."
        )
    bm25_min_score = float(policy_config.get("min_score", 0.3))
    if kind == "bm25":
        return BM25Retriever.from_jsonl(chunks_path, min_score=bm25_min_score)

    try:
        from assistant.retrieval import semantic_retriever as semantic

        embedder = semantic.FastEmbedEmbedder(
            str(policy_config.get("embedding_model") or semantic.DEFAULT_MODEL),
            _path(policy_config.get("embedding_cache"), semantic.DEFAULT_MODEL_CACHE),
        )
        return semantic.SemanticRetriever.from_jsonl(
            chunks_path,
            min_score=float(policy_config.get("semantic_min_score", semantic.DEFAULT_MIN_SCORE)),
            embedder=embedder,
            embeddings_path=_path(policy_config.get("embeddings_path"), semantic.DEFAULT_EMBEDDINGS_PATH),
        )
    except Exception as error:  # ImportError, download or ONNX failure: degrade, don't crash
        logger.warning("Semantic retriever unavailable (%s); falling back to BM25.", error)
        return BM25Retriever.from_jsonl(chunks_path, min_score=bm25_min_score)
