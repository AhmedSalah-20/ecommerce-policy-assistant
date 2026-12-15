"""Application runtime: the assistant and its dependencies, built once at start-up."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from assistant.config import load_config
from assistant.langchain.model_factory import create_llm_client
from assistant.langchain.tools import ToolBackend
from assistant.mcp_client.client import MCPToolClient
from assistant.orchestration.assistant import Assistant
from assistant.routing.rule_router import RuleBasedRouter

logger = logging.getLogger(__name__)

ROUTER_NAMES = {"RuleBasedRouter": "rule_based"}


@dataclass
class Runtime:
    """Everything the endpoints need; any part may be missing if start-up partly failed."""

    assistant: Assistant | None
    backend: ToolBackend | None
    router_name: str = "rule_based"
    llm_status: str = "not_configured"
    startup_errors: dict[str, str] = field(default_factory=dict)
    close: Callable[[], None] = lambda: None


def build_runtime(config: dict[str, Any] | None = None) -> Runtime:
    """Start the MCP server subprocess and build the assistant; record failures, don't crash."""
    config = load_config() if config is None else config
    errors: dict[str, str] = {}
    client: MCPToolClient | None = None
    assistant: Assistant | None = None
    llm_status = "not_configured"

    try:
        client = MCPToolClient().start()
    except Exception as error:  # reported by /health, never leaked to clients
        logger.error("MCP server could not be started: %s", error)
        errors["mcp_server"] = str(error)

    llm = None
    try:
        llm = create_llm_client(config)
        llm_status = "configured"
    except Exception as error:
        logger.error("LLM is not configured: %s", error)
        errors["llm"] = str(error)

    router = RuleBasedRouter(default_route=(config.get("router") or {}).get("default_route", "both"))
    if client is not None and llm is not None:
        try:
            assistant = Assistant(router, llm, client)
        except Exception as error:
            logger.error("Assistant could not be built: %s", error)
            errors["assistant"] = str(error)

    def close() -> None:
        if client is not None:
            client.close()

    return Runtime(
        assistant=assistant,
        backend=client,
        router_name=ROUTER_NAMES.get(type(router).__name__, type(router).__name__.lower()),
        llm_status=llm_status,
        startup_errors=errors,
        close=close,
    )
