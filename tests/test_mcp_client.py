import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from assistant.mcp_client.client import MCPToolClient, MCPToolError
from assistant.mcp_server.server import create_server
from test_mcp_tools import tool_config  # noqa: F401  (fixture)


@pytest.fixture()
def client(tool_config):
    mcp_client = MCPToolClient(
        lambda: create_connected_server_and_client_session(create_server(tool_config)),
        timeout_s=20,
    )
    with mcp_client:
        yield mcp_client


def test_lists_exactly_the_three_tools(client):
    assert client.list_tool_names() == ["explain_schema", "run_sql", "search_policies"]


def test_calls_all_three_tools_synchronously(client):
    assert client.run_sql("SELECT COUNT(*) AS n FROM orders")["rows"] == [[2]]
    assert client.search_policies("cancel after shipping")["no_relevant_policy"] is False
    assert client.explain_schema("orders")["table"]["name"] == "orders"


def test_expected_sql_failures_come_back_as_error_dicts(client):
    refused = client.run_sql("DELETE FROM orders")
    assert refused["error"]["type"] == "validation_error"
    bad_column = client.run_sql("SELECT nope FROM orders")
    assert bad_column["error"]["type"] == "sql_error"


def test_argument_errors_raise_mcp_tool_error(client):
    with pytest.raises(MCPToolError) as info:
        client.search_policies("refund", top_k=99)
    assert info.value.detail["error"]["type"] == "validation_error"


def test_calling_before_start_fails_cleanly():
    with pytest.raises(MCPToolError):
        MCPToolClient(lambda: None).run_sql("SELECT 1")


def test_start_failure_is_reported_and_close_is_safe():
    class Broken:
        async def __aenter__(self):
            raise RuntimeError("boom")

        async def __aexit__(self, *args):
            return None

    broken = MCPToolClient(lambda: Broken(), timeout_s=5)
    with pytest.raises(MCPToolError, match="boom"):
        broken.start()
    broken.close()


def test_real_stdio_subprocess_round_trip():
    from assistant.config import PROJECT_ROOT

    if not (PROJECT_ROOT / "data/processed/olist.db").exists() or not (
        PROJECT_ROOT / "data/processed/policy_chunks.jsonl"
    ).exists():
        pytest.skip("database or policy index not built")
    with MCPToolClient(timeout_s=60) as stdio_client:
        result = stdio_client.run_sql(
            "SELECT COUNT(*) AS n FROM orders WHERE order_status = 'delivered'"
        )
    assert result["rows"] == [[96478]]
