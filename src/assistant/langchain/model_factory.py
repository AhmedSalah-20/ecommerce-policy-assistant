"""Build LangChain chat models and the LLMClient from configuration only."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel

from assistant.config import load_config
from assistant.llm.client import LLMClient, LLMConfigError

SUPPORTED_PROVIDERS = ("anthropic", "gemini", "ollama", "fake")
DEFAULT_OLLAMA_URL = "http://localhost:11434"

DEFAULT_TIMEOUT_S = 30
DEFAULT_MAX_TOKENS = 1024
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_S = 1.0
DEFAULT_MAX_RETRY_WAIT_S = 40.0


def _number(llm_config: dict[str, Any], key: str, default: float, minimum: float) -> float:
    value = llm_config.get(key, default)
    if value in (None, ""):
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum:
        raise LLMConfigError(f"Configuration 'llm.{key}' must be a number >= {minimum}.")
    return value


def create_chat_model(llm_config: dict[str, Any]) -> BaseChatModel:
    """Create a chat model for ``llm.provider``; provider SDK retries are disabled."""
    provider = str(llm_config.get("provider") or "").strip().lower()
    if not provider:
        raise LLMConfigError(
            "No LLM provider configured. Set LLM_PROVIDER or llm.provider "
            f"(one of: {', '.join(SUPPORTED_PROVIDERS)})."
        )
    if provider not in SUPPORTED_PROVIDERS:
        raise LLMConfigError(
            f"Unsupported LLM provider '{provider}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}."
        )

    if provider == "fake":
        from langchain_core.language_models.fake_chat_models import FakeListChatModel

        responses = llm_config.get("fake_responses") or ["fake response"]
        return FakeListChatModel(responses=list(responses))

    model = str(llm_config.get("model") or "").strip()
    api_key = str(llm_config.get("api_key") or "").strip()
    if not model:
        raise LLMConfigError("No LLM model configured. Set LLM_MODEL or llm.model.")
    if provider == "ollama":  # local model: no API key, optional dependency
        try:
            from langchain_ollama import ChatOllama
        except ImportError as error:
            raise LLMConfigError("Provider 'ollama' needs the optional package: pip install langchain-ollama") from error
        ollama_kwargs: dict[str, Any] = {
            "model": model,
            "base_url": str(llm_config.get("base_url") or DEFAULT_OLLAMA_URL),
            "num_predict": int(_number(llm_config, "max_tokens", DEFAULT_MAX_TOKENS, 1)),
            "client_kwargs": {"timeout": _number(llm_config, "timeout", 120, 1)},  # local CPUs are slow
        }
        if llm_config.get("temperature") not in (None, ""):
            ollama_kwargs["temperature"] = llm_config["temperature"]
        return ChatOllama(**ollama_kwargs)
    if not api_key:
        raise LLMConfigError("No LLM API key configured. Set LLM_API_KEY in .env.")

    timeout = _number(llm_config, "timeout", DEFAULT_TIMEOUT_S, 1)
    max_tokens = int(_number(llm_config, "max_tokens", DEFAULT_MAX_TOKENS, 1))
    temperature = llm_config.get("temperature")
    has_temperature = temperature not in (None, "")

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        gemini_kwargs: dict[str, Any] = {
            "model": model,
            "google_api_key": api_key,
            "timeout": timeout,
            "max_output_tokens": max_tokens,
            "max_retries": 0,  # retries are handled once, by LLMClient
        }
        if has_temperature:
            gemini_kwargs["temperature"] = temperature
        return ChatGoogleGenerativeAI(**gemini_kwargs)

    from langchain_anthropic import ChatAnthropic

    kwargs: dict[str, Any] = {
        "model": model,
        "api_key": api_key,
        "timeout": timeout,
        "max_tokens": max_tokens,
        "max_retries": 0,  # retries are handled once, by LLMClient
    }
    # claude-sonnet-5-5 rejects non-default temperature values, so it is not passed here.
    return ChatAnthropic(**kwargs)


def create_llm_client(config: dict[str, Any] | None = None) -> LLMClient:
    """Create an LLMClient from the loaded configuration (provider switch = config)."""
    config = load_config() if config is None else config
    llm_config = config.get("llm") or {}
    return LLMClient(
        create_chat_model(llm_config),
        max_retries=int(_number(llm_config, "max_retries", DEFAULT_MAX_RETRIES, 0)),
        backoff_seconds=_number(llm_config, "backoff_seconds", DEFAULT_BACKOFF_S, 0),
        max_retry_wait_seconds=_number(llm_config, "max_retry_wait_seconds", DEFAULT_MAX_RETRY_WAIT_S, 0),
    )
