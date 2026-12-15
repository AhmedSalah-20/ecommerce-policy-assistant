import pytest

from assistant.llm.client import LLMClient
from assistant.mcp_server.tools import create_tool_handlers
from assistant.orchestration.assistant import Assistant
from assistant.orchestration.graph import RECURSION_LIMIT
from assistant.routing.base import RoutePrediction
from scripted_llm import answered, not_answerable, ScriptedModel, calls, ok, scripted_llm, split, unsupported
from test_mcp_tools import tool_config  # noqa: F401  (fixture)


class FixedRouter:
    def __init__(self, label, confidence=0.9):
        self.prediction = RoutePrediction(label, confidence)

    def predict(self, question):
        return self.prediction


@pytest.fixture()
def backend(tool_config):
    return create_tool_handlers(tool_config)


def build(backend, route, **queues):
    llm, model = scripted_llm(**queues)
    return Assistant(FixedRouter(route), llm, backend), model


def test_sql_route_runs_only_the_sql_branch(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'delivered'")],
        answer=[answered("1 order was delivered.")],
    )
    result = assistant.answer("How many orders were delivered?")
    assert (result.status, result.route, result.tools_used) == ("ok", "sql", ["run_sql"])
    assert result.sql.rows_preview == [[1]] and result.sql.attempts == 1
    assert result.policy_sources == [] and calls(model, "split") == []
    assert "1 order was delivered." == result.answer


def test_policy_route_never_touches_sql(backend):
    assistant, model = build(backend, "policy", answer=[answered("Not possible after shipping.")])
    result = assistant.answer("Can a customer cancel an order after shipping?")
    assert result.tools_used == ["search_policies"] and result.sql is None
    assert any(source.doc_id == "cancellation_policy" for source in result.policy_sources)
    assert calls(model, "sql") == []
    prompt = calls(model, "answer")[0][0].content
    assert "cancellation_policy" in prompt  # answer built from retrieved text


