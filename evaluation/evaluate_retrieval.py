"""Evaluate policy retrieval (Precision@K, Recall@K, MRR, Hit@K, no-answer behaviour)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from assistant.retrieval.bm25_retriever import BM25Retriever
from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import load_policies

DATASET_PATH = Path(__file__).with_name("retrieval_gold.jsonl")
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "evaluation" / "results" / "retrieval.json"
KS = (1, 3, 5)
RANKING_THRESHOLD = 0.01  # effectively no threshold: measures ranking quality only
SWEEP = (0.1, 0.3, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0)


def load_gold(path: Path = DATASET_PATH) -> list[dict[str, Any]]:
    examples = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [example["id"] for example in examples]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate ids.")
    return examples


def validate_gold(examples: list[dict[str, Any]], chunks: list[Any]) -> list[str]:
    """Return problems: unknown chunk ids, or evidence missing from every gold chunk."""
    by_id = {chunk.chunk_id: chunk for chunk in chunks}
    problems: list[str] = []
    for example in examples:
        gold = example["relevant_chunk_ids"]
        for chunk_id in gold:
            if chunk_id not in by_id:
                problems.append(f"{example['id']}: unknown chunk id {chunk_id}")
        if gold and example.get("evidence"):
            texts = " ".join(by_id[c].text.lower() for c in gold if c in by_id)
            if example["evidence"].lower() not in texts:
                problems.append(f"{example['id']}: evidence {example['evidence']!r} not in gold chunks")
    return problems


def rank_metrics(retriever: BM25Retriever, answerable: list[dict[str, Any]]) -> dict[str, Any]:
    per_k: dict[int, dict[str, float]] = {k: {"precision": 0.0, "recall": 0.0, "hit": 0.0} for k in KS}
    reciprocal_ranks: list[float] = []
    misses: list[dict[str, Any]] = []
    for example in answerable:
        gold = set(example["relevant_chunk_ids"])
        ranked = [r.chunk_id for r in retriever.search(example["question"], top_k=10).results]
        first = next((rank for rank, chunk_id in enumerate(ranked, 1) if chunk_id in gold), None)
        reciprocal_ranks.append(1 / first if first else 0.0)
        for k in KS:
            top = ranked[:k]
            relevant = len(gold.intersection(top))
            per_k[k]["precision"] += relevant / k
            per_k[k]["recall"] += relevant / len(gold)
            per_k[k]["hit"] += 1.0 if relevant else 0.0
        if not first or first > 3:
            misses.append({"id": example["id"], "question": example["question"], "gold": sorted(gold), "top3": ranked[:3]})
    n = len(answerable)
    return {
        "questions": n,
        "mrr": sum(reciprocal_ranks) / n,
        "at_k": {str(k): {name: value / n for name, value in values.items()} for k, values in per_k.items()},
        "misses_outside_top3": misses,
    }


def threshold_row(chunks: list[Any], threshold: float, examples: list[dict[str, Any]]) -> dict[str, float]:
    retriever = BM25Retriever(chunks, min_score=threshold)
    answerable = [e for e in examples if e["relevant_chunk_ids"]]
    unanswerable = [e for e in examples if not e["relevant_chunk_ids"]]
    rejected_valid = sum(retriever.search(e["question"]).no_relevant_policy for e in answerable)
    rejected_offtopic = sum(retriever.search(e["question"]).no_relevant_policy for e in unanswerable)
    hit3 = 0
    for e in answerable:
        ids = {r.chunk_id for r in retriever.search(e["question"], top_k=3).results}
        hit3 += bool(ids & set(e["relevant_chunk_ids"]))
    return {
        "threshold": threshold,
        "false_rejection_rate": rejected_valid / len(answerable),
        "hit_at_3": hit3 / len(answerable),
        "no_answer_accuracy": rejected_offtopic / len(unanswerable),
    }


def evaluate(min_score: float) -> dict[str, Any]:
    chunks = chunk_policies(load_policies())
    examples = load_gold()
    problems = validate_gold(examples, chunks)
    if problems:
        raise ValueError("Invalid gold labels:\n" + "\n".join(problems))
    answerable = [e for e in examples if e["relevant_chunk_ids"]]
    ranking = rank_metrics(BM25Retriever(chunks, min_score=RANKING_THRESHOLD), answerable)
    return {
        "configured_min_score": min_score,
        "ranking": ranking,
        "configured": threshold_row(chunks, min_score, examples),
        "sweep": [threshold_row(chunks, t, examples) for t in SWEEP],
        "counts": {"answerable": len(answerable), "unanswerable": len(examples) - len(answerable)},
    }


def main() -> None:
    from assistant.config import load_config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    min_score = float(load_config()["policy"]["min_score"])
    result = evaluate(min_score)
    ranking = result["ranking"]
    print(f"Questions: {result['counts']}")
    print(f"MRR: {ranking['mrr']:.3f}")
    for k, values in ranking["at_k"].items():
        print(f"  K={k}: P@K {values['precision']:.3f}  R@K {values['recall']:.3f}  Hit@K {values['hit']:.3f}")
    print("Misses outside the top 3:")
    for miss in ranking["misses_outside_top3"]:
        print(f"  {miss['id']} {miss['question']} -> gold {miss['gold']} got {miss['top3']}")
    print("Threshold sweep (false rejection of valid questions / no-answer accuracy):")
    for row in result["sweep"]:
        print(f"  {row['threshold']:>5}: false-rejection {row['false_rejection_rate']:.2f}  Hit@3 {row['hit_at_3']:.2f}  off-topic rejected {row['no_answer_accuracy']:.2f}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
