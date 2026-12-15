"""End-to-end evaluation of the real assistant (live LLM; paced for the free tier; resumable).

Per question: route and tool selection, final status, answer correctness (gold numbers / required phrases /
forbidden phrases), retrieved-source check, and an automatic groundedness check (every number in the answer
must appear in the SQL result, the retrieved policy text, or the question).
Run: python evaluation/evaluate_e2e.py [--delay 6] [--limit N] [--fresh]
Output: evaluation/results/e2e_eval.json (cache: e2e_eval_cache.jsonl)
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

from assistant.orchestration.assistant import create_assistant  # noqa: E402
from assistant.orchestration.nodes import BUSY_MESSAGE, RATE_LIMIT_MESSAGE  # noqa: E402

DATASET = Path(__file__).with_name("e2e_eval.jsonl")
CHUNKS = ROOT / "data" / "processed" / "policy_chunks.jsonl"
RESULTS = ROOT / "evaluation" / "results"
CACHE = RESULTS / "e2e_eval_cache.jsonl"
OUT = RESULTS / "e2e_eval.json"
NUMBER = re.compile(r"\d[\d,]*\.?\d*")


def numbers(text: str) -> list[float]:
    values = []
    for token in NUMBER.findall(text):
        token = token.rstrip(".,").replace(",", "")
        try:
            values.append(float(token))
        except ValueError:
            pass
    return values


def close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.011, abs(b) * 0.01) if (a != int(a) or b != int(b)) else a == b


def norm_text(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", str(text).lower()).strip()


def gold_present(answer: str, gold_rows) -> bool:
    answer_numbers, answer_text = numbers(answer), norm_text(answer)
    for row in (gold_rows or [])[:3]:
        for value in row:
            if isinstance(value, (int, float)):
                if not any(close(a, float(value)) for a in answer_numbers):
                    return False
            elif norm_text(value) not in answer_text:
                return False
    return True


def grounded_numbers(result, chunk_text, question) -> tuple[bool, list[float]]:
    allowed = numbers(question)
    if result.sql:
        for row in result.sql.rows_preview:
            for value in row:
                if isinstance(value, (int, float)):
                    allowed.append(float(value))
        allowed.append(float(result.sql.row_count))
    for source in result.policy_sources:
        allowed += numbers(chunk_text.get(source.chunk_id, source.snippet))
    ungrounded = [n for n in numbers(result.answer) if not any(close(n, a) or (n < 1 and False) for a in allowed)]
    # derived rounded values (e.g. 4.09 from 4.0864) are covered by close(); anything else is flagged
    return not ungrounded, ungrounded


def score(item, result, chunk_text) -> dict:
    answer = result.answer or ""
    lowered = answer.lower()
    tools = sorted(result.tools_used)
    checks: dict[str, bool | None] = {
        "route": None if item["expected_route"] == "any" else result.route == item["expected_route"],
        "tools": None if item["expected_tools"] is None else tools == sorted(item["expected_tools"]),
        "status": result.status in item["expected_status"],
        "gold_values": gold_present(answer, item["gold_result"]) if item["category"] in ("sql", "both") else None,
        "required_phrases": all(p.lower() in lowered for p in item["answer_must_include"]) if item["answer_must_include"] else None,
        "required_any": any(p.lower() in lowered for p in item["answer_must_include_any"]) if item["answer_must_include_any"] else None,
        "forbidden_absent": not any(p.lower() in lowered for p in item["answer_must_not_include"]) if item["answer_must_not_include"] else None,
        "source_retrieved": any(s.chunk_id in item["expected_policy_chunks"] for s in result.policy_sources) if item["expected_policy_chunks"] else None,
    }
    grounded, ungrounded = grounded_numbers(result, chunk_text, item["question"])
    checks["grounded_numbers"] = grounded if item["category"] not in ("unanswerable", "missing") else None
    answer_ok = all(v is not False for k, v in checks.items() if k in ("gold_values", "required_phrases", "required_any", "forbidden_absent"))
    passed = all(v is not False for v in checks.values())
    return {"checks": checks, "answer_correct": answer_ok, "passed": passed, "ungrounded_numbers": ungrounded}


def ask(assistant, question):
    for wait in (20, 45, 90, None):
        result = assistant.answer(question)
        if result.status == "error" and result.answer in (RATE_LIMIT_MESSAGE, BUSY_MESSAGE) and wait:
            print(f"   LLM busy; waiting {wait}s")
            time.sleep(wait)
            continue
        return result
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=6.0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()

    items = [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        items = items[: args.limit]
    chunk_text = {}
    for line in CHUNKS.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        chunk_text[row["chunk_id"]] = row.get("text") or row.get("content", "")
    RESULTS.mkdir(exist_ok=True)
    done: dict[str, dict] = {}
    if CACHE.exists() and not args.fresh:
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["status"] != "error":
                done[r["id"]] = r
    elif CACHE.exists():
        CACHE.unlink()

    assistant, client = create_assistant()
    try:
        for i, item in enumerate(items, 1):
            if item["id"] in done:
                continue
            result = ask(assistant, item["question"])
            record = {"id": item["id"], "category": item["category"], "question": item["question"],
                      "status": result.status, "route": result.route, "route_confidence": result.route_confidence,
                      "tools": result.tools_used, "answer": result.answer, "latency_ms": result.latency_ms,
                      "sql": result.sql.query if result.sql else None,
                      "sources": [s.chunk_id for s in result.policy_sources]}
            if result.status != "error":
                record.update(score(item, result, chunk_text))
            done[item["id"]] = record
            with CACHE.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(items)}] {'PASS' if record.get('passed') else 'FAIL'} {item['category']:12s} {result.status:16s} {item['question'][:60]}")
            time.sleep(args.delay)
    finally:
        client.close()

    records = [done[i["id"]] for i in items if i["id"] in done]
    scored = [r for r in records if r["status"] != "error"]
    by_cat = {}
    for r in scored:
        by_cat.setdefault(r["category"], []).append(r)

    def rate(rows, key):
        vals = [r["checks"][key] for r in rows if r["checks"][key] is not None]
        return f"{sum(vals)}/{len(vals)}" if vals else "n/a"

    summary = {
        "questions": len(records), "excluded_llm_errors": len(records) - len(scored),
        "overall_pass": f"{sum(r['passed'] for r in scored)}/{len(scored)}",
        "route_accuracy": rate(scored, "route"), "tool_selection_accuracy": rate(scored, "tools"),
        "status_ok": rate(scored, "status"), "gold_values_present": rate(scored, "gold_values"),
        "source_retrieved": rate(scored, "source_retrieved"), "numbers_grounded": rate(scored, "grounded_numbers"),
        "answer_correct": f"{sum(r['answer_correct'] for r in scored)}/{len(scored)}",
        "mean_latency_s": round(sum(r["latency_ms"] for r in scored) / max(len(scored), 1) / 1000, 1),
        "by_category": {c: f"{sum(r['passed'] for r in rows)}/{len(rows)}" for c, rows in sorted(by_cat.items())},
        "failures": [{"id": r["id"], "question": r["question"], "status": r["status"], "route": r["route"],
                      "tools": r["tools"], "failed_checks": [k for k, v in r["checks"].items() if v is False],
                      "ungrounded": r["ungrounded_numbers"], "answer": r["answer"][:240]} for r in scored if not r["passed"]],
    }
    OUT.write_text(json.dumps({"summary": summary, "records": records}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "failures"}, indent=2))
    print(f"{len(summary['failures'])} failures listed in {OUT}")


if __name__ == "__main__":
    main()
