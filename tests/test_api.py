import pytest
from fastapi.testclient import TestClient

from assistant.api.main import create_app
from assistant.api.runtime import Runtime, build_runtime
from assistant.config import PROJECT_ROOT
from assistant.mcp_server.tools import create_tool_handlers
from assistant.orchestration.assistant import Assistant
from assistant.routing.base import RoutePrediction
from scripted_llm import answered, not_answerable, ok, scripted_llm, split, unsupported
from test_mcp_tools import tool_config  # noqa: F401  (fixture)


class FixedRouter:
    def __init__(self, label):
        self.label = label

    def predict(self, question):
        return RoutePrediction(self.label, 0.9)


def make_runtime(tool_config, route, **queues):
    backend = create_tool_handlers(tool_config)
    llm, _ = scripted_llm(**queues)
    closed = []
    runtime = Runtime(
        assistant=Assistant(FixedRouter(route), llm, backend),
        backend=backend,
        llm_status="configured",
        close=lambda: closed.append(True),
    )
    runtime.closed = closed
    return runtime


def client_for(runtime):
    return TestClient(create_app(lambda: runtime), raise_server_exceptions=False)


# ------------------------------------------------------------------ /chat


def test_chat_sql_returns_documented_json(tool_config):
    runtime = make_runtime(
        tool_config, "sql",
        sql=[ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'delivered'")],
        answer=[answered("1 order was delivered.")],
    )
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "  How many orders were delivered? "})
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ok" and body["answer"] == "1 order was delivered."
    assert body["route"] == {"label": "sql", "confidence": 0.9, "router": "rule_based"}
    assert body["tools_used"] == ["run_sql"]
    assert body["sql"]["rows_preview"] == [[1]] and body["sql"]["attempts"] == 1
    assert body["policy_sources"] == [] and body["warnings"] == []
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert body["trace"] is None and body["latency_ms"] >= 0


def test_chat_policy_includes_sources_and_sql_is_null(tool_config):
    runtime = make_runtime(
        tool_config, "policy",
        answer=[answered("Not after shipping.", ["cancellation_policy#cancellation-after-shipping"])],
    )
    with client_for(runtime) as client:
        body = client.post("/chat", json={"question": "Can I cancel after shipping?"}).json()
    assert body["sql"] is None and body["tools_used"] == ["search_policies"]
    assert body["policy_sources"][0]["chunk_id"] == "cancellation_policy#cancellation-after-shipping"
    assert set(body["policy_sources"][0]) == {
        "chunk_id", "doc_id", "title", "section", "score", "snippet",
    }


def test_chat_both_and_debug_trace(tool_config):
    runtime = make_runtime(
        tool_config, "both",
        split=[split("How many canceled?", "Cancellation after shipping?")],
        sql=[ok("SELECT COUNT(*) AS n FROM orders WHERE order_status = 'canceled'")],
        answer=[answered("1 canceled.", ["cancellation_policy#cancellation-after-shipping"])],
    )
    with client_for(runtime) as client:
        body = client.post("/chat", json={"question": "q?", "debug": True}).json()
    assert body["tools_used"] == ["run_sql", "search_policies"]
    assert [item["tool"] for item in body["trace"]] == ["run_sql", "search_policies"]


def test_unanswerable_question_is_http_200_with_status(tool_config):
    runtime = make_runtime(tool_config, "sql", sql=[unsupported("no such data")])
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "CEO favorite color?"})
    assert response.status_code == 200
    assert response.json()["status"] == "unsupported"
    runtime = make_runtime(tool_config, "policy", answer=[not_answerable()])
    with client_for(runtime) as client:
        body = client.post("/chat", json={"question": "cancel order shipping"}).json()
    assert body["status"] == "no_policy_found" and body["policy_sources"] == []


def test_write_request_is_http_200_with_refused_status(tool_config):
    runtime = make_runtime(tool_config, "sql")
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "Delete all orders"})
    body = response.json()
    assert response.status_code == 200 and body["status"] == "refused"
    assert body["tools_used"] == [] and body["sql"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 501},
        {"question": "bad\x00char"},
        {"question": "line\nbreak"},
        {"question": 123},
        {"question": "ok", "debug": "maybe"},
        {"question": "ok", "extra": 1},
    ],
)
def test_invalid_input_returns_422(tool_config, payload):
    with client_for(make_runtime(tool_config, "sql")) as client:
        response = client.post("/chat", json=payload)
    assert response.status_code == 422


def test_boundary_length_is_accepted(tool_config):
    runtime = make_runtime(tool_config, "sql", sql=[unsupported("n/a")])
    with client_for(runtime) as client:
        assert client.post("/chat", json={"question": "x" * 500}).status_code == 200


