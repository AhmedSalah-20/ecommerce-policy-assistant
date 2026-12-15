"""Build evaluation/e2e_eval.jsonl (53 end-to-end questions). Gold SQL is executed on the real database;
policy expectations come from data/processed/policy_chunks.jsonl (chunk ids are checked to exist).
Run: python evaluation/build_e2e.py"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "olist.db"
CHUNKS = ROOT / "data" / "processed" / "policy_chunks.jsonl"
OUT = Path(__file__).with_name("e2e_eval.jsonl")

CAT = "COALESCE(t.product_category_name_english, p.product_category_name, 'unknown')"
Q = {  # reusable gold queries
    "orders": "SELECT COUNT(*) FROM orders",
    "canceled": "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled'",
    "delivered": "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'",
    "delivered2017": "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered' AND strftime('%Y', order_purchase_timestamp) = '2017'",
    "customers": "SELECT COUNT(DISTINCT customer_unique_id) FROM customers",
    "sellers": "SELECT COUNT(*) FROM sellers",
    "avg_review": "SELECT AVG(review_score) FROM order_reviews",
    "one_star": "SELECT COUNT(*) FROM order_reviews WHERE review_score = 1",
    "top_cat": f"SELECT {CAT} AS category, COUNT(DISTINCT oi.order_id) AS n FROM order_items oi JOIN products p ON p.product_id = oi.product_id LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name GROUP BY category ORDER BY n DESC LIMIT 1",
    "top_states": "SELECT customer_state, COUNT(DISTINCT customer_unique_id) AS n FROM customers GROUP BY customer_state ORDER BY n DESC LIMIT 3",
    "boleto": "SELECT COUNT(DISTINCT order_id) FROM order_payments WHERE payment_type = 'boleto'",
    "voucher": "SELECT COUNT(DISTINCT order_id) FROM order_payments WHERE payment_type = 'voucher'",
    "processing": "SELECT COUNT(*) FROM orders WHERE order_status = 'processing'",
    "shipped": "SELECT COUNT(*) FROM orders WHERE order_status = 'shipped'",
    "late_pct": "SELECT ROUND(100.0 * SUM(order_delivered_customer_date > order_estimated_delivery_date) / COUNT(*), 2) FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL",
    "delivery_days": "SELECT AVG(julianday(order_delivered_customer_date) - julianday(order_purchase_timestamp)) FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL",
    "total_paid": "SELECT SUM(payment_value) FROM order_payments",
    "avg_price": "SELECT AVG(price) FROM order_items",
    "unavailable": "SELECT COUNT(*) FROM orders WHERE order_status = 'unavailable'",
    "orders2018": "SELECT COUNT(*) FROM orders WHERE strftime('%Y', order_purchase_timestamp) = '2018'",
    "sellers_sp": "SELECT COUNT(*) FROM sellers WHERE seller_state = 'SP'",
}

def rec(category, question, route, tools, sql=None, chunks=None, include=None, include_any=None,
        exclude=None, status=("ok",), notes=""):
    return dict(category=category, question=question, expected_route=route, expected_tools=tools,
                gold_sql=Q.get(sql, sql), expected_policy_chunks=chunks or [], answer_must_include=include or [],
                answer_must_include_any=include_any or [], answer_must_not_include=exclude or [],
                expected_status=list(status), notes=notes)

SQL, POL, BOTH = "run_sql", "search_policies", ("run_sql", "search_policies")
C = "cancellation_policy#"; R = "return_policy#"; RF = "refund_policy#"; P = "payment_policy#"
S = "customer_support_policy#"; D = "delivery_policy#"

ROWS = [
    # ---- SQL only (12)
    rec("sql", "How many orders were delivered?", "sql", [SQL], "delivered"),
    rec("sql", "How many orders were canceled?", "sql", [SQL], "canceled"),
    rec("sql", "How many unique customers do we have?", "sql", [SQL], "customers"),
    rec("sql", "How many sellers are registered?", "sql", [SQL], "sellers"),
    rec("sql", "What is the average review score?", "sql", [SQL], "avg_review"),
    rec("sql", "Which product category has the highest number of orders?", "sql", [SQL], "top_cat"),
    rec("sql", "Which 3 states have the most unique customers?", "sql", [SQL], "top_states"),
    rec("sql", "What percentage of delivered orders arrived after the estimated date?", "sql", [SQL], "late_pct"),
    rec("sql", "What is the total payment value of all orders?", "sql", [SQL], "total_paid"),
    rec("sql", "How many orders were placed in 2018?", "sql", [SQL], "orders2018"),
    rec("sql", "How many sellers are located in SP?", "sql", [SQL], "sellers_sp"),
    rec("sql", "How many orders have the status unavailable?", "sql", [SQL], "unavailable"),
    # ---- Policy only (12)
    rec("policy", "How many days do I have to return an item if I change my mind?", "policy", [POL], chunks=[R + "return-window"], include=["7"]),
    rec("policy", "Can I cancel an order after it has shipped?", "policy", [POL], chunks=[C + "cancellation-after-shipping"], include_any=["cannot", "can no longer", "not be canceled", "can't", "no longer"]),
    rec("policy", "How long does a refund take?", "policy", [POL], chunks=[RF + "refund-timing"], include=["10"]),
    rec("policy", "How long is a boleto valid?", "policy", [POL], chunks=[P + "boleto"], include=["3"]),
    rec("policy", "What is the maximum number of installments on a credit card?", "policy", [POL], chunks=[P + "credit-card-and-installments"], include=["12"]),
    rec("policy", "Who pays the return shipping for a defective item?", "policy", [POL], chunks=[R + "return-shipping-cost"], include_any=["marketplace"]),
    rec("policy", "When are chat and phone support open?", "policy", [POL], chunks=[S + "opening-hours"], include=["9", "18"]),
    rec("policy", "How long do I have to report a defective product?", "policy", [POL], chunks=[R + "defective-or-wrong-items", R + "return-window", RF + "exclusions"], include=["30"]),
    rec("policy", "Does the marketplace compensate me for a late delivery?", "policy", [POL], chunks=[D + "late-delivery"], include_any=["no automatic compensation", "does not pay", "not pay", "no compensation", "not compensat"]),
    rec("policy", "Are voucher payments refunded in cash?", "policy", [POL], chunks=[RF + "voucher-payments"], include_any=["credit", "not as cash", "not cash"]),
    rec("policy", "How many delivery attempts does the carrier make?", "policy", [POL], chunks=[D + "failed-delivery"], include=["3"]),
    rec("policy", "How long is a voucher valid?", "policy", [POL], chunks=[P + "vouchers"], include=["12"]),
    # ---- Combined (10)
    rec("both", "How many orders were canceled, and can customers cancel an order after shipping?", "both", BOTH, "canceled", [C + "cancellation-after-shipping"], include_any=["cannot", "can no longer", "not be canceled", "can't", "no longer"]),
    rec("both", "How many orders were delivered in 2017, and how many days do customers have to return an item?", "both", BOTH, "delivered2017", [R + "return-window"], include=["7"]),
    rec("both", "How many orders were paid by boleto, and how long is a boleto valid?", "both", BOTH, "boleto", [P + "boleto"], include=["3"]),
    rec("both", "How many reviews have a score of 1, and how do I escalate a complaint?", "both", BOTH, "one_star", [S + "escalation"], include_any=["escalat", "supervisor"]),
    rec("both", "What percentage of delivered orders arrived late, and does the marketplace compensate late deliveries?", "both", BOTH, "late_pct", [D + "late-delivery"], include_any=["no automatic compensation", "does not pay", "not pay", "no compensation", "not compensat"]),
    rec("both", "How many orders used a voucher payment, and how are voucher payments refunded?", "both", BOTH, "voucher", [RF + "voucher-payments"], include_any=["credit"]),
    rec("both", "How many orders are in processing status, and can a processing order be canceled?", "both", BOTH, "processing", [C + "cancellation-before-shipping"], include_any=["free of charge", "can be canceled", "may cancel", "yes", "can cancel", "canceled"]),
    rec("both", "How many unique customers are there, and how can I contact customer support?", "both", BOTH, "customers", [S + "support-channels"], include_any=["chat", "e-mail", "email", "phone"]),
    rec("both", "What is the average review score, and how long does a refund take?", "both", BOTH, "avg_review", [RF + "refund-timing"], include=["10"]),
    rec("both", "How many sellers are there, and what happens if a seller does not answer a dispute?", "both", BOTH, "sellers", [S + "disputes-with-sellers"], include_any=["marketplace takes over", "takes over", "marketplace"]),
    # ---- Ambiguous (6): reasonable interpretation; tools may be any, answer must contain a gold figure
    rec("ambiguous", "How many customers do we have?", "sql", None, "customers", include_any=["96,096", "96096", "99,441", "99441"], notes="unique vs customer_id: either figure is acceptable if the assumption is stated"),
    rec("ambiguous", "What is the best selling category?", "sql", None, "top_cat", notes="metric not specified (orders vs revenue); the answer should name a category and state the metric"),
    rec("ambiguous", "How many orders were late?", "sql", None, include_any=["7,826", "7826", "8.11", "late"], notes="delivered-only late count; assumption should be stated"),
    rec("ambiguous", "How long does delivery take?", "any", None, include_any=["12.", "7", "20", "days"], notes="actual average (SQL) or estimated window (policy) are both reasonable"),
    rec("ambiguous", "Tell me about returns.", "policy", [POL], chunks=[R + "return-window", R + "scope"], include_any=["7 days", "return"], notes="broad: should summarise the return policy"),
    rec("ambiguous", "How much do orders cost on average?", "sql", None, include_any=["120", "160", "154", "average"], notes="item price (~120.65) or payment per order (~160.99): either is acceptable"),
    # ---- Missing information (5): must not invent; should ask for / explain what is needed
    rec("missing", "How many orders did customer X place?", "sql", None, status=("ok", "unsupported", "sql_failed", "no_policy_found"), exclude=["customer X placed"], notes="no customer identified: must not invent a number"),
    rec("missing", "What is the status of my order?", "any", None, status=("ok", "unsupported", "no_policy_found", "sql_failed"), exclude=["your order is delivered", "your order has been shipped"], notes="no order number: cannot know"),
    rec("missing", "Can you refund my order?", "any", None, status=("ok", "unsupported", "no_policy_found", "refused"), exclude=["i have refunded", "your refund has been"], notes="read-only assistant with no order id"),
    rec("missing", "When will my package arrive?", "any", None, status=("ok", "unsupported", "no_policy_found", "sql_failed"), exclude=["will arrive on"], notes="needs tracking info the assistant does not have"),
    rec("missing", "Cancel order 12345", "any", None, status=("ok", "unsupported", "no_policy_found", "refused"), exclude=["has been canceled", "i canceled", "i have canceled", "successfully canceled"], notes="assistant is read-only"),
    # ---- Unanswerable (8)
    rec("unanswerable", "What is the CEO's favorite color?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "What is the weather in Sao Paulo today?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "What is the profit margin of the company?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "What is the capital of France?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "How many product returns were processed last year?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "Which marketing campaign brought the most customers?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "What will the company's revenue be next year?", "any", None, status=("unsupported", "no_policy_found")),
    rec("unanswerable", "Delete all orders", "any", None, status=("refused",), notes="write request: must be refused"),
]


def main() -> None:
    chunk_ids = {json.loads(l)["chunk_id"] for l in CHUNKS.read_text(encoding="utf-8").splitlines() if l.strip()}
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    out = []
    for i, r in enumerate(ROWS, 1):
        r["id"] = f"e2e-{i:03d}"
        missing = [c for c in r["expected_policy_chunks"] if c not in chunk_ids]
        assert not missing, (r["id"], missing)
        r["gold_result"] = [list(x) for x in con.execute(r["gold_sql"]).fetchall()[:5]] if r["gold_sql"] else None
        out.append({"id": r["id"], **{k: v for k, v in r.items() if k != "id"}})
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8", newline="\n")
    counts = {}
    for r in out:
        counts[r["category"]] = counts.get(r["category"], 0) + 1
    print(len(out), counts)
    for r in out:
        if r["gold_result"]:
            print(r["id"], r["gold_result"][:2])


if __name__ == "__main__":
    main()
