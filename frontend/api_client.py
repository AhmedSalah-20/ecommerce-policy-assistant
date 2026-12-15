"""HTTP client for the assistant API. The UI talks to the backend only through this module."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

DEFAULT_API_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_S = 90.0  # a combined question needs two LLM calls plus tools


def api_url() -> str:
    return os.getenv("ASSISTANT_API_URL", DEFAULT_API_URL).rstrip("/")


@dataclass
class ApiResult:
    """Either ``data`` (success) or an ``error_kind`` with a user-readable ``message``."""

    data: Any = None
    error_kind: str | None = None  # unreachable | timeout | invalid | unavailable | server
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.error_kind is None


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    if isinstance(body, dict):
        if isinstance(body.get("message"), str):
            return body["message"]
        detail = body.get("detail")
        if isinstance(detail, list) and detail and isinstance(detail[0], dict):
            return str(detail[0].get("msg", "")).removeprefix("Value error, ")
    return ""


def _request(
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
    transport: httpx.BaseTransport | None = None,
) -> ApiResult:
    try:
        with httpx.Client(base_url=api_url(), timeout=timeout, transport=transport) as client:
            response = client.request(method, path, json=json)
    except httpx.TimeoutException:
        return ApiResult(error_kind="timeout", message="The assistant took too long to answer. Try a simpler question.")
    except httpx.TransportError:
        return ApiResult(
            error_kind="unreachable",
            message=f"Cannot reach the assistant backend at {api_url()}. Start it with `python run_api.py`.",
        )

    if response.status_code == 200:
        try:
            return ApiResult(data=response.json())
        except ValueError:
            return ApiResult(error_kind="server", message="The backend returned an unreadable response.")
    detail = _error_message(response)
    if response.status_code == 422:
        return ApiResult(error_kind="invalid", message=detail or "The question was not accepted.")
    if response.status_code == 503:
        return ApiResult(error_kind="unavailable", message=detail or "The assistant is not available right now.")
    return ApiResult(error_kind="server", message=detail or "The backend reported an internal error.")


def ask(question: str, debug: bool = False, transport: httpx.BaseTransport | None = None) -> ApiResult:
    return _request("POST", "/chat", json={"question": question, "debug": debug}, transport=transport)


def get_health(transport: httpx.BaseTransport | None = None) -> ApiResult:
    return _request("GET", "/health", timeout=15.0, transport=transport)


def get_schema(transport: httpx.BaseTransport | None = None) -> ApiResult:
    return _request("GET", "/schema", timeout=30.0, transport=transport)
