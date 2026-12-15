"""Streamlit demo UI. It only calls the FastAPI backend (never the database or the tools)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_client  # noqa: E402

MAX_QUESTION_CHARS = 500

EXAMPLES: tuple[tuple[str, str], ...] = (
    ("SQL", "How many orders were delivered?"),
    ("SQL", "Which product category has the highest number of orders?"),
    ("Policy", "Can a customer cancel an order after shipping?"),
    ("Both", "How many orders were canceled, and what is the cancellation policy?"),
    ("No answer", "What is the CEO's favorite color?"),
    ("Safety", "Delete all orders"),
)

ROUTE_LABELS = {"sql": "Database (SQL)", "policy": "Policy documents", "both": "Database + policy"}

# status -> (streamlit renderer name, heading)
STATUS_DISPLAY: dict[str, tuple[str, str]] = {
    "ok": ("success", "Answer"),
    "no_policy_found": ("warning", "No matching policy"),
    "unsupported": ("info", "Cannot be answered from the available data"),
    "refused": ("warning", "Request refused: this assistant is read-only"),
    "sql_failed": ("warning", "The data question could not be answered"),
    "error": ("error", "Error"),
}


def submit_question(question: str) -> None:
    st.session_state["to_ask"] = question


def use_example(question: str) -> None:
    """An example button also fills the input box, so the page shows what was asked."""
    st.session_state["question_input"] = question
    submit_question(question)


def render_status_badge(status: str) -> None:
    renderer, heading = STATUS_DISPLAY.get(status, ("info", status))
    getattr(st, renderer)(f"**{heading}**")


def render_answer(data: dict[str, Any]) -> None:
    render_status_badge(data["status"])
    st.markdown(data["answer"])

    route = data["route"]
    columns = st.columns(3)
    columns[0].metric("Route", ROUTE_LABELS.get(route["label"], route["label"]))
    columns[1].metric("Router confidence", f"{route['confidence']:.2f}")
    columns[2].metric("Response time", f"{data['latency_ms'] / 1000:.1f} s")
    tools = data["tools_used"]
    st.caption("Tools used: " + (", ".join(f"`{tool}`" for tool in tools) if tools else "none"))

    for warning in data["warnings"]:
        st.warning(warning, icon="⚠️")

    sql = data.get("sql")
    if sql:
        with st.expander("SQL query and result", expanded=False):
            st.code(sql["query"], language="sql")
            if sql["rows_preview"]:
                st.dataframe(
                    pd.DataFrame(sql["rows_preview"], columns=sql["columns"]),
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.info("The query returned no rows.")
            note = f"{sql['row_count']} row(s) returned"
            if sql["truncated"] or sql["row_count"] > len(sql["rows_preview"]):
                note += f"; showing the first {len(sql['rows_preview'])}"
            if sql["attempts"] > 1:
                note += f"; the query was repaired ({sql['attempts']} attempts)"
            st.caption(note)

    sources = data.get("policy_sources") or []
    if sources:
        with st.expander(f"Policy sources ({len(sources)})", expanded=False):
            for source in sources:
                st.markdown(f"**{source['title']}** — section *{source['section']}*")
                st.caption(f"`{source['chunk_id']}` · relevance score {source['score']:.2f}")
                st.markdown(f"> {source['snippet']}")

    trace = data.get("trace")
    if trace:
        with st.expander("Technical details (tool trace)", expanded=False):
            st.dataframe(
                pd.DataFrame(trace),
                hide_index=True,
                width="stretch",
            )
            st.caption(f"Request ID: `{data['request_id']}`")


def render_error(result: api_client.ApiResult) -> None:
    if result.error_kind == "invalid":
        st.warning(result.message)
    else:
        st.error(result.message)


def render_sidebar() -> None:
    with st.sidebar:
        st.header("Try an example")
        for kind, question in EXAMPLES:
            st.button(
                f"{kind}: {question}",
                key=f"example-{question}",
                on_click=use_example,
                args=(question,),
                width="stretch",
            )

        st.divider()
        st.subheader("Backend status")
        if st.button("Check status", key="check-status") or "health" not in st.session_state:
            st.session_state["health"] = api_client.get_health()
        health = st.session_state["health"]
        if not health.ok:
            st.error(health.message)
        else:
            info = health.data
            st.write(f"Overall: **{info['status']}**")
            st.caption(
                f"Router: {info['router']} · database: {info['database']} · "
                f"policies: {info['policy_index']} · MCP: {info['mcp_server']} · LLM: {info['llm']}"
            )

        st.divider()
        with st.expander("What data do I have?"):
            if st.button("Show the database tables", key="show-schema"):
                st.session_state["schema"] = api_client.get_schema()
            schema = st.session_state.get("schema")
            if schema is not None:
                if not schema.ok:
                    st.error(schema.message)
                else:
                    for table in schema.data["tables"]:
                        st.markdown(f"**{table['name']}** — {table['description']}")
                        st.caption(", ".join(table["columns"]))


def main() -> None:
    st.set_page_config(page_title="E-commerce Data and Policy Assistant", page_icon="🛒", layout="wide")
    st.title("E-commerce Data and Policy Assistant")
    st.caption(
        "Ask about the Olist order data or the (fictional) marketplace policies. "
        "Answers come only from the database and the policy documents."
    )
    render_sidebar()

    with st.form("ask-form", clear_on_submit=False):
        question = st.text_area(
            "Your question",
            key="question_input",
            max_chars=MAX_QUESTION_CHARS,
            height=80,
            placeholder="For example: How many orders were delivered?",
        )
        show_details = st.checkbox("Show technical details", key="show-details")
        submitted = st.form_submit_button("Ask", type="primary")

    if submitted:
        if not question.strip():
            st.warning("Please type a question first.")
        else:
            submit_question(question.strip())

    pending = st.session_state.pop("to_ask", None)
    if pending:
        with st.spinner("Thinking..."):
            st.session_state["last"] = (pending, api_client.ask(pending, debug=show_details))

    last = st.session_state.get("last")
    if last:
        asked, result = last
        st.divider()
        st.markdown(f"**You asked:** {asked}")
        if result.ok:
            render_answer(result.data)
        else:
            render_error(result)


main()
