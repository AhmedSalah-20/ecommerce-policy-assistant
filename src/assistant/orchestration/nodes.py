"""LangGraph nodes: router, split, SQL generate/execute/repair, policy search, compose."""

from __future__ import annotations

import json
import logging
import re
import time
from functools import wraps
from typing import Any, Callable

from assistant.langchain.prompts import (
    ANSWER_PROMPT,
    QUESTION_SPLIT_PROMPT,
    AnswerResult,
    answer_parser,
    split_parser,
)
from assistant.langchain.tools import ToolBackend
from assistant.llm.client import LLMClient, LLMError, LLMOutputError, LLMRateLimitError, LLMUnavailableError
from assistant.mcp_client.client import MCPToolError
from assistant.orchestration.models import PolicySource, ToolTrace
from assistant.orchestration.state import AssistantState
from assistant.routing.base import Router
from assistant.text2sql.generator import SQLGenerator

logger = logging.getLogger(__name__)

MAX_REPAIRS = 2
PREVIEW_ROWS = 20
SNIPPET_CHARS = 240

NO_POLICY_MESSAGE = (
    "I could not find a policy that covers this question. "
    "Please contact customer support for help."
)
READ_ONLY_MESSAGE = "I can only run read-only questions about the sales data."
SQL_FAILED_MESSAGE = "I could not generate a valid query for this question."
WRITE_REQUEST_MESSAGE = (
    "This assistant is read-only: it answers questions about the sales data and the policies, "
    "and it cannot delete, change, or create data."
)
SERVICE_ERROR_MESSAGE = "The assistant could not complete the request. Please try again later."
RATE_LIMIT_MESSAGE = (
    "The language model is receiving too many requests right now. "
    "Please wait about a minute and try again."
)

BUSY_MESSAGE = (
    "The language model is temporarily overloaded (provider side). "
    "Please try again in a few seconds."
)

Update = dict[str, Any]

# An imperative that starts the request ("Delete all orders", "Please drop the table").
# Questions such as "Can I delete my order?" do not match: they ask about a rule.
_WRITE_REQUEST = re.compile(
    r"^\W*(?:(?:please|now|then|go ahead and|"
    r"(?:can|could|would|will) you|"
    r"i (?:want|need|would like|'d like|wanna)(?: you)? to)\W+)*"
    r"(?:delete|drop|truncate|erase|wipe(?: out)?|remove|insert|update|alter|modify|"
    r"purge|destroy|overwrite|reset|clear|empty|get rid of)\b",
    re.IGNORECASE,
)


def _guard(node: Callable[..., Update]) -> Callable[..., Update]:
    """Convert LLM/MCP failures into ``error_message`` so the graph ends cleanly."""

    @wraps(node)
    def wrapper(self: "Nodes", state: AssistantState) -> Update:
        try:
            return node(self, state)
        except (LLMError, MCPToolError) as error:
            logger.error("Node %s failed: %s", node.__name__, error)
            if isinstance(error, LLMRateLimitError):
                message = RATE_LIMIT_MESSAGE
            elif isinstance(error, LLMUnavailableError):
                message = BUSY_MESSAGE
            else:
                message = SERVICE_ERROR_MESSAGE
            return {"error_message": message}

    return wrapper


def _elapsed_ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