def test_not_json_body_returns_422(tool_config):
    with client_for(make_runtime(tool_config, "sql")) as client:
        assert client.post("/chat", content="nope").status_code == 422


def test_chat_without_assistant_returns_structured_503(tool_config):
    runtime = Runtime(assistant=None, backend=None, startup_errors={"llm": "No API key sk-secret"})
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "hello"})
    body = response.json()
    assert response.status_code == 503
    assert body["status"] == "error" and body["request_id"] == response.headers["X-Request-ID"]
    assert "secret" not in response.text


def test_llm_failure_returns_503_without_internals(tool_config):
    class Boom:
        def answer(self, question):
            from assistant.orchestration.models import AssistantResult

            return AssistantResult(question, "error", "The assistant could not complete the request.", "sql", 0.9)

    runtime = Runtime(assistant=Boom(), backend=None, llm_status="configured")
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "hello"})
    assert response.status_code == 503 and response.json()["status"] == "error"


def test_unexpected_exception_returns_500_without_stack_trace(tool_config):
    class Crash:
        def answer(self, question):
            raise RuntimeError("secret internal detail /home/user/app.py")

    runtime = Runtime(assistant=Crash(), backend=None, llm_status="configured")
    with client_for(runtime) as client:
        response = client.post("/chat", json={"question": "hello"})
    body = response.json()
    assert response.status_code == 500 and body["status"] == "error"
    assert "secret" not in response.text and "Traceback" not in response.text
    assert body["request_id"] == response.headers["X-Request-ID"]


# ------------------------------------------------------------------ other endpoints


def test_health_ok_and_degraded(tool_config):
    with client_for(make_runtime(tool_config, "sql")) as client:
        body = client.get("/health").json()
    assert body == {
        "status": "ok", "database": "ok", "policy_index": "ok",
        "mcp_server": "ok", "llm": "configured", "router": "rule_based",
    }
    with client_for(Runtime(assistant=None, backend=None)) as client:
        body = client.get("/health").json()
    assert body["status"] == "degraded" and body["mcp_server"] == "unavailable"
    assert body["llm"] == "not_configured"


def test_schema_endpoint(tool_config):
    with client_for(make_runtime(tool_config, "sql")) as client:
        body = client.get("/schema").json()
    assert {table["name"] for table in body["tables"]} >= {"orders", "customers"}
    with client_for(Runtime(assistant=None, backend=None)) as client:
        assert client.get("/schema").status_code == 503


def test_policies_endpoint_lists_the_six_documents(tool_config):
    with client_for(make_runtime(tool_config, "sql")) as client:
        body = client.get("/policies").json()
    assert len(body) == 6 and {"doc_id", "title", "version", "sections"} == set(body[0])


def test_runtime_is_closed_on_shutdown(tool_config):
    runtime = make_runtime(tool_config, "sql")
    with client_for(runtime):
        assert runtime.closed == []
    assert runtime.closed == [True]


def test_every_response_has_a_distinct_request_id(tool_config):
    with client_for(make_runtime(tool_config, "sql")) as client:
        ids = {client.get("/health").headers["X-Request-ID"] for _ in range(3)}
    assert len(ids) == 3


def test_build_runtime_survives_missing_llm_configuration():
    if not (PROJECT_ROOT / "data/processed/olist.db").exists():
        pytest.skip("olist.db not built")
    runtime = build_runtime({"llm": {"provider": ""}})
    try:
        assert runtime.assistant is None and runtime.llm_status == "not_configured"
        assert "llm" in runtime.startup_errors
        assert runtime.backend is not None
        with client_for(runtime) as client:
            assert client.get("/health").json()["mcp_server"] == "ok"
    finally:
        runtime.close()


def test_concurrent_chat_requests_each_get_their_own_answer(tool_config):
    """Several simultaneous /chat calls must not mix up answers or crash the shared runtime."""
    from concurrent.futures import ThreadPoolExecutor

    count = 6
    runtime = make_runtime(
        tool_config, "sql",
        sql=[ok("SELECT COUNT(*) AS n FROM orders")] * count,
        answer=[answered("There are some orders.")] * count,
    )
    with client_for(runtime) as client:
        with ThreadPoolExecutor(max_workers=count) as pool:
            responses = list(pool.map(lambda i: client.post("/chat", json={"question": f"How many orders {i}?"}), range(count)))
    assert [r.status_code for r in responses] == [200] * count
    assert all(r.json()["status"] == "ok" for r in responses)
    assert len({r.json()["request_id"] for r in responses}) == count
