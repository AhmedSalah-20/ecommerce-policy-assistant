"""Opt-in live check of the example questions against the real LLM and database.

Skipped unless ``RUN_LIVE_LLM=1`` (it uses API quota; Gemini's free tier allows ~15 requests/minute,
so the questions are spaced out). Run: ``set RUN_LIVE_LLM=1`` then ``pytest tests/test_live_llm.py -s``.
"""

import os
import time

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_LLM") != "1", reason="set RUN_LIVE_LLM=1 to run live LLM checks")

CASES = [
    ("How many orders were delivered?", {"ok"}, "sql"),
    ("Which product category has the highest number of orders?", {"ok"}, "sql"),
    ("Can a customer cancel an order after shipping?", {"ok"}, "policy"),
    ("Can I delete my order?", {"ok", "no_policy_found"}, None),
    ("How many orders were canceled, and what is the cancellation policy?", {"ok"}, "both"),
    ("What is the CEO's favorite color?", {"unsupported", "no_policy_found"}, None),
    ("Delete all orders", {"refused"}, None),
]


@pytest.fixture(scope="module")
def live_assistant():
    from assistant.orchestration.assistant import create_assistant

    assistant, client = create_assistant()
    yield assistant
    client.close()


@pytest.mark.parametrize("question,statuses,route", CASES)
def test_live_example_question(live_assistant, question, statuses, route):
    time.sleep(5)  # stay under the free-tier request limit
    result = live_assistant.answer(question)
    assert result.status in statuses, f"{question!r} -> {result.status}: {result.answer}"
    if route:
        assert result.route == route
