import pytest

from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import parse_policy_text


def _document(section_text: str):
    return parse_policy_text(
        f"""---
doc_id: sample_policy
title: Sample Policy
version: 1.0
last_updated: 2026-01-01
language: en
---

# Sample Policy

## Return window

{section_text}
""",
        source="sample_policy.md",
    )


def test_chunk_ids_and_context_are_stable():
    document = _document("Customers may request a return within seven days.")

    first = chunk_policies([document])
    second = chunk_policies([document])

    assert first == second
    assert first[0].chunk_id == "sample_policy#return-window"
    assert first[0].section_heading == "Return window"
    assert first[0].text.startswith("Sample Policy — Return window\n\n")
    assert first[0].source_path == "sample_policy.md"


def test_long_sections_split_with_stable_suffixes_and_sentence_overlap():
    section = (
        "First sentence has four words. Second sentence has four words. "
        "Third sentence has four words. Fourth sentence has four words."
    )
    chunks = chunk_policies([_document(section)], max_words=10)

    assert [chunk.chunk_id for chunk in chunks] == [
        "sample_policy#return-window",
        "sample_policy#return-window-2",
    ]
    assert "Second sentence has four words." in chunks[0].text
    assert "Second sentence has four words." in chunks[1].text
    assert "Third sentence has four words." in chunks[1].text
    assert "Fourth sentence has four words." in chunks[1].text


def test_chunker_rejects_non_positive_word_limit():
    document = _document("A small policy section.")

    with pytest.raises(ValueError, match="at least 1"):
        chunk_policies([document], max_words=0)
