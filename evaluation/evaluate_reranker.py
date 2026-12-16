"""Compare semantic retrieval with and without the cross-encoder reranker (MRR, Hit@K)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.evaluate_retrieval import (  # noqa: E402
    DATASET_PATH,
    HELDOUT_PATH,
    load_gold,
    rank_metrics,
    semantic_factory,
    validate_gold,
)

from assistant.retrieval.chunker import chunk_policies  # noqa: E402
from assistant.retrieval.loader import load_policies  # noqa: E402

DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "evaluation" / "results" / "retrieval_reranker.json"
RANKING_THRESHOLD = -1.0  # same as evaluate_retrieval: no threshold, ranking quality only
TOP_K = 10


def first_gold_rank(retriever: Any, example: dict[str, Any]) -> int | None:
    gold = set(example["relevant_chunk_ids"])
    ranked = [r.chunk_id for r in retriever.search(example["question"], top_k=TOP_K).results]
    return next((rank for rank, chunk_id in enumerate(ranked, 1) if chunk_id in gold), None)


def rank_changes(before: Any, after: Any, answerable: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Questions whose first relevant chunk moved (None = not in the top 10)."""
    changes = []
    for example in answerable:
        old, new = first_gold_rank(before, example), first_gold_rank(after, example)
        if old != new:
            better = (new or TOP_K + 1) < (old or TOP_K + 1)
            changes.append(
                {"id": example["id"], "question": example["question"], "before": old, "after": new,
                 "change": "improved" if better else "worse"}
            )
    return changes


def evaluate(model: str, candidates: int) -> dict[str, Any]:
    from assistant.retrieval.reranker import FastEmbedCrossEncoder, RerankingRetriever

    chunks = chunk_policies(load_policies())
    make_semantic = semantic_factory(chunks)
    if make_semantic is None:
        raise RuntimeError("Semantic retriever unavailable; cannot compare.")
    semantic = make_semantic(RANKING_THRESHOLD)
    reranked = RerankingRetriever(semantic, FastEmbedCrossEncoder(model), candidates=candidates)

    result: dict[str, Any] = {
        "reranker_model": model,
        "candidates": max(candidates, TOP_K),
        "note": "Ranking measured on the top 10 (no threshold); the reranker reorders all 10 candidates.",
        "datasets": {},
    }
    for name, path in (("dev", DATASET_PATH), ("heldout", HELDOUT_PATH)):
        examples = load_gold(path)
        problems = validate_gold(examples, chunks)
        if problems:
            raise ValueError(f"Invalid gold labels in {path.name}:\n" + "\n".join(problems))
        answerable = [e for e in examples if e["relevant_chunk_ids"]]
        started = time.perf_counter()
        semantic_metrics = rank_metrics(semantic, answerable)
        semantic_seconds = time.perf_counter() - started
        started = time.perf_counter()
        reranked_metrics = rank_metrics(reranked, answerable)
        reranked_seconds = time.perf_counter() - started
        result["datasets"][name] = {
            "questions": len(answerable),
            "semantic": semantic_metrics,
            "semantic_reranker": reranked_metrics,
            "ms_per_query": {
                "semantic": 1000 * semantic_seconds / len(answerable),
                "semantic_reranker": 1000 * reranked_seconds / len(answerable),
            },
            "rank_changes": rank_changes(semantic, reranked, answerable),
        }
    return result


def _row(label: str, metrics: dict[str, Any]) -> str:
    k = metrics["at_k"]
    return (
        f"  {label:20s} MRR {metrics['mrr']:.3f}  Hit@1 {k['1']['hit']:.3f}  "
        f"Hit@3 {k['3']['hit']:.3f}  Hit@5 {k['5']['hit']:.3f}"
    )


def main() -> None:
    from assistant.config import load_config
    from assistant.retrieval.reranker import DEFAULT_CANDIDATES, DEFAULT_MODEL

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    config = load_config()["policy"].get("reranker") or {}
    result = evaluate(str(config.get("model") or DEFAULT_MODEL), int(config.get("candidates", DEFAULT_CANDIDATES)))

    print(f"Reranker: {result['reranker_model']}")
    for name, data in result["datasets"].items():
        print(f"\n== {name} ({data['questions']} answerable questions)")
        print(_row("(A) semantic", data["semantic"]))
        print(_row("(B) semantic+rerank", data["semantic_reranker"]))
        ms = data["ms_per_query"]
        print(f"  ms/query: {ms['semantic']:.1f} -> {ms['semantic_reranker']:.1f}")
        changes = data["rank_changes"]
        if not changes:
            print("  No rank changes.")
        for change in changes:
            print(
                f"  {change['change']:8s} {change['id']}: rank {change['before']} -> {change['after']}  "
                f"{change['question']}"
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\nWritten to {args.output}")


if __name__ == "__main__":
    main()
