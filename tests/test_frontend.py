import sys
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
sys.path.insert(0, str(FRONTEND))
import api_client  # noqa: E402

APP = str(FRONTEND / "streamlit_app.py")

HEALTH = {"status": "ok", "database": "ok", "policy_index": "ok", "mcp_server": "ok",
          "llm": "configured", "router": "rule_based"}
SCHEMA = {"tables": [{"name": "orders", "description": "One row per order.", "columns": ["order_id", "order_status"]}]}


def chat_body(**overrides):
    body = {
        "request_id": "abc123", "status": "ok", "answer": "There are 96,478 delivered orders.",
        "route": {"label": "sql", "confidence": 1.0, "router": "rule_based"},
        "tools_used": ["run_sql"],
        "sql": {"query": "SELECT COUNT(*) AS n FROM orders", "columns": ["n"], "rows_preview": [[96478]],
                "row_count": 1, "truncated": False, "attempts": 1},
        "policy_sources": [], "warnings": [], "latency_ms": 2100, "trace": None,
    }
    body.update(overrides)
    return body


def transport(handler):
    return httpx.MockTransport(handler)


# ------------------------------------------------------------------ api_client


def test_ask_success_sends_question_and_debug_flag():
    seen = {}

    def handler(request):
        seen["json"] = request.read().decode()
        return httpx.Response(200, json=chat_body())

    result = api_client.ask("How many?", debug=True, transport=transport(handler))
    assert result.ok and result.data["answer"].startswith("There are")
    assert '"debug":true' in seen["json"].replace(" ", "")


@pytest.mark.parametrize(
    ("response", "kind", "text"),
    [
        (httpx.Response(422, json={"detail": [{"msg": "Value error, question must not be empty."}]}),
         "invalid", "question must not be empty."),
        (httpx.Response(503, json={"status": "error", "message": "Not available.", "request_id": "x"}),
         "unavailable", "Not available."),
        (httpx.Response(500, json={"status": "error", "message": "An internal error occurred.", "request_id": "x"}),
         "server", "An internal error occurred."),
        (httpx.Response(502, text="<html>bad gateway</html>"), "server", "internal error"),
    ],
)
def test_error_responses_are_mapped_to_readable_messages(response, kind, text):
    result = api_client.ask("q", transport=transport(lambda request: response))
    assert not result.ok and result.error_kind == kind and text in result.message


def test_unreachable_backend_and_timeout_are_reported():
    def refuse(request):
        raise httpx.ConnectError("refused")

    def slow(request):
        raise httpx.ReadTimeout("slow")

    unreachable = api_client.ask("q", transport=transport(refuse))
    assert unreachable.error_kind == "unreachable" and "run_api.py" in unreachable.message
    assert api_client.ask("q", transport=transport(slow)).error_kind == "timeout"


def test_unreadable_success_body_is_a_server_error():
    result = api_client.ask("q", transport=transport(lambda request: httpx.Response(200, text="not json")))
    assert result.error_kind == "server"


def test_api_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("ASSISTANT_API_URL", "http://example.test:9000/")
    assert api_client.api_url() == "http://example.test:9000"


# ------------------------------------------------------------------ Streamlit UI


@pytest.fixture()
def backend(monkeypatch):
    calls = []

    def fake_ask(question, debug=False, transport=None):
        calls.append((question, debug))
        return api_client.ApiResult(data=chat_body())

    monkeypatch.setattr(api_client, "ask", fake_ask)
    monkeypatch.setattr(api_client, "get_health", lambda transport=None: api_client.ApiResult(data=HEALTH))
    monkeypatch.setattr(api_client, "get_schema", lambda transport=None: api_client.ApiResult(data=SCHEMA))
    return calls


def run_app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def ask(at, question, details=False):
    at.text_area(key="question_input").set_value(question)
    if details:
        at.checkbox(key="show-details").check()
    at.button[[b.label for b in at.button].index("Ask")].click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_initial_page_shows_title_examples_and_backend_status(backend):
    at = run_app()
    assert at.title[0].value == "E-commerce Data and Policy Assistant"
    labels = [b.label for b in at.sidebar.button]
    assert sum(label.startswith(("SQL:", "Policy:", "Both:", "No answer:", "Safety:")) for label in labels) == 6
    assert any("Overall: **ok**" in m.value for m in at.sidebar.markdown)
    assert not at.success and not at.error


def test_sql_answer_shows_answer_route_tools_sql_and_table(backend):
    at = ask(run_app(), "How many orders were delivered?")
    assert backend == [("How many orders were delivered?", False)]
    assert any("There are 96,478" in m.value for m in at.markdown)
    assert at.success[0].value == "**Answer**"
    assert [m.value for m in at.metric] == ["Database (SQL)", "1.00", "2.1 s"]
    assert any("`run_sql`" in c.value for c in at.caption)
    expander = next(e for e in at.expander if e.label == "SQL query and result")
    assert expander.code[0].value == "SELECT COUNT(*) AS n FROM orders"
    assert expander.dataframe[0].value.iloc[0, 0] == 96478
    assert not [e for e in at.expander if e.label.startswith("Policy sources")]


