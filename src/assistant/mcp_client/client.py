"""Synchronous MCP client: runs one long-lived MCP session on a background event loop."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import threading
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any, Callable

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from assistant.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

START_TIMEOUT_S = 180.0  # the first start may download the embedding model

SessionFactory = Callable[[], AbstractAsyncContextManager[ClientSession]]


class MCPToolError(Exception):
    """A tool call failed; ``detail`` holds the structured error when available."""

    def __init__(self, message: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.detail = detail or {}


def stdio_session_factory(server_script: Path | None = None) -> SessionFactory:
    """Session factory that launches ``run_mcp_server.py`` as a stdio subprocess."""
    script = server_script or PROJECT_ROOT / "run_mcp_server.py"

    def factory() -> AbstractAsyncContextManager[ClientSession]:
        return _stdio_session(script)

    return factory


class _stdio_session:
    def __init__(self, script: Path) -> None:
        self._script = script
        self._stdio: Any = None
        self._session: ClientSession | None = None

    async def __aenter__(self) -> ClientSession:
        parameters = StdioServerParameters(
            command=sys.executable, args=[str(self._script)], cwd=str(PROJECT_ROOT)
        )
        self._stdio = stdio_client(parameters)
        read, write = await self._stdio.__aenter__()
        self._session = ClientSession(read, write)
        await self._session.__aenter__()
        await self._session.initialize()
        return self._session

    async def __aexit__(self, *exc_info: Any) -> None:
        if self._session is not None:
            await self._session.__aexit__(*exc_info)
        if self._stdio is not None:
            await self._stdio.__aexit__(*exc_info)


def _parse_result(result: Any) -> dict[str, Any]:
    """Return the tool's JSON payload; raise MCPToolError for an error result."""
    text = "\n".join(item.text for item in result.content if getattr(item, "type", "") == "text")
    if result.isError:
        detail: dict[str, Any] = {}
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                if isinstance(parsed, dict):
                    detail = parsed
            except json.JSONDecodeError:
                pass
        raise MCPToolError(text or "MCP tool call failed.", detail)
    if result.structuredContent is not None:
        return result.structuredContent
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise MCPToolError("MCP tool returned no JSON payload.") from error


class MCPToolClient:
    """Calls the three MCP tools from synchronous code (same API as ``ToolHandlers``)."""

    def __init__(self, session_factory: SessionFactory | None = None, timeout_s: float = 60.0):
        self._factory = session_factory or stdio_session_factory()
        self._timeout_s = timeout_s
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session: ClientSession | None = None
        self._stop: asyncio.Event | None = None
        self._lock = threading.Lock()

    # -- lifecycle -----------------------------------------------------------------
    def start(self) -> "MCPToolClient":
        with self._lock:
            if self._loop is not None:
                return self
            ready = threading.Event()
            failure: list[BaseException] = []
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(
                target=self._run, args=(ready, failure), name="mcp-client", daemon=True
            )
            self._thread.start()
            if not ready.wait(max(self._timeout_s, START_TIMEOUT_S)) or failure:
                self._shutdown_loop()
                raise MCPToolError(f"Could not start the MCP server: {failure[0] if failure else 'timeout'}")
        return self

    def _run(self, ready: threading.Event, failure: list[BaseException]) -> None:
        assert self._loop is not None
        asyncio.set_event_loop(self._loop)

        async def main() -> None:
            self._stop = asyncio.Event()
            try:
                async with self._factory() as session:
                    self._session = session
                    ready.set()
                    await self._stop.wait()
            except BaseException as error:  # noqa: BLE001 - reported to the caller
                failure.append(error)
                ready.set()

        self._loop.run_until_complete(main())

    def close(self) -> None:
        with self._lock:
            if self._loop is None:
                return
            loop, thread, stop = self._loop, self._thread, self._stop
            if stop is not None:
                loop.call_soon_threadsafe(stop.set)
            if thread is not None:
                thread.join(self._timeout_s)
            self._shutdown_loop()

    def _shutdown_loop(self) -> None:
        loop, self._loop, self._thread, self._session, self._stop = self._loop, None, None, None, None
        if loop is not None and not loop.is_running():
            loop.close()

    def __enter__(self) -> "MCPToolClient":
        return self.start()

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    # -- tools ---------------------------------------------------------------------
    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._loop is None or self._session is None:
            raise MCPToolError("MCP client is not started.")
        arguments = {key: value for key, value in arguments.items() if value is not None}
        future = asyncio.run_coroutine_threadsafe(
            self._session.call_tool(name, arguments), self._loop
        )
        try:
            result = future.result(self._timeout_s)
        except TimeoutError as error:
            future.cancel()
            raise MCPToolError(f"MCP tool '{name}' timed out.") from error
        return _parse_result(result)

    def list_tool_names(self) -> list[str]:
        if self._loop is None or self._session is None:
            raise MCPToolError("MCP client is not started.")
        future = asyncio.run_coroutine_threadsafe(self._session.list_tools(), self._loop)
        return sorted(tool.name for tool in future.result(self._timeout_s).tools)

    def run_sql(self, query: str, max_rows: int | None = None) -> dict[str, Any]:
        """Return the result dict, or ``{"error": {...}}`` for an expected SQL failure."""
        try:
            return self.call_tool("run_sql", {"query": query, "max_rows": max_rows})
        except MCPToolError as error:
            if "error" in error.detail:
                return error.detail
            raise

    def search_policies(
        self, query: str, top_k: int | None = None, doc_id: str | None = None
    ) -> dict[str, Any]:
        return self.call_tool("search_policies", {"query": query, "top_k": top_k, "doc_id": doc_id})

    def explain_schema(self, table_name: str | None = None) -> dict[str, Any]:
        return self.call_tool("explain_schema", {"table_name": table_name})
