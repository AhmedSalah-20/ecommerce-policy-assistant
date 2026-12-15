"""FastAPI app: /health, /chat, /schema, /policies."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from assistant.api.runtime import Runtime, build_runtime
from assistant.api.schemas import (
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    HealthResponse,
    PolicyDocumentInfo,
    PolicySourceInfo,
    RouteInfo,
    SQLInfo,
    ToolTraceInfo,
)
from assistant.logging_setup import setup_logging
from assistant.orchestration.models import AssistantResult
from assistant.retrieval.loader import load_policies

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "The assistant is not available right now. Please try again later."
INTERNAL_MESSAGE = "An internal error occurred."


def _error(request: Request, status_code: int, message: str) -> JSONResponse:
    body = ErrorResponse(message=message, request_id=request.state.request_id)
    return JSONResponse(status_code=status_code, content=body.model_dump())


def _chat_response(result: AssistantResult, request_id: str, router_name: str, debug: bool) -> ChatResponse:
    return ChatResponse(
        request_id=request_id,
        status=result.status,
        answer=result.answer,
        route=RouteInfo(label=result.route, confidence=result.route_confidence, router=router_name),
        tools_used=result.tools_used,
        sql=SQLInfo(**vars(result.sql)) if result.sql else None,
        policy_sources=[PolicySourceInfo(**vars(source)) for source in result.policy_sources],
        warnings=result.warnings,
        latency_ms=result.latency_ms,
        trace=[ToolTraceInfo(**vars(item)) for item in result.trace] if debug else None,
    )


def create_app(runtime_factory: Callable[[], Runtime] = build_runtime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        setup_logging()
        app.state.runtime = runtime_factory()
        try:
            yield
        finally:
            app.state.runtime.close()

    app = FastAPI(
        title="E-commerce Data and Policy Assistant",
        description="Answers questions from the Olist database and fictional policy documents.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        try:
            response = await call_next(request)
        except Exception:  # last resort: never return a stack trace
            logger.exception("Unhandled error (request_id=%s)", request.state.request_id)
            response = _error(request, 500, INTERNAL_MESSAGE)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    def runtime_of(request: Request) -> Runtime:
        return request.app.state.runtime

    @app.get("/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        runtime = runtime_of(request)
        backend = runtime.backend
        database = policy_index = mcp_server = "unavailable"
        if backend is not None:
            mcp_server = "ok"
            try:
                database = "ok" if "rows" in backend.run_sql("SELECT 1 AS ok") else "error"
            except Exception as error:
                logger.warning("Health: database check failed: %s", error)
            try:
                backend.search_policies("refund")
                policy_index = "ok"
            except Exception as error:
                logger.warning("Health: policy check failed: %s", error)
        healthy = (database, policy_index, mcp_server, runtime.llm_status) == (
            "ok", "ok", "ok", "configured",
        )
        return HealthResponse(
            status="ok" if healthy else "degraded",
            database=database,
            policy_index=policy_index,
            mcp_server=mcp_server,
            llm=runtime.llm_status,
            router=runtime.router_name,
        )

    @app.post(
        "/chat",
        response_model=ChatResponse,
        responses={503: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
    )
    def chat(body: ChatRequest, request: Request):
        runtime = runtime_of(request)
        request_id = request.state.request_id
        if runtime.assistant is None:
            logger.error("Chat refused (request_id=%s): %s", request_id, runtime.startup_errors)
            return _error(request, 503, UNAVAILABLE_MESSAGE)
        logger.info("Chat request_id=%s question=%r", request_id, body.question)
        result = runtime.assistant.answer(body.question)
        logger.info(
            "Chat done request_id=%s route=%s status=%s tools=%s latency_ms=%d",
            request_id, result.route, result.status, result.tools_used, result.latency_ms,
        )
        if result.status == "error":
            return _error(request, 503, result.answer)
        return _chat_response(result, request_id, runtime.router_name, body.debug)

    @app.get("/schema", responses={503: {"model": ErrorResponse}})
    def schema(request: Request):
        backend = runtime_of(request).backend
        if backend is None:
            return _error(request, 503, UNAVAILABLE_MESSAGE)
        try:
            overview: dict[str, Any] = backend.explain_schema()
        except Exception as error:
            logger.error("Schema request failed (request_id=%s): %s", request.state.request_id, error)
            return _error(request, 503, UNAVAILABLE_MESSAGE)
        return overview

    @app.get("/policies", response_model=list[PolicyDocumentInfo])
    def policies() -> list[PolicyDocumentInfo]:
        return [
            PolicyDocumentInfo(
                doc_id=document.doc_id,
                title=document.title,
                version=document.version,
                sections=len(document.sections),
            )
            for document in load_policies()
        ]

    return app


app = create_app()