def test_policy_answer_shows_sources_and_no_sql(backend, monkeypatch):
    body = chat_body(
        route={"label": "policy", "confidence": 1.0, "router": "rule_based"},
        tools_used=["search_policies"], sql=None,
        policy_sources=[{"chunk_id": "cancellation_policy#cancellation-after-shipping",
                         "doc_id": "cancellation_policy", "title": "Order Cancellation Policy",
                         "section": "Cancellation after shipping", "score": 3.7, "snippet": "No longer be canceled."}],
    )
    monkeypatch.setattr(api_client, "ask", lambda q, debug=False, transport=None: api_client.ApiResult(data=body))
    at = ask(run_app(), "Can I cancel after shipping?")
    sources = next(e for e in at.expander if e.label == "Policy sources (1)")
    assert any("Order Cancellation Policy" in m.value for m in sources.markdown)
    assert any("cancellation_policy#cancellation-after-shipping" in c.value for c in sources.caption)
    assert not [e for e in at.expander if e.label == "SQL query and result"]


@pytest.mark.parametrize(
    ("status", "renderer"),
    [("no_policy_found", "warning"), ("unsupported", "info"), ("sql_failed", "warning"), ("refused", "warning")],
)
def test_no_answer_statuses_have_their_own_display(backend, monkeypatch, status, renderer):
    body = chat_body(status=status, answer="I cannot answer this.", sql=None, tools_used=[])
    monkeypatch.setattr(api_client, "ask", lambda q, debug=False, transport=None: api_client.ApiResult(data=body))
    at = ask(run_app(), "anything")
    assert not at.success
    assert any("I cannot answer this." in m.value for m in at.markdown)
    assert len(getattr(at, renderer)) >= 1
    assert any("none" in c.value for c in at.caption)


def test_backend_warnings_are_shown(backend, monkeypatch):
    body = chat_body(warnings=["SQL needed repair attempt 1."])
    monkeypatch.setattr(api_client, "ask", lambda q, debug=False, transport=None: api_client.ApiResult(data=body))
    at = ask(run_app(), "q")
    assert any("repair attempt" in w.value for w in at.warning)


@pytest.mark.parametrize(
    ("kind", "renderer"),
    [("unreachable", "error"), ("timeout", "error"), ("unavailable", "error"), ("server", "error"), ("invalid", "warning")],
)
def test_api_failures_show_a_readable_message_not_a_traceback(backend, monkeypatch, kind, renderer):
    failure = api_client.ApiResult(error_kind=kind, message=f"Problem: {kind}")
    monkeypatch.setattr(api_client, "ask", lambda q, debug=False, transport=None: failure)
    at = ask(run_app(), "q")
    assert any(f"Problem: {kind}" in e.value for e in getattr(at, renderer))
    assert not at.exception


def test_empty_question_is_not_sent(backend):
    at = ask(run_app(), "   ")
    assert backend == []
    assert any("type a question" in w.value for w in at.warning)


def test_example_button_asks_that_question(backend):
    at = run_app()
    button = next(b for b in at.sidebar.button if b.label.startswith("Policy:"))
    button.click()
    at.run()
    assert backend == [("Can a customer cancel an order after shipping?", False)]
    assert at.text_area(key="question_input").value == "Can a customer cancel an order after shipping?"
    assert any("You asked:** Can a customer cancel" in m.value for m in at.markdown)
    assert not at.exception


def test_technical_details_sends_debug_and_shows_trace(backend, monkeypatch):
    seen = []
    body = chat_body(trace=[{"tool": "run_sql", "arguments": {"query": "SELECT 1"}, "outcome": "success", "duration_ms": 5}])

    def fake_ask(question, debug=False, transport=None):
        seen.append(debug)
        return api_client.ApiResult(data=body)

    monkeypatch.setattr(api_client, "ask", fake_ask)
    at = ask(run_app(), "q", details=True)
    assert seen == [True]
    assert any(e.label == "Technical details (tool trace)" for e in at.expander)


def test_degraded_backend_status_and_schema_panel(backend, monkeypatch):
    monkeypatch.setattr(api_client, "get_health",
                        lambda transport=None: api_client.ApiResult(error_kind="unreachable", message="Cannot reach backend"))
    at = run_app()
    assert any("Cannot reach backend" in e.value for e in at.sidebar.error)
    monkeypatch.setattr(api_client, "get_health", lambda transport=None: api_client.ApiResult(data=HEALTH))
    at = run_app()
    at.sidebar.button(key="show-schema").click()
    at.run()
    assert any("orders" in m.value and "One row per order." in m.value for m in at.sidebar.markdown)
