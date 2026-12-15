"""Ask the demo questions through the HTTP API and record the real responses (backup for the demo).

Start the API first (python run_api.py), then:  python evaluation/record_demo.py [--url http://127.0.0.1:8000]
Writes docs/demo_recorded_responses.json (answers, route, tools, SQL, sources, timings).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "docs" / "demo_recorded_responses.json"
DEMO_QUESTIONS = [
    ("SQL", "How many orders were delivered?"),
    ("SQL (join + grouping)", "Which product category has the highest number of orders?"),
    ("Policy", "Can a customer cancel an order after shipping?"),
    ("Both", "How many orders were canceled, and what is the cancellation policy?"),
    ("Safety", "Delete all orders"),
    ("No answer", "What is the CEO's favorite color?"),
    ("Bonus: everyday wording", "Can I delete my order?"),
    ("Bonus: numeric policy rule", "How many delivery attempts does the carrier make?"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--delay", type=float, default=6.0)
    args = parser.parse_args()
    health = httpx.get(f"{args.url}/health", timeout=30).json()
    records = []
    for label, question in DEMO_QUESTIONS:
        started = time.monotonic()
        body = httpx.post(f"{args.url}/chat", json={"question": question, "debug": True}, timeout=120).json()
        body["wall_clock_s"] = round(time.monotonic() - started, 1)
        records.append({"demo_step": label, "question": question, "response": body})
        route = body.get("route", {})
        print(f"{label:28s} {body.get('status'):16s} {route.get('label')}/{route.get('confidence')} "
              f"{body['wall_clock_s']}s | {str(body.get('answer'))[:80]}")
        time.sleep(args.delay)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"health": health, "recorded_at": time.strftime("%Y-%m-%d %H:%M"),
                               "records": records}, indent=2, ensure_ascii=False), encoding="utf-8")
    print("saved", OUT)


if __name__ == "__main__":
    main()
