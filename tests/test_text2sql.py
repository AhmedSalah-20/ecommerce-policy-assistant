import pytest

from assistant.config import PROJECT_ROOT
from assistant.mcp_server.tools import create_tool_handlers
from assistant.text2sql.generator import (
    FEW_SHOT_EXAMPLES,
    SQLGenerator,
    build_schema_text,
    format_examples,
)
from scripted_llm import calls, ok, scripted_llm, unsupported

needs_db = pytest.mark.skipif(
    not (PROJECT_ROOT / "data/processed/olist.db").exists(), reason="olist.db not built"
)


@pytest.fixture(scope="module")
def handlers():
    return create_tool_handlers()


@needs_db
def test_schema_text_lists_tables_values_joins_and_conventions(handlers):
    text = build_schema_text(handlers)
    for table in ("orders", "order_items", "customers", "category_translation"):
        assert f"TABLE {table}" in text
    assert "allowed values: delivered, shipped, canceled" in text
    assert "join: order_id -> orders.order_id" in text
    assert "customer_unique_id" in text and "CONVENTIONS:" in text and "PITFALLS:" in text


@needs_db
def test_every_few_shot_example_runs_on_the_real_database(handlers):
    for question, sql in FEW_SHOT_EXAMPLES:
        result = handlers.run_sql(sql)
        assert "error" not in result, question
        assert result["row_count"] >= 1, question


@needs_db
def test_few_shot_gold_values(handlers):
    by_question = dict(FEW_SHOT_EXAMPLES)
    assert handlers.run_sql(by_question["How many orders were delivered?"])["rows"] == [[96478]]
    assert handlers.run_sql(by_question["How many customers are there?"])["rows"] == [[96096]]


def test_generator_passes_schema_examples_and_question_to_the_llm():
    llm, model = scripted_llm(sql=[ok("SELECT 1")], repair=[unsupported("cannot")])
    generator = SQLGenerator(llm, "SCHEMA-TEXT")
    assert generator.generate("How many?").sql == "SELECT 1"
    system, human = calls(model, "sql")[0]
    assert "SCHEMA-TEXT" in system.content and format_examples() in system.content
    assert human.content == "Question: How many?"
    repaired = generator.repair("How many?", "SELECT x", "sql_error: no such column")
    assert repaired.status == "unsupported"
    assert "SELECT x" in calls(model, "repair")[0][1].content
