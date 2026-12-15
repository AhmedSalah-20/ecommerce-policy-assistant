import json

import pytest

from assistant.routing.base import RoutePrediction
from assistant.routing.rule_router import RuleBasedRouter
from evaluation.evaluate_router import LABELS, evaluate, load_dataset


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How many orders were delivered in 2017?", "sql"),
        ("Can a customer cancel an order after it has shipped?", "policy"),
        (
            "How many orders were canceled in 2017, and can an order be canceled after shipping?",
            "both",
        ),
    ],
)
def test_rule_router_routes_sql_policy_and_mixed_questions(question, expected):
    prediction = RuleBasedRouter().predict(question)

    assert prediction.label == expected
    assert 0.0 <= prediction.confidence <= 1.0


def test_rule_router_uses_configured_fallback_for_questions_without_cues():
    prediction = RuleBasedRouter(default_route="both").predict("Tell me about this.")

    assert prediction == RoutePrediction(label="both", confidence=0.0)


def test_rule_router_rejects_empty_or_non_string_questions():
    router = RuleBasedRouter()

    for question in ("", "  ", None):
        with pytest.raises(ValueError, match="non-empty string"):
            router.predict(question)


def test_rule_router_rejects_unknown_default_route():
    with pytest.raises(ValueError, match="default_route"):
        RuleBasedRouter(default_route="other")


def test_quick_benchmark_is_balanced_and_records_all_predictions():
    examples = load_dataset()
    report = evaluate(RuleBasedRouter(), examples)

    assert len(examples) == 44
    assert {label: report["per_class"][label]["support"] for label in LABELS} == {
        "sql": 15,
        "policy": 14,
        "both": 15,
    }
    assert len(report["predictions"]) == len(examples)
    assert len(report["misclassifications"]) == sum(
        not prediction["correct"] for prediction in report["predictions"]
    )
    assert report["misclassifications"] == []  # r-0005 ("Can I see the count...") fixed in Phase 11


def test_dataset_loader_reports_duplicate_ids(tmp_path):
    path = tmp_path / "duplicate.jsonl"
    record = {"id": "same", "question": "How many orders?", "label": "sql"}
    path.write_text(
        json.dumps(record) + "\n" + json.dumps(record) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="duplicate id"):
        load_dataset(path)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        # "can I" followed by a data-viewing verb asks for database data, not a rule.
        ("Can I see the count of orders by status?", "sql"),
        ("Can I see the average review score per state?", "sql"),
        ("Could I view the number of sellers by state?", "sql"),
        ("May I know how many customers placed orders in 2017?", "sql"),
        # "can I" followed by an action is still a policy question.
        ("Can I return a product after 30 days?", "policy"),
        ("Can I get a refund for a canceled order?", "policy"),
        ("Can I see how many orders were canceled and can I cancel after shipping?", "both"),
    ],
)
def test_can_i_questions_follow_what_is_being_asked(question, expected):
    assert RuleBasedRouter().predict(question).label == expected
