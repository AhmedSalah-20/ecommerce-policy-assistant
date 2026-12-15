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
    """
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
