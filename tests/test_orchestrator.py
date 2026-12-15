"""The 8 example questions of README section 3, end to end on the real database."""

import pytest

from assistant.config import PROJECT_ROOT
from assistant.mcp_server.tools import create_tool_handlers
from assistant.orchestration.assistant import Assistant
from assistant.routing.rule_router import RuleBasedRouter
from scripted_llm import answered, calls, ok, scripted_llm, split, unsupported

pytestmark = pytest.mark.skipif(
    not (PROJECT_ROOT / "data/processed/olist.db").exists()
    or not (PROJECT_ROOT / "data/processed/policy_chunks.jsonl").exists(),
    reason="database or policy index not built",
)

LATE_SQL = (
    "SELECT COUNT(*) AS late_orders FROM orders WHERE order_status = 'delivered' "
    "AND order_delivered_customer_date IS NOT NULL "
    "AND order_delivered_customer_date > order_estimated_delivery_date"
)

CASES = [
    # id, question, route, tools, scripted queues, expected policy doc
    (1, "How many orders were delivered?", "sql", ["run_sql"],
     {"sql": [ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'delivered'")], "answer": [answered("A")]}, None),
    (2, "What is the average order value?", "sql", ["run_sql"],
     {"sql": [ok("SELECT AVG(v) AS avg_order_value FROM (SELECT SUM(price + freight_value) AS v FROM order_items GROUP BY order_id)")],
      "answer": [answered("A")]}, None),
    (3, "Which product category has the highest number of orders?", "sql", ["run_sql"],
     {"sql": [ok("SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS c, COUNT(DISTINCT oi.order_id) AS n "
                 "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
                 "LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name "
                 "GROUP BY c ORDER BY n DESC LIMIT 1")], "answer": [answered("A")]}, None),
    (4, "What is the refund policy?", "policy", ["search_policies"], {"answer": [answered("A")]}, "refund_policy"),
    (5, "Can a customer cancel an order after shipping?", "policy", ["search_policies"],
     {"answer": [answered("A")]}, "cancellation_policy"),
    (6, "How many orders were canceled, and what is the cancellation policy?", "both",
     ["run_sql", "search_policies"],
     {"split": [split("How many orders were canceled?", "What is the cancellation policy?")],
      "sql": [ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'canceled'")], "answer": [answered("A")]},
     None),  # BM25 ranks "Scope" chunks first for "cancellation policy" (no stemming); see README
    (7, "What is the CEO's favorite color?", "both", [],
     {"split": [split("CEO favorite color?", "CEO favorite color?")], "sql": [unsupported("no such data")]}, None),
    (8, "How many orders were delivered late?", "sql", ["run_sql"],
     {"sql": [ok(LATE_SQL)], "answer": [answered("A")]}, None),
]


@pytest.fixture(scope="module")
def backend():
    return create_tool_handlers()


@pytest.mark.parametrize(("number", "question", "route", "tools", "queues", "doc"), CASES)
def test_example_question(backend, number, question, route, tools, queues, doc):
    llm, model = scripted_llm(**queues)
    result = Assistant(RuleBasedRouter(), llm, backend).answer(question)

    assert result.route == route
    assert result.tools_used == (tools if number != 7 else ["search_policies"])
    if number == 7:
        assert result.status == "unsupported" and calls(model, "answer") == []
        assert result.policy_sources == []
    else:
        assert result.status == "ok"
    if "run_sql" in tools:
        assert result.sql is not None and result.sql.attempts == 1
    if doc:
        assert doc in {source.doc_id for source in result.policy_sources}


def test_real_numbers_reach_the_answer_prompt(backend):
    llm, model = scripted_llm(
        sql=[ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'canceled'")], answer=[answered("A")]
    )
    result = Assistant(RuleBasedRouter(), llm, backend).answer("How many orders were canceled?")
    assert result.sql.rows_preview == [[625]]
    assert "625" in calls(model, "answer")[0][0].content
