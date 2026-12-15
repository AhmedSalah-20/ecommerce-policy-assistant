import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage

from assistant.langchain.model_factory import create_chat_model, create_llm_client
from assistant.langchain.prompts import (
    ANSWER_PROMPT,
    QUESTION_SPLIT_PROMPT,
    SQL_GENERATION_PROMPT,
    SQL_REPAIR_PROMPT,
    answer_parser,
    split_parser,
    sql_parser,
)
from assistant.langchain.tools import build_tools
from assistant.llm.client import (
    LLMAuthError,
    LLMBillingError,
    LLMClient,
    LLMConfigError,
    LLMEmptyResponseError,
    LLMOutputError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    map_provider_error,
)

SQL_VARS = {"schema": "orders(order_id, order_status)", "examples": "none", "question": "q"}


class FlakyModel(FakeListChatModel):
    """Fake model that raises the given errors before answering."""

    errors: list = []

    def _call(self, *args, **kwargs):
        if self.errors:
            raise self.errors.pop(0)
        return super()._call(*args, **kwargs)


class StatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code = status_code


def make_client(responses, errors=(), max_retries=2):
    sleeps = []
    model = FlakyModel(responses=list(responses), errors=list(errors))
    return LLMClient(model, max_retries=max_retries, sleep=sleeps.append), sleeps


# ------------------------------------------------------------------ factory


def test_factory_builds_fake_provider_from_config_only():
    client = create_llm_client({"llm": {"provider": "fake", "fake_responses": ["hi"]}})
    assert client.generate(ANSWER_PROMPT, {"question": "q", "sql_result": "-", "policy_passages": "-"}) == "hi"


def test_factory_switches_provider_by_config():
    config = {"provider": "anthropic", "model": "claude-sonnet-5-5", "api_key": "test-key"}
    model = create_chat_model(config)
    assert type(model).__name__ == "ChatAnthropic"
    assert isinstance(create_chat_model({"provider": "fake"}), FakeListChatModel)
    gemini = create_chat_model({"provider": "gemini", "model": "gemini-test", "api_key": "test-key"})
    assert type(gemini).__name__ == "ChatGoogleGenerativeAI"


@pytest.mark.parametrize(
    "config",
    [
        {},
        {"provider": "nope"},
        {"provider": "anthropic", "model": "", "api_key": "k"},
        {"provider": "anthropic", "model": "m", "api_key": ""},
        {"provider": "anthropic", "model": "m", "api_key": "k", "timeout": 0},
        {"provider": "gemini", "model": "m", "api_key": ""},
    ],
)
def test_factory_rejects_invalid_config(config):
    with pytest.raises(LLMConfigError):
        create_chat_model(config)


# ------------------------------------------------------------------ client


def test_retries_transient_errors_then_succeeds_with_backoff():
    client, sleeps = make_client(["ok"], errors=[StatusError(429), StatusError(503)])
    assert client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"}) == "ok"
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_bounded_retries_with_mapped_error():
    client, sleeps = make_client(["ok"], errors=[StatusError(429)] * 3)
    with pytest.raises(LLMRateLimitError):
        client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"})
    assert len(sleeps) == 2


def test_auth_errors_are_not_retried():
    client, sleeps = make_client(["ok"], errors=[StatusError(401)])
    with pytest.raises(LLMAuthError):
        client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"})
    assert sleeps == []


def test_empty_response_maps_to_error_after_retries():
    client, _ = make_client(["   "] * 3)
    with pytest.raises(LLMEmptyResponseError):
        client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"})


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TimeoutError("slow"), LLMTimeoutError),
        (StatusError(429), LLMRateLimitError),
        (StatusError(500), LLMUnavailableError),
        (StatusError(403), LLMAuthError),
        (ValueError("400 INVALID_ARGUMENT. API key not valid. Please pass a valid API key."), LLMAuthError),
        (ValueError("400 Your credit balance is too low to access the API."), LLMBillingError),
    ],
)
def test_error_mapping(error, expected):
    assert isinstance(map_provider_error(error), expected)


