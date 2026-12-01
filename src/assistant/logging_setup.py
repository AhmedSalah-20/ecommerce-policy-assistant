
import logging

from assistant.config import load_config


def setup_logging() -> None:
    """Configure application-wide logging."""

    config = load_config()
    log_level = config.get("app", {}).get("log_level", "INFO").upper()

    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
