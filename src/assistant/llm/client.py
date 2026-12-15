"""Provider-independent LLM client with bounded retries and mapped errors."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Callable, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import BaseOutputParser
from langchain_core.prompts import ChatPromptTemplate

logger = logging.getLogger(__name__)

T = TypeVar("T")


class LLMError(Exception):
    """Base class for all errors raised by the LLM layer."""

    retryable = False


class LLMConfigError(LLMError, ValueError):
    """The LLM configuration is missing or invalid."""


class LLMTimeoutError(LLMError):
    retryable = True


class LLMRateLimitError(LLMError):
    retryable = True

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds the provider asked us to wait, if known


class LLMUnavailableError(LLMError):
    """Provider-side failure (5xx, connection problem)."""

    retryable = True


class LLMAuthError(LLMError):
    """Invalid or missing credentials; retrying cannot help."""


class LLMBillingError(LLMError):
    """The provider account has no usable quota or credit; retrying cannot help."""


class LLMEmptyResponseError(LLMError):
    """The model returned no text."""

    retryable = True


class LLMOutputError(LLMError):
    """The model output did not match the expected structured format."""


_RETRY_HINT = re.compile(
    r"retry in ([0-9.]+)\s*s|retrydelay['\"]?\s*:\s*['\"]?([0-9.]+)s", re.IGNORECASE
)


def _retry_after(message: str) -> float | None:
    match = _RETRY_HINT.search(message)
    if not match:
        return None
    return float(match.group(1) or match.group(2))


def map_provider_error(error: Exception) -> LLMError:
    """Translate any provider/SDK exception into one of the LLMError types."""
    if isinstance(error, LLMError):
        return error
    status = getattr(error, "status_code", None)
    if not isinstance(status, int):
        status = getattr(error, "code", None)  # google-genai errors use .code
    name = type(error).__name__.lower()
    message = str(error) or type(error).__name__
    lowered = message.lower()
    if status == 429 or "resource_exhausted" in lowered or "ratelimit" in name or "rate limit" in lowered:
        return LLMRateLimitError(f"LLM rate limit reached: {message}", _retry_after(message))
    if "credit balance" in lowered:
        return LLMBillingError(f"LLM account has no credit: {message}")
    if "api key not valid" in lowered or "api_key_invalid" in lowered or "invalid x-api-key" in lowered:
        return LLMAuthError(f"LLM credentials were rejected: {message}")
    if isinstance(error, TimeoutError) or "timeout" in name:
        return LLMTimeoutError(f"LLM request timed out: {message}")
    if status == 429 or "ratelimit" in name:
        return LLMRateLimitError(f"LLM rate limit reached: {message}")
    if status in (401, 403) or "authentication" in name or "permission" in name:
        return LLMAuthError(f"LLM credentials were rejected: {message}")
    if (isinstance(status, int) and status >= 500) or "connect" in name or "connection refused" in lowered or "overloaded" in name or "unavailable" in lowered or "high demand" in lowered:
        return LLMUnavailableError(f"LLM provider unavailable: {message}")
    return LLMError(f"LLM call failed: {message}")


class LLMClient:
    """Calls a LangChain chat model with bounded retries and structured parsing."""

    def __init__(
        self,
        model: BaseChatModel,
        *,
        max_retries: int = 2,
        backoff_seconds: float = 1.0,
        max_retry_wait_seconds: float = 40.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_retries < 0:
            raise LLMConfigError("max_retries must be zero or greater.")
        if backoff_seconds < 0:
            raise LLMConfigError("backoff_seconds must be zero or greater.")
        self.model = model
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.max_retry_wait_seconds = max_retry_wait_seconds
        self._sleep = sleep

    def generate(self, prompt: ChatPromptTemplate, variables: dict[str, Any]) -> str:
        """Run prompt -> model and return the non-empty response text."""
        messages = prompt.format_messages(**variables)
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                text = self._invoke(messages)
                return text
            except Exception as raw_error:  # provider SDKs raise many types
                error = map_provider_error(raw_error)
                if not error.retryable or attempt == attempts:
                    logger.error("LLM call failed (attempt %d/%d): %s", attempt, attempts, error)
                    raise error from raw_error
                delay = self.backoff_seconds * 2 ** (attempt - 1)
                if isinstance(error, LLMRateLimitError) and error.retry_after is not None:
                    if error.retry_after > self.max_retry_wait_seconds:
                        logger.error("LLM rate limit: provider asks for a %.0fs wait; giving up", error.retry_after)
                        raise error from raw_error
                    delay = max(delay, error.retry_after + 1.0)  # honour the provider's hint
                logger.warning(
                    "LLM call failed (attempt %d/%d), retrying in %.1fs: %s",
                    attempt, attempts, delay, error,
                )
                self._sleep(delay)
        raise LLMError("LLM call failed.")  # pragma: no cover - loop always returns/raises

    def generate_structured(
        self,
        prompt: ChatPromptTemplate,
        variables: dict[str, Any],
        parser: BaseOutputParser[T],
    ) -> T:
        """Generate text and parse it; a parse failure is an LLMOutputError (no retry)."""
        text = self.generate(prompt, variables)
        try:
            return parser.parse(text)
        except LLMOutputError:
            raise
        except Exception as error:
            raise LLMOutputError(f"Model output could not be parsed: {error}") from error

    def _invoke(self, messages: list[Any]) -> str:
        response = self.model.invoke(messages)
        content = response.content
        if isinstance(content, list):  # content blocks
            content = "".join(
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in content
            )
        if not isinstance(content, str) or not content.strip():
            raise LLMEmptyResponseError("The model returned an empty response.")
        return content.strip()
