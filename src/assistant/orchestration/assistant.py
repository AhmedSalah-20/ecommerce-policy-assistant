"""Assistant facade: question in, AssistantResult (answer, route, tools, SQL, sources) out."""

from __future__ import annotations

import dataclasses
import logging
import threading
import time
from collections import OrderedDict
from typing import Any

from assistant.config import load_config
from assistant.langchain.model_factory import create_llm_client
from assistant.langchain.tools import ToolBackend
from assistant.llm.client import LLMClient
from assistant.mcp_client.client import MCPToolClient
from assistant.orchestration.graph import RECURSION_LIMIT, build_graph
from assistant.orchestration.models import AssistantResult, SQLTrace
from assistant.orchestration.nodes import MAX_REPAIRS, PREVIEW_ROWS, SERVICE_ERROR_MESSAGE, Nodes
from assistant.routing.base import Router
from assistant.routing.rule_router import RuleBasedRouter
from assistant.text2sql.generator import SQLGenerator, build_schema_text

logger = logging.getLogger(__name__)


class Assistant:
    def __init__(
        self,
        router: Router,
        llm: LLMClient,
        backend: ToolBackend,
        max_repairs: int = MAX_REPAIRS,
        cache_ttl_seconds: float = 300.0,
        cache_size: int = 64,
    ) -> None:
        self._cache_ttl = cache_ttl_seconds
        self._cache_size = cache_size
        self._cache: OrderedDict[str, tuple[float, AssistantResult]] = OrderedDict()
        self._cache_lock = threading.Lock()
        generator = SQLGenerator(llm, build_schema_text(backend))  # schema is static: built once
        self._graph = build_graph(Nodes(router, llm, backend, generator, max_repairs))

    @staticmethod
    def _cache_key(question: str) -> str:
        return " ".join(question.lower().split())

    def _cached(self, question: str) -> AssistantResult | None:
        key = self._cache_key(question)
        with self._cache_lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if time.monotonic() - entry[0] > self._cache_ttl:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return entry[1]

    def _remember(self, question: str, result: AssistantResult) -> None:
        # Only successful answers are cached: errors/rate limits must be retried, not replayed.
        if self._cache_size <= 0 or result.status not in ("ok", "no_policy_found", "unsupported", "refused"):
            return
        with self._cache_lock:
            self._cache[self._cache_key(question)] = (time.monotonic(), result)
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)

    def answer(self, question: str) -> AssistantResult:
        """Answer a question; repeated questions within the TTL are served from a small cache.

        The cache saves LLM calls (free-tier quota) and makes repeats consistent despite model
        non-determinism."""
        started = time.monotonic()
        cached = self._cached(question)
        if cached is not None:
            return dataclasses.replace(
                cached, question=question, warnings=list(cached.warnings),
                latency_ms=round((time.monotonic() - started) * 1000),
            )
        result = self._answer_uncached(question, started)
        self._remember(question, result)
        return result

    def _answer_uncached(self, question: str, started: float) -> AssistantResult:
        try:
            state: dict[str, Any] = self._graph.invoke(
                {"question": question}, config={"recursion_limit": RECURSION_LIMIT}
            )
        except Exception:  # never leak internals; details go to the log
            logger.exception("Assistant pipeline failed")
            return AssistantResult(
                question, "error", SERVICE_ERROR_MESSAGE, "both", 0.0,
                latency_ms=round((time.monotonic() - started) * 1000),
            )
        return self._to_result(question, state, started)

    @staticmethod
    def _to_result(question: str, state: dict[str, Any], started: float) -> AssistantResult:
        trace = state.get("trace", [])
        sql = None
        if state.get("sql_status") == "ok":
            result = state["sql_result"]
            sql = SQLTrace(
                query=result.get("executed_sql", state["sql"]),
                columns=result["columns"],
                rows_preview=result["rows"][:PREVIEW_ROWS],
                row_count=result["row_count"],
                truncated=result["truncated"],
                attempts=state["sql_attempts"],
            )
        error = state.get("error_message")
        return AssistantResult(
            question=question,
            status="error" if error else state["status"],
            answer=error or state["answer"],
            route=state["route"],
            route_confidence=state["route_confidence"],
            tools_used=list(dict.fromkeys(item.tool for item in trace)),
            sql=sql,
            policy_sources=state.get("policy_sources", []),
            warnings=state.get("warnings", []),
            trace=trace,
            latency_ms=round((time.monotonic() - started) * 1000),
        )


def create_assistant(config: dict[str, Any] | None = None) -> tuple[Assistant, MCPToolClient]:
    """Build the real assistant (MCP stdio subprocess + configured LLM); caller closes the client."""
    config = load_config() if config is None else config
    client = MCPToolClient().start()
    try:
        router = RuleBasedRouter(default_route=(config.get("router") or {}).get("default_route", "both"))
        return Assistant(router, create_llm_client(config), client), client
    except Exception:
        client.close()
        raise
