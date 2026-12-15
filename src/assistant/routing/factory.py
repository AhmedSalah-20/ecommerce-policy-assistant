"""Build the configured router; a trained router that cannot be loaded falls back to the rule baseline."""

from __future__ import annotations

import logging
from typing import Any

from assistant.config import PROJECT_ROOT
from assistant.routing.base import Router
from assistant.routing.rule_router import RuleBasedRouter

logger = logging.getLogger(__name__)


def create_router(config: dict[str, Any]) -> Router:
    router_config = config.get("router") or {}
    rules = RuleBasedRouter(default_route=router_config.get("default_route", "both"))
    kind = router_config.get("type", "rule_based")
    if kind == "rule_based":
        return rules
    if kind != "model":
        raise ValueError(f"Unknown router.type {kind!r}; expected 'rule_based' or 'model'.")
    try:
        from assistant.routing.model_router import ModelRouter

        path = PROJECT_ROOT / router_config["model_path"]
        return ModelRouter(path, min_confidence=float(router_config.get("min_confidence", 0.0)))
    except Exception as error:  # missing path/key, torch or sklearn not installed, corrupt model
        logger.warning("Trained router unavailable (%s); falling back to the rule-based router.", error)
        return rules
