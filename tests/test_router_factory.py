import pytest

from assistant.routing.factory import create_router
from assistant.routing.rule_router import RuleBasedRouter


def test_default_is_rule_based():
    assert isinstance(create_router({}), RuleBasedRouter)
    assert isinstance(create_router({"router": {"type": "rule_based", "default_route": "both"}}), RuleBasedRouter)


def test_unknown_type_is_rejected():
    with pytest.raises(ValueError):
        create_router({"router": {"type": "magic"}})


def test_missing_model_falls_back_to_rules(caplog):
    router = create_router({"router": {"type": "model", "model_path": "finetuning/router/models/does_not_exist"}})
    assert isinstance(router, RuleBasedRouter)
    assert "falling back" in caplog.text


def test_model_router_with_sklearn_pipeline(tmp_path):
    joblib = pytest.importorskip("joblib")
    sklearn = pytest.importorskip("sklearn")  # noqa: F841
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    from assistant.routing.model_router import ModelRouter

    data = [("how many orders", "sql"), ("count customers", "sql"), ("total revenue", "sql"),
            ("can i return an item", "policy"), ("refund rules", "policy"), ("cancel policy", "policy"),
            ("how many orders and refund rules", "both"), ("count customers and cancel policy", "both"),
            ("total revenue and return policy", "both")]
    model = make_pipeline(TfidfVectorizer(), LogisticRegression(C=10, max_iter=500))
    model.fit([q for q, _ in data], [l for _, l in data])
    path = tmp_path / "router.joblib"
    joblib.dump(model, path)

    prediction = ModelRouter(path).predict("how many orders")
    assert prediction.label == "sql" and 0.3 < prediction.confidence <= 1.0
    # below the confidence floor the safe route is used
    assert ModelRouter(path, min_confidence=1.01).predict("how many orders").label == "both"

    router = create_router({"router": {"type": "model", "model_path": str(path), "min_confidence": 0.0}})
    assert type(router).__name__ == "ModelRouter"
