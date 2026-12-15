import json

import pytest

from assistant.retrieval.bm25_retriever import BM25Retriever, stem, tokenize
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import DEFAULT_POLICIES_DIR, load_policies


@pytest.fixture(scope="module")
def retriever():
    chunks = chunk_policies(load_policies())
    return BM25Retriever(chunks, min_score=1.0)


def test_bm25_retrieves_relevant_policy_sections(retriever):
    examples = [
        ("Can I cancel an order after it has shipped?", "cancellation_policy#cancellation-after-shipping"),
        ("When does an unpaid boleto expire?", "payment_policy#boleto"),
        ("How many days do I have to return an item after delivery?", "return_policy#return-window"),
        ("How long does delivery usually take?", "delivery_policy#estimated-delivery-date"),
        ("What are the accepted payment methods?", "payment_policy#accepted-payment-methods"),
        ("How do I report an order marked delivered that I never received?", "delivery_policy#delivered-but-not-received"),
        ("Who pays return shipping for a change of mind?", "return_policy#return-shipping-cost"),
        ("How long does a supervisor have to give a final answer?", "customer_support_policy#escalation"),
        ("What is the refund method for a credit card?", "refund_policy#refund-method"),
        ("What happens if the seller does not supply an item?", "cancellation_policy#seller-initiated-cancellation"),
    ]
    hits = 0

    for query, expected_chunk_id in examples:
        response = retriever.search(query, top_k=3)
        assert not response.no_relevant_policy, query
        if expected_chunk_id in {result.chunk_id for result in response.results}:
            hits += 1

    assert hits >= 8


def test_off_topic_query_returns_no_relevant_policy(retriever):
    response = retriever.search("What is the CEO's favorite color?")

    assert response.results == ()
    assert response.no_relevant_policy is True


def test_search_can_filter_by_document(retriever):
    response = retriever.search("refund timing", doc_id="return_policy")

    assert response.results
    assert all(result.doc_id == "return_policy" for result in response.results)


@pytest.mark.parametrize("query, top_k", [("", 3), ("refund", 0), ("refund", 11), ("refund", True)])
def test_search_rejects_invalid_query_or_top_k(retriever, query, top_k):
    with pytest.raises(ValueError):
        retriever.search(query, top_k=top_k)


def test_jsonl_index_round_trip(tmp_path):
    chunks = chunk_policies(load_policies())
    index_path = tmp_path / "policy_chunks.jsonl"
    index_path.write_text(
        "".join(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n" for chunk in chunks),
        encoding="utf-8",
    )

    loaded = BM25Retriever.from_jsonl(index_path)
    response = loaded.search("cancel after shipping")

    assert response.results[0].chunk_id == "cancellation_policy#cancellation-after-shipping"
    assert DEFAULT_POLICIES_DIR.is_dir()


def test_jsonl_loader_reports_malformed_records(tmp_path):
    index_path = tmp_path / "broken.jsonl"
    index_path.write_text('{"chunk_id":"incomplete"}\n', encoding="utf-8")

    with pytest.raises(ValueError, match=r"broken.jsonl:1"):
        BM25Retriever.from_jsonl(index_path)


def test_jsonl_loader_reports_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        BM25Retriever.from_jsonl(tmp_path / "missing.jsonl")


@pytest.mark.parametrize(
    ("question", "doc_id"),
    [
        ("What is the cancellation policy?", "cancellation_policy"),
        ("What is the refund policy?", "refund_policy"),
        ("What is the return policy?", "return_policy"),
        ("What is the delivery policy?", "delivery_policy"),
        ("What is the payment policy?", "payment_policy"),
    ],
)
def test_document_name_queries_are_not_dominated_by_the_word_policy(question, doc_id):
    low_threshold = BM25Retriever(chunk_policies(load_policies()), min_score=0.3)
    top_docs = {result.doc_id for result in low_threshold.search(question, top_k=3).results}
    assert doc_id in top_docs


def test_query_made_only_of_generic_words_still_searches(retriever):
    assert retriever.search("policy").results


@pytest.mark.parametrize(
    ("variants", "stem_form"),
    [
        (("return", "returns", "returned"), "return"),
        (("damage", "damaged"), "damag"),
        (("item", "items"), "item"),
        (("refund", "refunded", "refunds"), "refund"),
        (("change", "changed"), "chang"),
    ],
)
def test_word_forms_share_one_index_term(variants, stem_form):
    assert {tokenize(word)[0] for word in variants} == {stem_form}


def test_stem_leaves_short_words_numbers_and_double_s_alone():
    assert [stem(word) for word in ("is", "day", "30", "business", "address")] == [
        "is", "day", "30", "business", "address",
    ]
