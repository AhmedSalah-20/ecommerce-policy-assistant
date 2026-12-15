
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "configs" / "settings.yaml"
ENV_PATH = PROJECT_ROOT / ".env"


def load_config() -> dict:
    """Load YAML configuration and apply environment variable overrides."""

    load_dotenv(ENV_PATH)

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    llm_config = config.setdefault("llm", {})

    environment_variables = {
        "LLM_PROVIDER": "provider",
        "LLM_MODEL": "model",
        "LLM_API_KEY": "api_key",
        "LLM_BASE_URL": "base_url",
    }

    for environment_name, config_key in environment_variables.items():
        value = os.getenv(environment_name)

        if value is not None and value.strip():
            llm_config[config_key] = value

    return config
