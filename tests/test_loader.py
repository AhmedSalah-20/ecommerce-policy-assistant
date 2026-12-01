"""Tests for the policy loader (README sections 7.2, 7.3 and the authoring rules of 7.1)."""

import re

import pytest

from assistant.retrieval.loader import (
    DEFAULT_POLICIES_DIR,
    PolicyLoadError,
    load_policies,
    load_policy_file,
    parse_policy_text,
)

VALID = """---
doc_id: cancellation_policy
title: Order Cancellation Policy
version: 1.10
last_updated: 2026-01-01
language: en
---

# Order Cancellation Policy

This document is fictional, for academic use.

## Scope

Applies to all orders.

## Cancellation after shipping

Not possible once the status is `shipped`.

### Return process

Use the return process instead.
"""


def test_parse_valid_document():
    doc = parse_policy_text(VALID)
    assert doc.doc_id == "cancellation_policy"
    assert doc.title == "Order Cancellation Policy"
    assert doc.version == "1.10"  # stays a string (no float conversion)
    assert doc.last_updated == "2026-01-01"
    assert doc.language == "en"
    assert [s.heading for s in doc.sections] == ["Scope", "Cancellation after shipping"]
    assert "fictional" in doc.preamble
    assert doc.word_count > 10


def test_subheading_stays_inside_its_section():
    doc = parse_policy_text(VALID)
    assert "### Return process" in doc.sections[1].text
    assert "Use the return process instead." in doc.sections[1].text


def test_windows_newlines_and_bom_are_handled():
    doc = parse_policy_text("\ufeff" + VALID.replace("\n", "\r\n"))
    assert doc.doc_id == "cancellation_policy"
    assert len(doc.sections) == 2


def test_heading_inside_code_block_is_not_a_section():
    text = VALID + "\n```\n## Not a heading\n```\n"
    doc = parse_policy_text(text)
    assert [s.heading for s in doc.sections] == ["Scope", "Cancellation after shipping"]


@pytest.mark.parametrize("field", ["doc_id", "title", "version", "last_updated", "language"])
def test_missing_front_matter_field_is_rejected(field):
    text = "\n".join(line for line in VALID.split("\n") if not line.startswith(field + ":"))
    with pytest.raises(PolicyLoadError, match=field):
        parse_policy_text(text)


def test_empty_front_matter_value_is_rejected():
    with pytest.raises(PolicyLoadError, match="title"):
        parse_policy_text(VALID.replace("title: Order Cancellation Policy", "title:"))


def test_no_front_matter_is_rejected():
    with pytest.raises(PolicyLoadError):
        parse_policy_text("# Title\n\n## Scope\n\ntext")


def test_unclosed_front_matter_is_rejected():
    with pytest.raises(PolicyLoadError, match="not closed"):
        parse_policy_text("---\ndoc_id: x\ntitle: T\n\n## Scope\n\ntext")


def test_numbered_heading_is_rejected():
    with pytest.raises(PolicyLoadError, match="numbered"):
        parse_policy_text(VALID.replace("## Scope", "## 1. Scope"))


def test_duplicate_heading_is_rejected():
    with pytest.raises(PolicyLoadError, match="duplicate"):
        parse_policy_text(VALID + "\n## scope\n\nanother text\n")


def test_empty_section_is_rejected():
    with pytest.raises(PolicyLoadError, match="empty"):
        parse_policy_text(VALID + "\n## Exceptions\n")


def test_no_section_is_rejected():
    head = VALID.split("# Order Cancellation Policy")[0]
    with pytest.raises(PolicyLoadError, match="section"):
        parse_policy_text(head + "# Title only\n\ntext")


def test_invalid_doc_id_is_rejected():
    with pytest.raises(PolicyLoadError, match="doc_id"):
        parse_policy_text(VALID.replace("doc_id: cancellation_policy", "doc_id: Bad Id!"))


def test_doc_id_must_match_file_name(tmp_path):
    (tmp_path / "other_name.md").write_text(VALID, encoding="utf-8")
    with pytest.raises(PolicyLoadError, match="file name"):
        load_policy_file(tmp_path / "other_name.md")


def test_load_policies_reads_all_files_sorted(tmp_path):
    (tmp_path / "cancellation_policy.md").write_text(VALID, encoding="utf-8")
    second = VALID.replace("cancellation_policy", "a_policy").replace("Order Cancellation Policy", "A Policy")
    (tmp_path / "a_policy.md").write_text(second, encoding="utf-8")
    docs = load_policies(tmp_path)
    assert [d.doc_id for d in docs] == ["a_policy", "cancellation_policy"]


def test_missing_or_empty_folder_is_rejected(tmp_path):
    with pytest.raises(PolicyLoadError):
        load_policies(tmp_path / "nope")
    with pytest.raises(PolicyLoadError):
        load_policies(tmp_path)


# --- Checks on the 6 real policy documents (README section 7.7) ----------------------

EXPECTED_DOC_IDS = {
    "cancellation_policy",
    "customer_support_policy",
    "delivery_policy",
    "payment_policy",
    "refund_policy",
    "return_policy",
}

needs_policies = pytest.mark.skipif(not DEFAULT_POLICIES_DIR.is_dir(), reason="data/policies missing")


@needs_policies
def test_real_policies_load():
    docs = load_policies()
    assert {d.doc_id for d in docs} == EXPECTED_DOC_IDS


@needs_policies
def test_real_policies_respect_authoring_rules():
    for doc in load_policies():
        assert 400 <= doc.word_count <= 900, f"{doc.doc_id}: {doc.word_count} words"
        assert len(doc.sections) >= 4, f"{doc.doc_id}: only {len(doc.sections)} sections"
        full_text = doc.preamble + " " + " ".join(s.text for s in doc.sections)
        assert re.search(r"fiction", full_text, re.IGNORECASE), f"{doc.doc_id}: no 'fictional' line"


@needs_policies
def test_real_cancellation_policy_has_the_key_section():
    doc = next(d for d in load_policies() if d.doc_id == "cancellation_policy")
    headings = [s.heading.lower() for s in doc.sections]
    assert "cancellation after shipping" in headings