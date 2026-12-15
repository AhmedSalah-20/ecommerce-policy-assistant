"""Embedding-based policy search (cosine similarity), behind the same interface as BM25."""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Protocol

import numpy as np

from assistant.config import PROJECT_ROOT
from assistant.retrieval.base import PolicySearchResponse, PolicySearchResult
from assistant.retrieval.bm25_retriever import MAX_TOP_K
from assistant.retrieval.chunker import PolicyChunk

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_MIN_SCORE = 0.55
DEFAULT_MODEL_CACHE = PROJECT_ROOT / "data" / "processed" / "embedding_model"
DEFAULT_EMBEDDINGS_PATH = PROJECT_ROOT / "data" / "processed" / "policy_embeddings.npz"


class Embedder(Protocol):
    """Turns texts into vectors; documents and queries may use different prompts."""

    name: str

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class FastEmbedEmbedder:
    """Local ONNX embedding model (no API, no quota). The model is downloaded once."""

    def __init__(self, model_name: str = DEFAULT_MODEL, cache_dir: Path = DEFAULT_MODEL_CACHE) -> None:
        from fastembed import TextEmbedding  # imported lazily: optional dependency

        self.name = model_name
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._model = TextEmbedding(model_name, cache_dir=str(cache_dir))

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return np.array(list(self._model.embed(texts)), dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return np.array(list(self._model.query_embed([text])), dtype=np.float32)[0]


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


def chunks_fingerprint(chunks: list[PolicyChunk], model_name: str) -> str:
    """Identifies chunk ids + texts + model, so a stale embeddings file is never reused."""
    digest = hashlib.sha256(model_name.encode("utf-8"))
    for chunk in chunks:
        digest.update(chunk.chunk_id.encode("utf-8"))
        digest.update(chunk.text.encode("utf-8"))
    return digest.hexdigest()


def save_embeddings(path: Path, chunks: list[PolicyChunk], embedder: Embedder) -> None:
    vectors = _normalize(embedder.embed_documents([chunk.text for chunk in chunks]))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, vectors=vectors, fingerprint=np.array(chunks_fingerprint(chunks, embedder.name)))


def _load_embeddings(path: Path, chunks: list[PolicyChunk], model_name: str) -> np.ndarray | None:
    if not path.is_file():
        return None
    try:
        with np.load(path) as data:
            if str(data["fingerprint"]) == chunks_fingerprint(chunks, model_name):
                return data["vectors"]
    except (OSError, ValueError, KeyError):
        pass
    logger.warning("Ignoring stale or unreadable embeddings file %s; recomputing.", path)
    return None


class SemanticRetriever:
    """Cosine-similarity search over chunk embeddings."""

    def __init__(
        self,
        chunks: list[PolicyChunk],
        embedder: Embedder,
        min_score: float = DEFAULT_MIN_SCORE,
        embeddings_path: Path | None = None,
    ) -> None:
        if not chunks:
            raise ValueError("At least one policy chunk is required.")
        if not math.isfinite(min_score) or not -1.0 <= min_score <= 1.0:
            raise ValueError("min_score must be a cosine similarity between -1 and 1.")
        self._chunks = tuple(chunks)
        self._embedder = embedder
        self._min_score = min_score
        vectors = _load_embeddings(embeddings_path, chunks, embedder.name) if embeddings_path else None
        if vectors is None:
            vectors = embedder.embed_documents([chunk.text for chunk in chunks])
        self._vectors = _normalize(np.asarray(vectors, dtype=np.float32))

    @classmethod
    def from_jsonl(
        cls,
        path: str | Path,
        min_score: float = DEFAULT_MIN_SCORE,
        embedder: Embedder | None = None,
        embeddings_path: Path | None = DEFAULT_EMBEDDINGS_PATH,
    ) -> "SemanticRetriever":
        jsonl_path = Path(path)
        if not jsonl_path.is_file():
            raise FileNotFoundError(f"Policy chunk file not found: {jsonl_path}")
        chunks = [
            PolicyChunk.from_dict(json.loads(line))
            for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return cls(chunks, embedder or FastEmbedEmbedder(), min_score, embeddings_path)

    def search(self, query: str, top_k: int = 3, doc_id: str | None = None) -> PolicySearchResponse:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise ValueError(f"top_k must be an integer between 1 and {MAX_TOP_K}.")
        if doc_id is not None and (not isinstance(doc_id, str) or not doc_id.strip()):
            raise ValueError("doc_id must be a non-empty string when provided.")

        query_vector = _normalize(np.asarray(self._embedder.embed_query(query), dtype=np.float32))
        scores = self._vectors @ query_vector
        ranked = sorted(
            (i for i, chunk in enumerate(self._chunks) if doc_id is None or chunk.doc_id == doc_id),
            key=lambda i: (-float(scores[i]), i),
        )
        results: list[PolicySearchResult] = []
        for index in ranked:
            score = float(scores[index])
            if score < self._min_score:
                break  # sorted: everything after this is lower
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
        return PolicySearchResponse(results=tuple(results), no_relevant_policy=not results)
