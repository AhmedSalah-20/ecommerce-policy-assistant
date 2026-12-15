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
HELDOUT_PATH = Path(__file__).with_name("retrieval_heldout.jsonl")
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "evaluation" / "results" / "retrieval.json"
KS = (1, 3, 5)
RANKING_THRESHOLD = 0.01  # effectively no threshold: measures ranking quality only
SWEEP = (0.1, 0.3, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0)
SEMANTIC_SWEEP = (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70)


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


def threshold_row(
    chunks: list[Any], threshold: float, examples: list[dict[str, Any]], retriever: Any | None = None
) -> dict[str, float]:
    """False-rejection rate, Hit@3 and off-topic rejection at one threshold (BM25 unless a
    ``retriever`` factory ``threshold -> retriever`` is given)."""
    make = retriever or (lambda t: BM25Retriever(chunks, min_score=t))
    searcher = make(threshold)
    answerable = [e for e in examples if e["relevant_chunk_ids"]]
    unanswerable = [e for e in examples if not e["relevant_chunk_ids"]]
    rejected_valid = sum(searcher.search(e["question"]).no_relevant_policy for e in answerable)
    rejected_offtopic = sum(searcher.search(e["question"]).no_relevant_policy for e in unanswerable)
    hit3 = 0
    for e in answerable:
        ids = {r.chunk_id for r in searcher.search(e["question"], top_k=3).results}
        hit3 += bool(ids & set(e["relevant_chunk_ids"]))
    return {
        "threshold": threshold,
        "false_rejection_rate": rejected_valid / len(answerable),
        "hit_at_3": hit3 / len(answerable),
        "no_answer_accuracy": rejected_offtopic / len(unanswerable),
    }


def semantic_factory(chunks: list[Any]):
    """Return ``threshold -> SemanticRetriever`` sharing one loaded model, or None if unavailable."""
    try:
        from assistant.retrieval.semantic_retriever import (
            DEFAULT_EMBEDDINGS_PATH,
            FastEmbedEmbedder,
            SemanticRetriever,
        )

        embedder = FastEmbedEmbedder()
    except Exception as error:  # package or model missing
        print(f"(semantic retriever skipped: {error})")
        return None
    return lambda t: SemanticRetriever(chunks, embedder, min_score=t, embeddings_path=DEFAULT_EMBEDDINGS_PATH)


def evaluate(min_score: float) -> dict[str, Any]:
    chunks = chunk_policies(load_policies())
    result: dict[str, Any] = {"configured_min_score": min_score, "datasets": {}}
    make_semantic = semantic_factory(chunks)
    for name, path in (("dev", DATASET_PATH), ("heldout", HELDOUT_PATH)):
        examples = load_gold(path)
        problems = validate_gold(examples, chunks)
        if problems:
            raise ValueError(f"Invalid gold labels in {path.name}:\n" + "\n".join(problems))
        answerable = [e for e in examples if e["relevant_chunk_ids"]]
        result["datasets"][name] = {
            "counts": {"answerable": len(answerable), "unanswerable": len(examples) - len(answerable)},
            "without_thesaurus": rank_metrics(
                BM25Retriever(chunks, min_score=RANKING_THRESHOLD, expand_queries=False), answerable
            ),
            "with_thesaurus": rank_metrics(BM25Retriever(chunks, min_score=RANKING_THRESHOLD), answerable),
            "configured": threshold_row(chunks, min_score, examples),
            "sweep": [threshold_row(chunks, t, examples) for t in SWEEP],
        }
        if make_semantic:
            result["datasets"][name]["semantic"] = rank_metrics(make_semantic(-1.0), answerable)
            result["datasets"][name]["semantic_sweep"] = [
                threshold_row(chunks, t, examples, make_semantic) for t in SEMANTIC_SWEEP
            ]
    return result


def main() -> None:
    from assistant.config import load_config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    min_score = float(load_config()["policy"]["min_score"])
    result = evaluate(min_score)
    for name, data in result["datasets"].items():
        print(f"\n== {name}: {data['counts']}")
        for label in ("without_thesaurus", "with_thesaurus", "semantic"):
            if label not in data:
                continue
            ranking = data[label]
            k = ranking["at_k"]
            print(
                f"  {label:18s} Hit@1 {k['1']['hit']:.3f}  Hit@3 {k['3']['hit']:.3f}  Hit@5 {k['5']['hit']:.3f}  "
                f"R@3 {k['3']['recall']:.3f}  MRR {ranking['mrr']:.3f}"
            )
        print("  Misses outside the top 3 (with thesaurus):")
        for miss in data["with_thesaurus"]["misses_outside_top3"]:
            print(f"    {miss['id']} {miss['question']} -> gold {miss['gold']} got {miss['top3']}")
        for sweep_name in ("sweep", "semantic_sweep"):
            if sweep_name not in data:
                continue
            print(f"  {sweep_name} (false rejection / Hit@3 / off-topic rejected):")
            for row in data[sweep_name]:
                print(
                    f"    {row['threshold']:>4}: {row['false_rejection_rate']:.2f} / "
                    f"{row['hit_at_3']:.2f} / {row['no_answer_accuracy']:.2f}"
                )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
