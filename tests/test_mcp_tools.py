import asyncio
import json
import sqlite3
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from assistant.database.schema_catalog import DEFAULT_SCHEMA_CATALOG
from assistant.mcp_server.server import create_server
from assistant.mcp_server.tools import create_tool_handlers
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import DEFAULT_POLICIES_DIR, load_policies

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = PROJECT_ROOT / "data_prep" / "schema.sql"


@pytest.fixture()
def tool_config(tmp_path):
    database_path = tmp_path / "test.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO customers (customer_id, customer_unique_id) VALUES (?, ?)",
            ("customer-1", "person-1"),
        )
        connection.executemany(
            "INSERT INTO orders (order_id, customer_id, order_status) VALUES (?, ?, ?)",
            [
                ("order-1", "customer-1", "delivered"),
                ("order-2", "customer-1", "canceled"),
            ],
        )

    chunks_path = tmp_path / "policy_chunks.jsonl"
    chunks = chunk_policies(load_policies(DEFAULT_POLICIES_DIR))
    chunks_path.write_text(
        "".join(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n" for chunk in chunks),
        encoding="utf-8",
    )
    return {
        "database": {
            "path": str(database_path),
            "schema_catalog": str(DEFAULT_SCHEMA_CATALOG),
            "max_rows": 1,
            "max_rows_cap": 2,
            "timeout_seconds": 2,
        },
        "policy": {
            "chunks_path": str(chunks_path),
            "top_k": 3,
            "top_k_cap": 10,
            "min_score": 0.3,
        },
    }


def _tool_result_data(result):
    if result.structuredContent is not None:
        return result.structuredContent
    for item in result.content:
        if item.type == "text":
            return json.loads(item.text)
    raise AssertionError("MCP tool returned no structured or JSON text content.")


def test_direct_tool_handlers_delegate_to_core_modules(tool_config):
    handlers = create_tool_handlers(tool_config)

    sql_result = handlers.run_sql("SELECT COUNT(*) AS order_count FROM orders")
    policy_result = handlers.search_policies("cancel after shipping")
    schema_result = handlers.explain_schema("orders")

    assert sql_result["rows"] == [[2]]
    assert sql_result["row_count"] == 1
    assert policy_result["no_relevant_policy"] is False
    assert policy_result["results"]
    assert schema_result["table"]["name"] == "orders"
    assert schema_result["table"]["columns"]


def test_direct_handlers_enforce_configured_input_caps(tool_config):
    handlers = create_tool_handlers(tool_config)

    with pytest.raises(ValueError, match="max_rows"):
        handlers.run_sql("SELECT order_id FROM orders", max_rows=3)
    with pytest.raises(ValueError, match="top_k"):
        handlers.search_policies("refund", top_k=11)


def test_direct_sql_handler_returns_structured_validation_error(tool_config):
    handlers = create_tool_handlers(tool_config)

    result = handlers.run_sql("DELETE FROM orders")

    assert result["error"]["type"] == "validation_error"
    assert result["error"]["message"]
    assert result["error"]["hint"]


def test_server_lists_and_calls_exactly_three_tools(tool_config):
    async def exercise_mcp_session():
        server = create_server(tool_config)
        async with create_connected_server_and_client_session(server) as session:
            listed = await session.list_tools()
            assert {tool.name for tool in listed.tools} == {
                "run_sql",
                "search_policies",
                "explain_schema",
            }

            sql_result = await session.call_tool(
                "run_sql",
                {"query": "SELECT COUNT(*) AS order_count FROM orders"},
            )
            policy_result = await session.call_tool(
                "search_policies",
                {"query": "cancel after shipping", "top_k": 3},
            )
            schema_result = await session.call_tool(
                "explain_schema",
                {"table_name": "orders"},
            )

            assert not sql_result.isError
            assert _tool_result_data(sql_result)["rows"] == [[2]]
            assert not policy_result.isError
            assert _tool_result_data(policy_result)["no_relevant_policy"] is False
            assert not schema_result.isError
            assert _tool_result_data(schema_result)["table"]["name"] == "orders"

    asyncio.run(exercise_mcp_session())


def test_mcp_tool_errors_set_error_flag_with_structured_detail(tool_config):
    async def exercise_mcp_error():
        server = create_server(tool_config)
        async with create_connected_server_and_client_session(server) as session:
            result = await session.call_tool(
                "run_sql",
                {"query": "DELETE FROM orders"},
            )

            assert result.isError
            error_text = "\n".join(
                item.text for item in result.content if item.type == "text"
            )
            assert '"type": "validation_error"' in error_text
            assert '"hint":' in error_text

    asyncio.run(exercise_mcp_error())


def test_server_fails_fast_if_policy_index_is_missing(tool_config, tmp_path):
    tool_config["policy"]["chunks_path"] = str(tmp_path / "missing.jsonl")

    with pytest.raises(FileNotFoundError, match="Build it with"):
        create_server(tool_config)


def test_server_rejects_configuration_with_default_above_cap(tool_config):
    tool_config["database"]["max_rows"] = 3

    with pytest.raises(ValueError, match="database.max_rows"):
        create_tool_handlers(tool_config)
