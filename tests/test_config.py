
from assistant.config import load_config

def test_load_config_contains_expected_sections():
    config = load_config()

    assert "app" in config
    assert "database" in config
    assert "policy" in config
    assert "llm" in config
    assert "router" in config


def test_environment_variables_override_llm_config(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "test-provider")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "test-api-key")

    config = load_config()

    assert config["llm"]["provider"] == "test-provider"
    assert config["llm"]["model"] == "test-model"
    assert config["llm"]["api_key"] == "test-api-key"
