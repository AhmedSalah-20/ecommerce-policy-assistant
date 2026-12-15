"""Evaluate a router against the checked-in, hand-labeled quick benchmark."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from assistant.routing.base import RouteLabel, Router
from assistant.routing.rule_router import RuleBasedRouter


LABELS: tuple[RouteLabel, ...] = ("sql", "policy", "both")
DATASET_PATH = Path(__file__).with_name("router_baseline.jsonl")
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "evaluation" / "results" / "router_baseline.json"


def load_dataset(path: Path = DATASET_PATH) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            try:
                example = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {error.msg}") from error

            if not isinstance(example, dict):
                raise ValueError(f"{path}:{line_number}: each record must be a JSON object.")
            example_id = example.get("id")
            question = example.get("question")
            label = example.get("label")
            if not isinstance(example_id, str) or not example_id.strip():
                raise ValueError(f"{path}:{line_number}: id must be a non-empty string.")
            if example_id in seen_ids:
                raise ValueError(f"{path}:{line_number}: duplicate id {example_id!r}.")
            if not isinstance(question, str) or not question.strip():
                raise ValueError(f"{path}:{line_number}: question must be non-empty.")
            if label not in LABELS:
                raise ValueError(
                    f"{path}:{line_number}: label must be one of {', '.join(LABELS)}."
                )

            seen_ids.add(example_id)
            examples.append(example)

    if not examples:
        raise ValueError(f"{path}: dataset must contain at least one example.")
    return examples


def evaluate(router: Router, examples: Sequence[dict[str, Any]]) -> dict[str, Any]:
    confusion = {actual: {predicted: 0 for predicted in LABELS} for actual in LABELS}
    predictions: list[dict[str, Any]] = []
    correct = 0

    for example in examples:
        expected = example["label"]
        prediction = router.predict(example["question"])
        predicted = prediction.label
        confusion[expected][predicted] += 1
        correct += predicted == expected
        predictions.append(
            {
                "id": example["id"],
                "question": example["question"],
                "expected": expected,
                "predicted": predicted,
                "confidence": prediction.confidence,
                "correct": predicted == expected,
            }
        )

    per_class: dict[str, dict[str, float | int]] = {}
    f1_scores: list[float] = []
    for label in LABELS:
        true_positive = confusion[label][label]
        false_positive = sum(confusion[actual][label] for actual in LABELS if actual != label)
        false_negative = sum(confusion[label][predicted] for predicted in LABELS if predicted != label)
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        support = sum(confusion[label].values())
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
        f1_scores.append(f1)

    return {
        "total_examples": len(examples),
        "accuracy": correct / len(examples),
        "macro_f1": sum(f1_scores) / len(f1_scores),
        "per_class": per_class,
        "confusion_matrix": confusion,
        "misclassifications": [item for item in predictions if not item["correct"]],
        "predictions": predictions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    report = evaluate(RuleBasedRouter(), load_dataset(args.dataset))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Evaluated {report['total_examples']} questions: "
        f"accuracy={report['accuracy']:.3f}, macro_f1={report['macro_f1']:.3f}"
    )
    print(f"Saved per-example predictions and metrics to {args.output}")
    if report["misclassifications"]:
        print("Misclassifications:")
        for item in report["misclassifications"]:
            print(
                f"- {item['id']} ({item['expected']} -> {item['predicted']}): "
                f"{item['question']}"
            )
    else:
        print("Misclassifications: none")


if __name__ == "__main__":
    main()
