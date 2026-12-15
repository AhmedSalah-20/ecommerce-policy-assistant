import json
import sqlite3
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parents[1] / "evaluation"
ROOT = EVAL.parent


def load(name):
    return [json.loads(l) for l in (EVAL / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def test_sql_gold_queries_run_and_match_stored_results():
    db = ROOT / "data" / "processed" / "olist.db"
    if not db.exists():
        pytest.skip("database not built")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = load("sql_gold.jsonl")
    assert len([r for r in rows if r["answerable"]]) >= 40 and len([r for r in rows if not r["answerable"]]) >= 5
    for row in rows:
        if row["gold_sql"]:
            assert [list(x) for x in con.execute(row["gold_sql"]).fetchall()[:50]] == row["gold_result"], row["id"]


def test_e2e_set_is_balanced_and_references_real_chunks():
    rows = load("e2e_eval.jsonl")
    counts = {}
    for r in rows:
        counts[r["category"]] = counts.get(r["category"], 0) + 1
    assert 50 <= len(rows) <= 60
    assert counts == {"sql": 12, "policy": 12, "both": 10, "ambiguous": 6, "missing": 5, "unanswerable": 8}
    chunks = ROOT / "data" / "processed" / "policy_chunks.jsonl"
    if chunks.exists():
        ids = {json.loads(l)["chunk_id"] for l in chunks.read_text(encoding="utf-8").splitlines() if l.strip()}
        assert all(c in ids for r in rows for c in r["expected_policy_chunks"])
    assert len({r["id"] for r in rows}) == len(rows)


def test_e2e_scoring_helpers():
    from evaluation.evaluate_e2e import close, gold_present, numbers

    assert numbers("There are 96,478 delivered orders.") == [96478.0]
    assert gold_present("There are 96,478 delivered orders.", [[96478]])
    assert not gold_present("There are 96,000 delivered orders.", [[96478]])
    assert gold_present("The top category is Bed Bath Table with 9,417 orders", [["bed_bath_table", 9417]])
    assert close(4.09, 4.0864) and not close(5, 4.0864)
