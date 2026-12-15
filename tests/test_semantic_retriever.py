import json
import re
from pathlib import Path

import numpy as np
import pytest

from assistant.config import PROJECT_ROOT
from assistant.retrieval.bm25_retriever import BM25Retriever
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.factory import create_retriever
from assistant.retrieval.loader import load_policies
from assistant.retrieval.semantic_retriever import (
    DEFAULT_MODEL_CACHE,
    FastEmbedEmbedder,
    SemanticRetriever,
    chunks_fingerprint,
    save_embeddings,
)


class BagOfWordsEmbedder:
    """Deterministic stand-in: hashed word counts. Shared words => higher cosine."""

    name = "fake-bow"
    dim = 256

    def __init__(self):
        self.document_calls = 0

    def _vector(self, text):
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[a-z]+", text.lower()):
            vector[hash(word) % self.dim] += 1
        return vector

    def embed_documents(self, texts):
        self.document_calls += 1
        return np.array([self._vector(t) for t in texts])

    def embed_query(self, text):
        return self._vector(text)


@pytest.fixture(scope="module")
def chunks():
    return chunk_policies(load_policies())


def test_ranks_by_cosine_and_returns_structured_results(chunks):
    retriever = SemanticRetriever(chunks, BagOfWordsEmbedder(), min_score=0.05)
    response = retriever.search("boleto bank slip valid for 3 days", top_k=3)
    assert response.results and response.results[0].chunk_id == "payment_policy#boleto"
    scores = [r.score for r in response.results]
    assert scores == sorted(scores, reverse=True) and all(-1 <= s <= 1 for s in scores)
    assert set(response.results[0].to_dict()) == {"chunk_id", "doc_id", "title", "section", "text", "score"}


def test_threshold_rejects_unrelated_queries_and_flags_no_policy(chunks):
    retriever = SemanticRetriever(chunks, BagOfWordsEmbedder(), min_score=0.5)
    response = retriever.search("zzzz qqqq xxxx")
    assert response.results == () and response.no_relevant_policy is True


def test_doc_filter_and_argument_validation(chunks):
    retriever = SemanticRetriever(chunks, BagOfWordsEmbedder(), min_score=0.0)
    assert all(r.doc_id == "return_policy" for r in retriever.search("refund", doc_id="return_policy").results)
    for query, top_k in [("", 3), ("refund", 0), ("refund", 11), ("refund", True)]:
        with pytest.raises(ValueError):
            retriever.search(query, top_k=top_k)
    with pytest.raises(ValueError):
        retriever.search("refund", doc_id="  ")
    for bad in (2.0, float("nan")):
        with pytest.raises(ValueError):
            SemanticRetriever(chunks, BagOfWordsEmbedder(), min_score=bad)


def test_embeddings_file_is_reused_and_stale_files_are_recomputed(chunks, tmp_path):
    path = tmp_path / "emb.npz"
    save_embeddings(path, chunks, BagOfWordsEmbedder())
    reused = BagOfWordsEmbedder()
    SemanticRetriever(chunks, reused, embeddings_path=path)
    assert reused.document_calls == 0  # loaded from file

    stale = BagOfWordsEmbedder()
    SemanticRetriever(chunks[:-1], stale, embeddings_path=path)  # chunk set changed
    assert stale.document_calls == 1

    path.write_bytes(b"not an npz")
    broken = BagOfWordsEmbedder()
    SemanticRetriever(chunks, broken, embeddings_path=path)
    assert broken.document_calls == 1


def test_fingerprint_depends_on_text_and_model(chunks):
    assert chunks_fingerprint(chunks, "a") != chunks_fingerprint(chunks, "b")
    assert chunks_fingerprint(chunks, "a") == chunks_fingerprint(list(chunks), "a")


def _write_chunks(path: Path, chunks):
    path.write_text("".join(json.dumps(c.to_dict()) + "\n" for c in chunks), encoding="utf-8")


def test_factory_defaults_to_bm25_and_rejects_unknown_kinds(chunks, tmp_path):
    path = tmp_path / "chunks.jsonl"
    _write_chunks(path, chunks)
    assert isinstance(create_retriever({"min_score": 0.3}, path), BM25Retriever)
    with pytest.raises(ValueError, match="Unsupported policy.retriever"):
        create_retriever({"retriever": "magic"}, path)


def test_factory_falls_back_to_bm25_when_the_model_cannot_load(chunks, tmp_path, monkeypatch, caplog):
    path = tmp_path / "chunks.jsonl"
    _write_chunks(path, chunks)

    def boom(*args, **kwargs):
        raise RuntimeError("no network")

    monkeypatch.setattr("assistant.retrieval.semantic_retriever.FastEmbedEmbedder", boom)
    with caplog.at_level("WARNING"):
        retriever = create_retriever({"retriever": "semantic", "min_score": 0.3}, path)
    assert isinstance(retriever, BM25Retriever) and "falling back to BM25" in caplog.text


# ---- real model (skipped when the model has not been downloaded) -----------------------

model_available = (DEFAULT_MODEL_CACHE.exists() and any(DEFAULT_MODEL_CACHE.iterdir())) if DEFAULT_MODEL_CACHE.exists() else False


@pytest.mark.skipif(not model_available, reason="embedding model not downloaded")
def test_real_model_understands_paraphrases_that_keywords_miss(chunks):
    retriever = SemanticRetriever(chunks, FastEmbedEmbedder(), min_score=0.55)
    for question, expected in [
        ("Can I get my money back if I cancel?", {"refund_policy#refund-eligibility", "cancellation_policy#refund-after-cancellation"}),
        ("The courier could not find my house", {"delivery_policy#failed-delivery"}),
        ("Can I return a cake I bought?", {"return_policy#non-returnable-items"}),
    ]:
        top3 = {r.chunk_id for r in retriever.search(question, top_k=3).results}
        assert top3 & expected, question
    # Clearly unrelated questions fall below the threshold. Questions that merely share topic
    # words with the policies (e.g. "How many orders were delivered?" scores 0.71) do not;
    # the answer step rejects those.
    for off_topic in ("What is the CEO's favorite color?", "What is the capital of France?"):
        assert retriever.search(off_topic).no_relevant_policy, off_topic