class Nodes:
    """Graph node implementations bound to their dependencies."""

    def __init__(
        self,
        router: Router,
        llm: LLMClient,
        backend: ToolBackend,
        generator: SQLGenerator,
        max_repairs: int = MAX_REPAIRS,
    ) -> None:
        self.router = router
        self.llm = llm
        self.backend = backend
        self.generator = generator
        self.max_repairs = max_repairs

    # -- routing -------------------------------------------------------------------
    def guard(self, state: AssistantState) -> Update:
        """Refuse data-modification requests before any LLM or tool call."""
        if _WRITE_REQUEST.match(state["question"]):
            return {
                "refused": True,
                "route": "sql",
                "route_confidence": 1.0,
                "answer": WRITE_REQUEST_MESSAGE,
                "status": "refused",
                "warnings": ["Data-modification request refused; no tool was called."],
            }
        return {"refused": False}

    def route(self, state: AssistantState) -> Update:
        prediction = self.router.predict(state["question"])
        update: Update = {
            "route": prediction.label,
            "route_confidence": prediction.confidence,
            "sql_question": state["question"],
            "policy_question": state["question"],
        }
        low = prediction.confidence < 0.5 and prediction.label == "both"
        if low or prediction.fallback:
            update["route_fallback"] = True
            update["warnings"] = ["Low router confidence, used both tools."]
        return update

    @_guard
    def split(self, state: AssistantState) -> Update:
        try:
            parts = self.llm.generate_structured(
                QUESTION_SPLIT_PROMPT, {"question": state["question"]}, split_parser()
            )
        except LLMOutputError:
            return {"warnings": ["Could not split the question; used it unchanged for both tools."]}
        return {"sql_question": parts.sql_question, "policy_question": parts.policy_question}

    # -- SQL branch ----------------------------------------------------------------
    @_guard
    def sql_generate(self, state: AssistantState) -> Update:
        generation = self.generator.generate(state["sql_question"])
        if generation.status == "unsupported":
            return {"sql_status": "unsupported", "sql_reason": generation.reason or ""}
        return {"sql": generation.sql, "sql_attempts": 0}

    @_guard
    def sql_execute(self, state: AssistantState) -> Update:
        started = time.monotonic()
        result = self.backend.run_sql(state["sql"])
        failed = "error" in result
        trace = ToolTrace("run_sql", {"query": state["sql"]}, "error" if failed else "success", _elapsed_ms(started))
        attempts = state.get("sql_attempts", 0) + 1
        if not failed:
            return {"sql_attempts": attempts, "sql_status": "ok", "sql_result": result, "trace": [trace]}
        return {"sql_attempts": attempts, "sql_error": result["error"], "trace": [trace]}

    @_guard
    def sql_repair(self, state: AssistantState) -> Update:
        error = state["sql_error"]
        repaired = self.generator.repair(
            state["sql_question"], state["sql"], f"{error.get('type')}: {error.get('message')}"
        )
        warning = f"SQL needed repair attempt {state['sql_attempts']}."
        if repaired.status == "unsupported":
            return {"sql_status": "failed", "sql_reason": repaired.reason or "", "warnings": [warning]}
        return {"sql": repaired.sql, "warnings": [warning]}

    # -- policy branch -------------------------------------------------------------
    @_guard
    def policy_search(self, state: AssistantState) -> Update:
        started = time.monotonic()
        query = state["policy_question"]
        result = self.backend.search_policies(query)
        trace = ToolTrace("search_policies", {"query": query}, "success", _elapsed_ms(started))
        chunks = [] if result["no_relevant_policy"] else result["results"]
        sources = [
            PolicySource(
                chunk_id=chunk["chunk_id"],
                doc_id=chunk["doc_id"],
                title=chunk["title"],
                section=chunk["section"],
                score=chunk["score"],
                snippet=chunk["text"][:SNIPPET_CHARS],
            )
            for chunk in chunks
        ]
        return {
            "policy_found": bool(chunks),
            "policy_chunks": chunks,
            "policy_sources": sources,
            "trace": [trace],
        }

    # -- answer --------------------------------------------------------------------
    @_guard
    def compose(self, state: AssistantState) -> Update:
        sql_ok = state.get("sql_status") == "ok"
        policy_ok = bool(state.get("policy_found"))
        if not sql_ok and not policy_ok:
            return self._abstain(state)

        variables = {
            "question": state["question"],
            "sql_result": self._sql_text(state),
            "policy_passages": self._policy_text(state),
        }
        result = self._answer(variables)
        if not result.answerable:
            # The model judged the retrieved material irrelevant: abstain, show no sources.
            return self._abstain({**state, "policy_found": False, "policy_sources": []}, cleared=True)
        answer = result.answer
        warnings: list[str] = []
        unsure = state.get("route_fallback", False)  # the other half may simply not apply to this question
        if state["route"] != "policy" and not sql_ok and state.get("sql_status") and not unsure:
            warnings.append("The database part of the question could not be answered.")
        if state["route"] != "sql" and not policy_ok and not unsure:
            warnings.append("No relevant policy was found for the policy part.")
        update: Update = {"answer": answer, "status": "ok", "warnings": warnings}
        if policy_ok:
            update["policy_sources"] = self._used_sources(state, result, sql_ok)
        return update

    def _answer(self, variables: dict[str, Any]) -> AnswerResult:
        try:
            return self.llm.generate_structured(ANSWER_PROMPT, variables, answer_parser())
        except LLMOutputError:  # one bounded retry for malformed JSON
            return self.llm.generate_structured(ANSWER_PROMPT, variables, answer_parser())

    @staticmethod
    def _used_sources(state: AssistantState, result: AnswerResult, sql_ok: bool) -> list[PolicySource]:
        sources = state.get("policy_sources", [])
        used = [source for source in sources if source.chunk_id in set(result.used_sources)]
        if used or sql_ok:
            return used
        return sources[:1]  # a policy-only answer must cite something

    def _abstain(self, state: AssistantState, cleared: bool = False) -> Update:
        sql_status = state.get("sql_status")
        parts: list[str] = []
        status = "no_policy_found"
        if state["route"] != "policy":
            if sql_status == "unsupported":
                status = "unsupported"
                reason = state.get("sql_reason") or "the database does not contain this information"
                parts.append(f"I cannot answer this from the available data: {reason}")
            else:
                status = "sql_failed"
                if state.get("sql_error", {}).get("type") == "validation_error":
                    status = "refused"
                    parts.append(READ_ONLY_MESSAGE)
                else:
                    parts.append(SQL_FAILED_MESSAGE)
        if cleared and sql_status == "ok":
            status = "unsupported"
            parts = ["I cannot answer this question from the available sources."]
        elif state["route"] != "sql":
            parts.append(NO_POLICY_MESSAGE)
            if state["route"] == "both" and status == "sql_failed":
                status = "sql_failed"
            elif state["route"] == "policy":
                status = "no_policy_found"
        update = {"answer": " ".join(parts), "status": status}
        if cleared:
            update["policy_sources"] = []
        return update

    @staticmethod
    def _sql_text(state: AssistantState) -> str:
        if state.get("sql_status") != "ok":
            return "No SQL result is available."
        result = state["sql_result"]
        rows = result["rows"][:PREVIEW_ROWS]
        payload = {
            "executed_sql": result.get("executed_sql", state.get("sql")),
            "columns": result["columns"],
            "rows": rows,
            "row_count": result["row_count"],
            "truncated": result["truncated"] or result["row_count"] > len(rows),
        }
        if result["row_count"] == 0:
            payload["note"] = "The query returned no matching records."
        return json.dumps(payload, ensure_ascii=False, default=str)

    @staticmethod
    def _policy_text(state: AssistantState) -> str:
        chunks = state.get("policy_chunks") or []
        if not chunks:
            return "No relevant policy was found."
        return "\n\n".join(
            f"[chunk_id: {c['chunk_id']} | {c['title']} ({c['doc_id']}), section \"{c['section']}\"]\n{c['text']}"
            for c in chunks
        )

    # -- conditional edges ---------------------------------------------------------
    def after_guard(self, state: AssistantState) -> str:
        return "end" if state.get("refused") else "route"

    def after_route(self, state: AssistantState) -> str:
        return {"sql": "sql_generate", "policy": "policy_search", "both": "split"}[state["route"]]

    def after_generate(self, state: AssistantState) -> str:
        if state.get("error_message"):
            return "end"
        if state.get("sql_status") == "unsupported":
            return self._after_sql(state)
        return "sql_execute"

    def after_execute(self, state: AssistantState) -> str:
        if state.get("error_message"):
            return "end"
        if state.get("sql_status") == "ok":
            return self._after_sql(state)
        error = state.get("sql_error", {})
        retryable = error.get("type") != "validation_error"  # safety refusals are never repaired
        if retryable and state["sql_attempts"] <= self.max_repairs:
            return "sql_repair"
        return self._after_sql({**state, "sql_status": "failed"})

    def after_repair(self, state: AssistantState) -> str:
        if state.get("error_message"):
            return "end"
        if state.get("sql_status") == "failed":
            return self._after_sql(state)
        return "sql_execute"

    def after_policy(self, state: AssistantState) -> str:
        return "end" if state.get("error_message") else "compose"

    @staticmethod
    def _after_sql(state: AssistantState) -> str:
        return "policy_search" if state["route"] == "both" else "compose"
