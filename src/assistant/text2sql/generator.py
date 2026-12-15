"""Text-to-SQL: schema prompt assembly, generation, and repair (bounded by the caller)."""

from __future__ import annotations

from typing import Any

from assistant.langchain.prompts import (
    SQL_GENERATION_PROMPT,
    SQL_REPAIR_PROMPT,
    SQLGeneration,
    sql_parser,
)
from assistant.langchain.tools import ToolBackend
from assistant.llm.client import LLMClient

# Verified against the real database in tests/test_text2sql.py.
FEW_SHOT_EXAMPLES: tuple[tuple[str, str], ...] = (
    (
        "How many orders were delivered?",
        "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'",
    ),
    (
        "How many customers are there?",
        "SELECT COUNT(DISTINCT customer_unique_id) AS customers FROM customers",
    ),
    (
        "Which 5 product categories have the most orders?",
        "SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') "
        "AS category, COUNT(DISTINCT oi.order_id) AS orders "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name "
        "GROUP BY category ORDER BY orders DESC LIMIT 5",
    ),
    (
        "What is the average order value?",
        "SELECT AVG(order_value) AS average_order_value FROM "
        "(SELECT order_id, SUM(price + freight_value) AS order_value FROM order_items GROUP BY order_id)",
    ),
    (
        "How many orders were placed in 2017 per month?",
        "SELECT strftime('%Y-%m', order_purchase_timestamp) AS month, COUNT(*) AS orders "
        "FROM orders WHERE strftime('%Y', order_purchase_timestamp) = '2017' "
        "GROUP BY month ORDER BY month",
    ),
    (
        "What is the average delivery time in days?",
        "SELECT AVG(julianday(order_delivered_customer_date) - julianday(order_purchase_timestamp)) "
        "AS avg_delivery_days FROM orders "
        "WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL",
    ),
)


def format_examples(examples: tuple[tuple[str, str], ...] = FEW_SHOT_EXAMPLES) -> str:
    return "\n".join(f"Q: {question}\nSQL: {sql}" for question, sql in examples)


def build_schema_text(backend: ToolBackend) -> str:
    """Compact schema context from ``explain_schema`` (names, types, allowed values, joins)."""
    overview = backend.explain_schema()
    lines: list[str] = []
    for table in overview["tables"]:
        detail = backend.explain_schema(table["name"])["table"]
        lines.append(f"TABLE {detail['name']}: {detail.get('description', '')}")
        for column in detail["columns"]:
            allowed = column.get("allowed_values")
            suffix = f" allowed values: {', '.join(map(str, allowed))}" if allowed else ""
            key = " (PK)" if column.get("primary_key_position") else ""
            lines.append(f"  - {column['name']} {column['type']}{key}{suffix}")
        for fk in table.get("foreign_keys", []):
            lines.append(
                f"  join: {','.join(fk['from_columns'])} -> "
                f"{fk['to_table']}.{','.join(fk['to_columns'])}"
            )
    lines.append("CONVENTIONS:")
    lines += [f"- {item['name']}: {item['description']}" for item in overview.get("conventions", [])]
    lines.append("PITFALLS:")
    lines += [f"- {item['name']}: {item['description']}" for item in overview.get("pitfalls", [])]
    return "\n".join(lines)


class SQLGenerator:
    """Generates and repairs SQL with an LLM; never executes anything itself."""

    def __init__(self, llm: LLMClient, schema_text: str, examples: str | None = None) -> None:
        self._llm = llm
        self._schema = schema_text
        self._examples = examples if examples is not None else format_examples()

    def generate(self, question: str) -> SQLGeneration:
        variables: dict[str, Any] = {
            "schema": self._schema,
            "examples": self._examples,
            "question": question,
        }
        return self._llm.generate_structured(SQL_GENERATION_PROMPT, variables, sql_parser())

    def repair(self, question: str, failed_sql: str, error: str) -> SQLGeneration:
        variables: dict[str, Any] = {
            "schema": self._schema,
            "question": question,
            "failed_sql": failed_sql,
            "error": error,
        }
        return self._llm.generate_structured(SQL_REPAIR_PROMPT, variables, sql_parser())
