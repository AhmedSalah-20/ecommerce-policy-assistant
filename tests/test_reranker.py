import json

import pytest

from assistant.retrieval.base import PolicySearchResponse, PolicySearchResult
from assistant.retrieval.bm25_retriever import BM25Retriever
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.factory import create_retriever
from assistant.retrieval.loader import load_policies
from assistant.retrieval.reranker import RerankingRetriever


def _result(name: str, score: float) -> PolicySearchResult:
    return PolicySearchResult(
        chunk_id=f"doc#{name}", doc_id="doc", title="Doc", section=name, text=name, score=score
    )


class FixedRetriever:
    """Returns the given results (best similarity first) and records the requested top_k."""

    def __init__(self, results):
        self.results = tuple(results)
        self.requested_top_k = None

    def search(self, query, top_k=3, doc_id=None):
        self.requested_top_k = top_k
        results = self.results[:top_k]
        return PolicySearchResponse(results=results, no_relevant_policy=not results)


class LookupCrossEncoder:
    """Deterministic stand-in: each text has a fixed relevance score."""

    def __init__(self, scores):
        self.scores = scores

    def score(self, query, texts):
        return [self.scores[text] for text in texts]


class FailingCrossEncoder:
    def score(self, query, texts):
        raise RuntimeError("onnx exploded")


BASE = [_result("a", 0.90), _result("b", 0.80), _result("c", 0.70), _result("d", 0.60)]


def test_order_follows_cross_encoder_scores():
    reranker = RerankingRetriever(FixedRetriever(BASE), LookupCrossEncoder({"a": 0.1, "b": 0.5, "c": 3.0, "d": -2.0}))
    response = reranker.search("question", top_k=4)
    assert [r.section for r in response.results] == ["c", "b", "a", "d"]
    assert response.no_relevant_policy is False


def test_results_are_limited_to_top_k_and_candidates_are_fetched():
    base = FixedRetriever(BASE)
    reranker = RerankingRetriever(base, LookupCrossEncoder({"a": 0, "b": 1, "c": 2, "d": 3}), candidates=8)
    response = reranker.search("question", top_k=2)
    assert [r.section for r in response.results] == ["d", "c"]
    assert base.requested_top_k == 8
    reranker.search("question", top_k=10)
    assert base.requested_top_k == 10  # never fewer candidates than top_k


def test_original_similarity_score_is_kept():
    reranker = RerankingRetriever(FixedRetriever(BASE), LookupCrossEncoder({"a": 0, "b": 0, "c": 0, "d": 9}))
    top = reranker.search("question", top_k=1).results[0]
    assert top.section == "d" and top.score == 0.60


def test_empty_base_response_is_returned_unchanged():
    reranker = RerankingRetriever(FixedRetriever([]), FailingCrossEncoder())
    response = reranker.search("off-topic question")
    assert response.results == () and response.no_relevant_policy is True


def test_scoring_failure_falls_back_to_base_order(caplog):
    reranker = RerankingRetriever(FixedRetriever(BASE), FailingCrossEncoder())
    with caplog.at_level("WARNING"):
        response = reranker.search("question", top_k=3)
    assert [r.section for r in response.results] == ["a", "b", "c"]
    assert "Reranking failed" in caplog.text


def test_argument_validation():
    with pytest.raises(ValueError):
        RerankingRetriever(FixedRetriever(BASE), LookupCrossEncoder({}), candidates=0)
    reranker = RerankingRetriever(FixedRetriever(BASE), LookupCrossEncoder({}))
    for top_k in (0, 11, True):
        with pytest.raises(ValueError):
            reranker.search("question", top_k=top_k)


@pytest.fixture()
def chunks_path(tmp_path):
    path = tmp_path / "chunks.jsonl"
    path.write_text(
        "".join(json.dumps(c.to_dict()) + "\n" for c in chunk_policies(load_policies())), encoding="utf-8"
    )
    return path


def test_factory_without_reranker_returns_base_retriever(chunks_path):
    assert isinstance(create_retriever({"min_score": 0.3}, chunks_path), BM25Retriever)
    config = {"min_score": 0.3, "reranker": {"enabled": False}}
    assert isinstance(create_retriever(config, chunks_path), BM25Retriever)


def test_factory_wraps_retriever_when_enabled(chunks_path, monkeypatch):
    monkeypatch.setattr(
        "assistant.retrieval.reranker.FastEmbedCrossEncoder", lambda *args, **kwargs: LookupCrossEncoder({})
    )
    config = {"min_score": 0.3, "reranker": {"enabled": True, "candidates": 5}}
    assert isinstance(create_retriever(config, chunks_path), RerankingRetriever)


def test_factory_keeps_base_retriever_when_reranker_cannot_load(chunks_path, monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise RuntimeError("no network")

    monkeypatch.setattr("assistant.retrieval.reranker.FastEmbedCrossEncoder", boom)
    with caplog.at_level("WARNING"):
        retriever = create_retriever({"min_score": 0.3, "reranker": {"enabled": True}}, chunks_path)
    assert isinstance(retriever, BM25Retriever) and "Reranker unavailable" in caplog.text
