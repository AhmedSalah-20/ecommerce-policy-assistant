"""Text-to-SQL evaluation on evaluation/sql_gold.jsonl (live LLM; paced for the free tier, resumable).

Pipeline under test = the assistant's own: generate -> run_sql -> up to MAX_REPAIRS repairs.
Run: python evaluation/evaluate_sql.py [--delay 5] [--limit N] [--fresh]
Output: evaluation/results/sql_eval.json (cache: evaluation/results/sql_eval_cache.jsonl)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from assistant.config import load_config  # noqa: E402
from assistant.langchain.model_factory import create_llm_client  # noqa: E402
from assistant.llm.client import LLMError  # noqa: E402
from assistant.mcp_server.tools import create_tool_handlers  # noqa: E402
from assistant.orchestration.nodes import MAX_REPAIRS  # noqa: E402
from assistant.text2sql.generator import SQLGenerator, build_schema_text  # noqa: E402
from evaluation.result_compare import results_match  # noqa: E402

GOLD = Path(__file__).with_name("sql_gold.jsonl")
RESULTS = ROOT / "evaluation" / "results"
CACHE = RESULTS / "sql_eval_cache.jsonl"
OUT = RESULTS / "sql_eval.json"


def normalize_sql(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip().rstrip(";")).lower()


def call_with_retry(fn, waits=(20, 45, 90)):
    for attempt in range(len(waits) + 1):
        try:
            return fn()
        except LLMError as error:
            if attempt == len(waits) or not error.retryable:
                raise
            print(f"   LLM busy ({type(error).__name__}); waiting {waits[attempt]}s")
            time.sleep(waits[attempt])


def run_question(item, generator, backend):
    record = {"id": item["id"], "question": item["question"], "category": item["category"],
              "answerable": item["answerable"], "generated_sql": None, "status": None, "attempts": 0,
              "executed": False, "correct": False, "exact_match": False, "error": None}
    try:
        generation = call_with_retry(lambda: generator.generate(item["question"]))
        if generation.status == "unsupported":
            record["status"] = "unsupported"
            return record
        sql, result = generation.sql, None
        for attempt in range(1, MAX_REPAIRS + 2):
            record["attempts"] = attempt
            record["generated_sql"] = sql
            result = backend.run_sql(sql)
            if "error" not in result:
                break
            record["error"] = f"{result['error'].get('type')}: {result['error'].get('message')}"
            if attempt == MAX_REPAIRS + 1:
                break
            repaired = call_with_retry(lambda: generator.repair(item["question"], sql, record["error"]))
            if repaired.status == "unsupported":
                record["status"] = "unsupported_after_repair"
                return record
            sql = repaired.sql
        if "error" in result:
            record["status"] = "failed"
            return record
        record["status"], record["executed"], record["error"] = "ok", True, None
        if item["answerable"]:
            record["correct"] = results_match(result["rows"], item["gold_result"], item["ordered"])
            record["exact_match"] = normalize_sql(sql) == normalize_sql(item["gold_sql"])
            if not record["correct"]:
                record["got_rows"] = result["rows"][:5]
                record["gold_rows"] = item["gold_result"][:5]
    except LLMError as error:
        record["status"], record["error"] = "llm_error", str(error)[:200]
    return record


def summarize(records):
    answerable = [r for r in records if r["answerable"]]
    unsupported = [r for r in records if not r["answerable"]]
    llm_errors = [r for r in records if r["status"] == "llm_error"]
    scored = [r for r in answerable if r["status"] != "llm_error"]
    n = len(scored) or 1
    repaired = [r for r in scored if r["attempts"] > 1]
    by_category: dict[str, list[int]] = {}
    for r in scored:
        by_category.setdefault(r["category"], []).append(int(r["correct"]))
    return {
        "answerable_scored": len(scored), "llm_errors_excluded": len(llm_errors),
        "execution_success_rate": sum(r["executed"] for r in scored) / n,
        "result_correctness": sum(r["correct"] for r in scored) / n,
        "exact_match": sum(r["exact_match"] for r in scored) / n,
        "needed_repair": len(repaired),
        "repaired_successfully": sum(r["executed"] for r in repaired),
        "ended_in_failure": sum(r["status"] == "failed" for r in scored),
        "wrongly_declared_unsupported": sum(r["status"] in ("unsupported", "unsupported_after_repair") for r in scored),
        "correctness_by_category": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_category.items())},
        "unanswerable_total": len(unsupported),
        "unanswerable_flagged_unsupported": sum(r["status"] in ("unsupported", "unsupported_after_repair") for r in unsupported),
        "unanswerable_hallucinated_sql": [r["question"] for r in unsupported if r["executed"] or r["status"] == "failed"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=5.0, help="seconds between LLM questions (free tier: 15/min)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--fresh", action="store_true", help="ignore the cache")
    args = parser.parse_args()

    items = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit:
        items = items[: args.limit]
    RESULTS.mkdir(exist_ok=True)
    done = {}
    if CACHE.exists() and not args.fresh:
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["status"] != "llm_error":
                done[r["id"]] = r
    elif CACHE.exists():
        CACHE.unlink()

    config = load_config()
    backend = create_tool_handlers(config)
    generator = SQLGenerator(create_llm_client(config), build_schema_text(backend))
    for i, item in enumerate(items, 1):
        if item["id"] in done:
            continue
        record = run_question(item, generator, backend)
        done[item["id"]] = record
        with CACHE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
        flag = "OK " if record["correct"] else ("-- " if not item["answerable"] and record["status"] == "unsupported" else "BAD")
        print(f"[{i}/{len(items)}] {flag} {record['status']:12s} att={record['attempts']} {item['question'][:70]}")
        time.sleep(args.delay)

    records = [done[item["id"]] for item in items if item["id"] in done]
    summary = summarize(records)
    OUT.write_text(json.dumps({"model": config.get("llm", {}).get("model"), "summary": summary, "records": records},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