def test_list_content_blocks_are_joined():
    class BlockModel(FakeListChatModel):
        def invoke(self, *args, **kwargs):
            return AIMessage(content=[{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])

    assert LLMClient(BlockModel(responses=["x"])).generate(QUESTION_SPLIT_PROMPT, {"question": "q"}) == "ab"


# ------------------------------------------------------------------ prompts + parsers


def test_all_prompts_render_without_template_errors():
    SQL_GENERATION_PROMPT.format_messages(**SQL_VARS)
    SQL_REPAIR_PROMPT.format_messages(schema="s", question="q", failed_sql="SELECT 1", error="e")
    QUESTION_SPLIT_PROMPT.format_messages(question="q")
    messages = ANSWER_PROMPT.format_messages(question="q", sql_result="r", policy_passages="p")
    assert "ONLY the tool outputs" in messages[0].content


def test_sql_prompt_contains_literal_json_example():
    system = SQL_GENERATION_PROMPT.format_messages(**SQL_VARS)[0].content
    assert '{"status": "ok", "sql": "<query>"}' in system


def test_generate_structured_parses_sql_in_code_fence():
    client, _ = make_client(['```json\n{"status": "ok", "sql": " SELECT 1 "}\n```'])
    result = client.generate_structured(SQL_GENERATION_PROMPT, SQL_VARS, sql_parser())
    assert (result.status, result.sql) == ("ok", "SELECT 1")


def test_unsupported_sql_requires_reason():
    client, _ = make_client(['{"status": "unsupported", "reason": "no phone column"}'])
    result = client.generate_structured(SQL_GENERATION_PROMPT, SQL_VARS, sql_parser())
    assert result.status == "unsupported" and result.reason == "no phone column"


@pytest.mark.parametrize(
    "text",
    ["SELECT 1", '{"status": "ok"}', '{"status": "unsupported"}', '{"status": "maybe"}', "{not json}"],
)
def test_malformed_sql_output_raises_output_error(text):
    client, _ = make_client([text])
    with pytest.raises(LLMOutputError):
        client.generate_structured(SQL_GENERATION_PROMPT, SQL_VARS, sql_parser())


def test_split_parser_accepts_valid_and_rejects_empty_parts():
    client, _ = make_client(['{"sql_question": "How many?", "policy_question": "What rule?"}'])
    result = client.generate_structured(QUESTION_SPLIT_PROMPT, {"question": "q"}, split_parser())
    assert result.sql_question == "How many?"
    bad, _ = make_client(['{"sql_question": "", "policy_question": "x"}'])
    with pytest.raises(LLMOutputError):
        bad.generate_structured(QUESTION_SPLIT_PROMPT, {"question": "q"}, split_parser())


def test_answer_parser_reads_answer_sources_and_abstention():
    variables = {"question": "q", "sql_result": "r", "policy_passages": "none"}
    client, _ = make_client(['{"answerable": true, "answer": "96,478 orders.", "used_sources": ["a#b"]}'])
    result = client.generate_structured(ANSWER_PROMPT, variables, answer_parser())
    assert (result.answerable, result.answer, result.used_sources) == (True, "96,478 orders.", ["a#b"])
    client, _ = make_client(['{"answerable": false}'])
    assert client.generate_structured(ANSWER_PROMPT, variables, answer_parser()).answerable is False


@pytest.mark.parametrize("text", ["plain text", '{"answerable": true}', '{"answerable": true, "answer": " "}'])
def test_answer_parser_rejects_unusable_output(text):
    client, _ = make_client([text])
    variables = {"question": "q", "sql_result": "r", "policy_passages": "none"}
    with pytest.raises(LLMOutputError):
        client.generate_structured(ANSWER_PROMPT, variables, answer_parser())


# ------------------------------------------------------------------ tool adapters


class StubBackend:
    def run_sql(self, query, max_rows=None):
        if "bad" in query:
            raise ValueError("max_rows invalid")
        return {"columns": ["n"], "rows": [[1]], "query": query, "max_rows": max_rows}

    def search_policies(self, query, top_k=None, doc_id=None):
        return {"results": [], "no_relevant_policy": True, "query": query, "top_k": top_k}

    def explain_schema(self, table_name=None):
        return {"table": table_name}


def test_tools_delegate_to_backend_without_duplicating_logic():
    tools = {tool.name: tool for tool in build_tools(StubBackend())}
    assert set(tools) == {"run_sql", "search_policies", "explain_schema"}
    assert tools["run_sql"].invoke({"query": "SELECT 1", "max_rows": 5})["max_rows"] == 5
    assert tools["search_policies"].invoke({"query": "refund"})["no_relevant_policy"] is True
    assert tools["explain_schema"].invoke({"table_name": "orders"}) == {"table": "orders"}


def test_tool_errors_become_messages_not_exceptions():
    tools = {tool.name: tool for tool in build_tools(StubBackend())}
    assert "max_rows invalid" in tools["run_sql"].invoke({"query": "bad"})


def test_tools_wrap_the_real_handlers_when_built():
    from assistant.config import PROJECT_ROOT

    if not (PROJECT_ROOT / "data/processed/olist.db").exists():
        pytest.skip("olist.db not built")
    from assistant.mcp_server.tools import create_tool_handlers

    tools = {tool.name: tool for tool in build_tools(create_tool_handlers())}
    result = tools["run_sql"].invoke({"query": "SELECT COUNT(*) AS n FROM orders WHERE order_status = 'delivered'"})
    assert result["rows"] == [[96478]]


def test_temperature_is_passed_to_gemini_but_not_to_anthropic():
    gemini = create_chat_model(
        {"provider": "gemini", "model": "m", "api_key": "k", "temperature": 0}
    )
    assert gemini.temperature == 0
    anthropic = create_chat_model(
        {"provider": "anthropic", "model": "claude-sonnet-5-5", "api_key": "k", "temperature": 0}
    )
    assert anthropic.temperature is None


GEMINI_429 = (
    "Error calling model 'gemini-2.5-flash' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. "
    "{'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan "
    "and billing details. Please retry in 31.7s.', 'status': 'RESOURCE_EXHAUSTED'}}"
)


def test_gemini_quota_error_is_a_rate_limit_not_a_billing_error():
    error = map_provider_error(ValueError(GEMINI_429))
    assert isinstance(error, LLMRateLimitError) and not isinstance(error, LLMBillingError)
    assert error.retry_after == pytest.approx(31.7)


def test_retry_hint_in_json_form_is_parsed():
    error = map_provider_error(ValueError("429 RESOURCE_EXHAUSTED {'retryDelay': '31s'}"))
    assert error.retry_after == 31.0


def test_rate_limit_retry_waits_for_the_providers_hint():
    client, sleeps = make_client(["ok"], errors=[ValueError(GEMINI_429)])
    assert client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"}) == "ok"
    assert sleeps == [pytest.approx(32.7)]


def test_rate_limit_with_a_very_long_wait_fails_fast():
    long_wait = ValueError("429 RESOURCE_EXHAUSTED retry in 300s")
    client, sleeps = make_client(["ok"], errors=[long_wait])
    with pytest.raises(LLMRateLimitError):
        client.generate(QUESTION_SPLIT_PROMPT, {"question": "q"})
    assert sleeps == []


def test_google_style_503_is_mapped_to_unavailable_and_retryable():
    from assistant.llm.client import LLMUnavailableError, map_provider_error

    class FakeGoogleError(Exception):
        code = 503

    error = map_provider_error(FakeGoogleError("503 UNAVAILABLE. This model is currently experiencing high demand."))
    assert isinstance(error, LLMUnavailableError) and error.retryable


def test_ollama_provider_needs_no_api_key_and_uses_base_url():
    pytest.importorskip("langchain_ollama")
    from assistant.langchain.model_factory import create_chat_model

    model = create_chat_model({"provider": "ollama", "model": "qwen2.5:7b", "base_url": "http://example:1234"})
    assert type(model).__name__ == "ChatOllama" and model.base_url == "http://example:1234" and model.model == "qwen2.5:7b"
    with pytest.raises(LLMConfigError):
        create_chat_model({"provider": "ollama"})  # model name is still required


def test_connection_refused_maps_to_unavailable():
    import httpx
    from assistant.llm.client import LLMUnavailableError, map_provider_error

    assert isinstance(map_provider_error(httpx.ConnectError("All connection attempts failed")), LLMUnavailableError)