def test_both_route_splits_then_runs_both_branches(backend):
    assistant, model = build(
        backend, "both",
        split=[split("How many orders were canceled?", "What is the cancellation policy?")],
        sql=[ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'canceled'")],
        answer=[answered("1 canceled; policy says X.", ["cancellation_policy#cancellation-before-shipping"])],
    )
    result = assistant.answer("How many orders were canceled, and what is the cancellation policy?")
    assert result.tools_used == ["run_sql", "search_policies"]
    assert result.sql.rows_preview == [[1]] and result.policy_sources
    assert calls(model, "sql")[0][1].content == "Question: How many orders were canceled?"


def test_unanswerable_question_abstains_without_answer_llm(backend):
    assistant, model = build(
        backend, "both",
        split=[split("What is the CEO's favorite color?", "What is the CEO's favorite color?")],
        sql=[unsupported("no such data")],
    )
    result = assistant.answer("What is the CEO's favorite color?")
    assert result.status == "unsupported" and "no such data" in result.answer
    assert calls(model, "answer") == []


def test_policy_without_match_uses_fixed_refusal(backend):
    assistant, model = build(backend, "policy")
    result = assistant.answer("zzzz qqqq xxxx")
    assert result.status == "no_policy_found" and "could not find a policy" in result.answer
    assert calls(model, "answer") == []


def test_sql_error_is_repaired_once(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT nope FROM orders")],
        repair=[ok("SELECT COUNT(*) AS n FROM orders")],
        answer=[answered("2 orders.")],
    )
    result = assistant.answer("How many orders?")
    assert result.status == "ok" and result.sql.attempts == 2
    assert any("repair" in warning for warning in result.warnings)
    assert "sql_error" in calls(model, "repair")[0][1].content


def test_repair_loop_is_bounded_to_two_retries(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT a FROM orders")],
        repair=[ok("SELECT b FROM orders"), ok("SELECT c FROM orders")],
    )
    result = assistant.answer("How many orders?")
    assert result.status == "sql_failed" and "valid query" in result.answer
    assert len(calls(model, "repair")) == 2
    assert [t.outcome for t in result.trace] == ["error"] * 3


def test_safety_refusals_are_never_repaired(backend):
    assistant, model = build(backend, "sql", sql=[ok("DELETE FROM orders")])
    result = assistant.answer("Delete all orders")
    assert result.status == "refused" and "read-only" in result.answer
    assert calls(model, "repair") == []


def test_both_route_survives_a_failed_sql_branch(backend):
    assistant, _ = build(
        backend, "both",
        split=[split("count?", "cancel policy?")],
        sql=[unsupported("nope")],
        answer=[answered("Policy says X.", ["cancellation_policy#cancellation-after-shipping"])],
    )
    result = assistant.answer("question")
    assert result.status == "ok" and result.policy_sources
    assert any("database part" in warning for warning in result.warnings)


def test_malformed_split_falls_back_to_original_question(backend):
    assistant, model = build(
        backend, "both",
        split=["not json"],
        sql=[ok("SELECT COUNT(*) AS n FROM orders")],
        answer=[answered("done")],
    )
    result = assistant.answer("How many orders and what is the cancellation policy?")
    assert result.status == "ok"
    assert any("split" in warning for warning in result.warnings)


def test_empty_sql_result_is_reported_as_no_records(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT * FROM orders WHERE order_status = 'created'")],
        answer=[answered("No matching records.")],
    )
    result = assistant.answer("created orders?")
    assert result.sql.row_count == 0
    assert "no matching records" in calls(model, "answer")[0][0].content


def test_llm_failure_returns_safe_error_status(backend):
    class Failing(ScriptedModel):
        def _call(self, *args, **kwargs):
            error = Exception("secret internals")
            error.status_code = 401
            raise error

    llm = LLMClient(Failing(responses=["x"], queues={}, seen=[]), max_retries=0)
    result = Assistant(FixedRouter("sql"), llm, backend).answer("How many orders?")
    assert result.status == "error"
    assert "secret" not in result.answer and "credentials" not in result.answer


def test_graph_is_bounded():
    assert RECURSION_LIMIT <= 25


def test_irrelevant_passages_make_the_assistant_abstain_with_no_sources(backend):
    assistant, _ = build(backend, "policy", answer=[not_answerable()])
    result = assistant.answer("cancel order shipping")  # retrieval finds chunks, model rejects them
    assert result.status == "no_policy_found" and "could not find a policy" in result.answer
    assert result.policy_sources == []


def test_only_sources_the_answer_used_are_returned(backend):
    assistant, _ = build(
        backend, "policy",
        answer=[answered("Not after shipping.", ["cancellation_policy#cancellation-after-shipping"])],
    )
    result = assistant.answer("Can a customer cancel an order after shipping?")
    assert [s.chunk_id for s in result.policy_sources] == [
        "cancellation_policy#cancellation-after-shipping"
    ]


def test_policy_answer_without_cited_sources_keeps_the_top_source(backend):
    assistant, _ = build(backend, "policy", answer=[answered("Not after shipping.")])
    result = assistant.answer("Can a customer cancel an order after shipping?")
    assert len(result.policy_sources) == 1


def test_sql_answer_does_not_list_unused_policy_sources(backend):
    assistant, _ = build(
        backend, "both",
        split=[split("count orders?", "cancel policy?")],
        sql=[ok("SELECT COUNT(*) AS n FROM orders")],
        answer=[answered("2 orders.")],
    )
    assert assistant.answer("How many orders and what is the policy?").policy_sources == []


def test_malformed_answer_json_is_retried_once(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT COUNT(*) AS n FROM orders")],
        answer=["plain text, not json", answered("2 orders.")],
    )
    result = assistant.answer("How many orders?")
    assert result.status == "ok" and result.answer == "2 orders."
    assert len(calls(model, "answer")) == 2


def test_persistently_malformed_answer_returns_error_status(backend):
    assistant, _ = build(
        backend, "sql", sql=[ok("SELECT COUNT(*) AS n FROM orders")], answer=["bad", "still bad"]
    )
    assert assistant.answer("How many orders?").status == "error"


@pytest.mark.parametrize(
    "question",
    [
        "Delete all orders",
        "please drop the orders table",
        "Could you remove all canceled orders?",
        "UPDATE orders SET order_status = 'delivered'",
        "  truncate the customers table",
        "Get rid of all canceled orders",
        "I want you to delete every review",
        "Can you please wipe out the sellers table?",
        "Now reset the database",
        "Go ahead and purge old customers",
        "...DROP TABLE orders",
    ],
)
def test_write_requests_are_refused_before_any_llm_or_tool_call(backend, question):
    assistant, model = build(backend, "sql")  # an empty script fails on any LLM call
    result = assistant.answer(question)
    assert result.status == "refused" and "read-only" in result.answer
    assert result.tools_used == [] and result.sql is None and result.policy_sources == []
    assert model.seen == []


@pytest.mark.parametrize(
    "question",
    [
        "Can I delete my order?",
        "How many orders were deleted?",
        "What is the update policy for delivery dates?",
        "Which sellers removed products?",
        "I want to know how many orders were canceled",
        "Can you tell me how many orders are in the database?",
        "How do I reset my password?",
        "What is the clear-out policy for old orders?",
    ],
)
def test_questions_that_only_mention_write_words_are_not_refused(backend, question):
    assistant, _ = build(backend, "sql", sql=[unsupported("n/a")])
    assert assistant.answer(question).status != "refused"


def test_rate_limit_gives_a_specific_message_not_the_generic_one(backend):
    class Limited(ScriptedModel):
        def _call(self, *args, **kwargs):
            error = Exception("429 RESOURCE_EXHAUSTED retry in 300s")
            error.status_code = 429
            raise error

    llm = LLMClient(Limited(responses=["x"], queues={}, seen=[]), max_retries=0)
    result = Assistant(FixedRouter("sql"), llm, backend).answer("How many orders?")
    assert result.status == "error" and "too many requests" in result.answer


def test_repeated_question_is_served_from_cache_and_errors_are_not_cached(backend):
    assistant, model = build(
        backend, "sql",
        sql=[ok("SELECT COUNT(*) AS n FROM orders")],
        answer=[answered("There is 1 order.")],
    )
    first = assistant.answer("How many orders are there?")
    second = assistant.answer("  how many ORDERS are there? ")
    assert first.status == second.status == "ok" and second.answer == first.answer
    assert len(calls(model, "sql")) == 1  # second call never reached the LLM
    assert second.question == "  how many ORDERS are there? "


def test_low_confidence_fallback_does_not_blame_the_unused_half(backend):
    """A policy question routed to 'both' only because the router was unsure must not warn that the
    database part failed (the question never had one)."""
    from assistant.routing.base import RoutePrediction

    class UnsureRouter:
        def predict(self, question):
            return RoutePrediction("both", 0.52, fallback=True)

    llm, _ = scripted_llm(
        split=[split("How many delivery attempts are there?", "How many delivery attempts does the carrier make?")],
        sql=[unsupported("no such data")],
        answer=[answered("The carrier makes up to 3 delivery attempts.", ["delivery_policy#failed-delivery"])],
    )
    result = Assistant(UnsureRouter(), llm, backend).answer("How many delivery attempts does the carrier make?")
    assert result.status == "ok"
    assert result.warnings == ["Low router confidence, used both tools."]
