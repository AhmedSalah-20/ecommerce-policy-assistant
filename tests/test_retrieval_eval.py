import pytest

from assistant.retrieval.bm25_retriever import BM25Retriever
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import load_policies
from evaluation.evaluate_retrieval import (
    RANKING_THRESHOLD,
    load_gold,
    rank_metrics,
    threshold_row,
    validate_gold,
)


@pytest.fixture(scope="module")
def chunks():
    return chunk_policies(load_policies())


@pytest.fixture(scope="module")
def gold():
    return load_gold()


def test_gold_labels_match_the_real_chunks_and_their_text(chunks, gold):
    assert validate_gold(gold, chunks) == []


def test_gold_set_has_answerable_and_unanswerable_questions(gold):
    answerable = [e for e in gold if e["relevant_chunk_ids"]]
    assert len(answerable) >= 40 and len(gold) - len(answerable) >= 8


def test_ranking_quality_does_not_regress(chunks, gold):
    answerable = [e for e in gold if e["relevant_chunk_ids"]]
    metrics = rank_metrics(BM25Retriever(chunks, min_score=RANKING_THRESHOLD), answerable)
    assert metrics["at_k"]["3"]["hit"] >= 0.85
    assert metrics["at_k"]["5"]["hit"] >= 0.88
    assert metrics["mrr"] >= 0.70


def test_configured_threshold_rejects_no_valid_question(chunks, gold):
    row = threshold_row(chunks, 0.3, gold)
    assert row["false_rejection_rate"] == 0.0
    assert row["hit_at_3"] >= 0.85
