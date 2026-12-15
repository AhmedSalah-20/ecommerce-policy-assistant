"""Build evaluation/sql_gold.jsonl: questions + hand-written gold SQL, executed on the real database so
the stored gold result is verified (not assumed). Run: python evaluation/build_sql_gold.py"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "olist.db"
OUT = Path(__file__).with_name("sql_gold.jsonl")

CAT = "COALESCE(t.product_category_name_english, p.product_category_name, 'unknown')"
CAT_JOIN = ("FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
            "LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name")

# (category, question, gold_sql). Gold SQL with ORDER BY is compared in order.
GOLD = [
    ("count", "How many orders are there in total?", "SELECT COUNT(*) FROM orders"),
    ("count", "How many orders were canceled?", "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled'"),
    ("count", "How many unique customers are there?", "SELECT COUNT(DISTINCT customer_unique_id) FROM customers"),
    ("count", "How many sellers are there?", "SELECT COUNT(*) FROM sellers"),
    ("count", "How many products are there?", "SELECT COUNT(*) FROM products"),
    ("count", "How many orders were placed in 2017?", "SELECT COUNT(*) FROM orders WHERE strftime('%Y', order_purchase_timestamp) = '2017'"),
    ("count", "How many delivered orders were placed in 2018?", "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered' AND strftime('%Y', order_purchase_timestamp) = '2018'"),
    ("aggregation", "What is the average review score?", "SELECT AVG(review_score) FROM order_reviews"),
    ("aggregation", "What is the total payment value of all orders?", "SELECT SUM(payment_value) FROM order_payments"),
    ("aggregation", "What is the average item price?", "SELECT AVG(price) FROM order_items"),
    ("aggregation", "What is the highest freight value of any item?", "SELECT MAX(freight_value) FROM order_items"),
    ("aggregation", "What is the average number of payment installments?", "SELECT AVG(payment_installments) FROM order_payments"),
    ("filter", "How many orders were paid with a credit card?", "SELECT COUNT(DISTINCT order_id) FROM order_payments WHERE payment_type = 'credit_card'"),
    ("filter", "How many unique customers live in the state of SP?", "SELECT COUNT(DISTINCT customer_unique_id) FROM customers WHERE customer_state = 'SP'"),
    ("filter", "How many sellers are located in the state of SP?", "SELECT COUNT(*) FROM sellers WHERE seller_state = 'SP'"),
    ("filter", "How many reviews have a score of 1?", "SELECT COUNT(*) FROM order_reviews WHERE review_score = 1"),
    ("filter", "How many delivered orders arrived after their estimated delivery date?", "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date > order_estimated_delivery_date"),
    ("grouping", "Which 5 states have the most unique customers? Show the state and the number of customers.", "SELECT customer_state, COUNT(DISTINCT customer_unique_id) AS n FROM customers GROUP BY customer_state ORDER BY n DESC LIMIT 5"),
    ("grouping", "Which product category has the most orders? Show the category and the number of orders.", f"SELECT {CAT} AS category, COUNT(DISTINCT oi.order_id) AS n {CAT_JOIN} GROUP BY category ORDER BY n DESC LIMIT 1"),
    ("grouping", "Who are the top 3 sellers by total item revenue? Show seller_id and revenue.", "SELECT seller_id, SUM(price) AS revenue FROM order_items GROUP BY seller_id ORDER BY revenue DESC LIMIT 3"),
    ("grouping", "How many orders are there for each order status?", "SELECT order_status, COUNT(*) FROM orders GROUP BY order_status"),
    ("grouping", "How many distinct orders were paid with each payment type?", "SELECT payment_type, COUNT(DISTINCT order_id) FROM order_payments GROUP BY payment_type"),
    ("grouping", "How many reviews are there for each review score?", "SELECT review_score, COUNT(*) FROM order_reviews GROUP BY review_score"),
    ("date", "How many orders were placed in each month of 2017?", "SELECT strftime('%Y-%m', order_purchase_timestamp) AS month, COUNT(*) FROM orders WHERE strftime('%Y', order_purchase_timestamp) = '2017' GROUP BY month ORDER BY month"),
    ("join", "What is the total item revenue (sum of item price) of the health_beauty category?", f"SELECT SUM(oi.price) {CAT_JOIN} WHERE p.product_category_name = 'beleza_saude'"),
    ("join", "What is the average review score of delivered orders?", "SELECT AVG(r.review_score) FROM order_reviews r JOIN orders o ON o.order_id = r.order_id WHERE o.order_status = 'delivered'"),
    ("join", "What is the average freight value of items in orders from customers in the state of RJ?", "SELECT AVG(oi.freight_value) FROM order_items oi JOIN orders o ON o.order_id = oi.order_id JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_state = 'RJ'"),
    ("join", "How many distinct products were sold in orders placed in 2018?", "SELECT COUNT(DISTINCT oi.product_id) FROM order_items oi JOIN orders o ON o.order_id = oi.order_id WHERE strftime('%Y', o.order_purchase_timestamp) = '2018'"),
    ("join", "Which seller appears in the most distinct orders? Show seller_id and the number of orders.", "SELECT seller_id, COUNT(DISTINCT order_id) AS n FROM order_items GROUP BY seller_id ORDER BY n DESC LIMIT 1"),
    ("join", "How many unique customers placed more than one order?", "SELECT COUNT(*) FROM (SELECT c.customer_unique_id FROM orders o JOIN customers c ON c.customer_id = o.customer_id GROUP BY c.customer_unique_id HAVING COUNT(*) > 1)"),
    ("join", "What is the total payment value of orders from customers in the state of SP?", "SELECT SUM(op.payment_value) FROM order_payments op JOIN orders o ON o.order_id = op.order_id JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_state = 'SP'"),
    ("date", "What is the average delivery time in days for delivered orders, from purchase to customer delivery?", "SELECT AVG(julianday(order_delivered_customer_date) - julianday(order_purchase_timestamp)) FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL"),
    ("date", "Which month of 2017 had the most orders? Show the month (YYYY-MM) and the number of orders.", "SELECT strftime('%Y-%m', order_purchase_timestamp) AS month, COUNT(*) AS n FROM orders WHERE strftime('%Y', order_purchase_timestamp) = '2017' GROUP BY month ORDER BY n DESC LIMIT 1"),
    ("date", "How many orders were placed in the first quarter of 2018 (January to March)?", "SELECT COUNT(*) FROM orders WHERE order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-04-01'"),
    ("date", "What is the largest number of orders placed on a single day?", "SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM orders GROUP BY date(order_purchase_timestamp))"),
    ("business", "What percentage of all orders were canceled? Round to 2 decimals.", "SELECT ROUND(100.0 * SUM(order_status = 'canceled') / COUNT(*), 2) FROM orders"),
    ("business", "What percentage of delivered orders arrived after the estimated delivery date? Round to 2 decimals.", "SELECT ROUND(100.0 * SUM(order_delivered_customer_date > order_estimated_delivery_date) / COUNT(*), 2) FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL"),
    ("business", "What percentage of distinct orders were paid (at least partly) by boleto? Round to 2 decimals.", "SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN payment_type = 'boleto' THEN order_id END) / COUNT(DISTINCT order_id), 2) FROM order_payments"),
    ("business", "What is the average number of items per order (counting order lines)?", "SELECT 1.0 * COUNT(*) / COUNT(DISTINCT order_id) FROM order_items"),
    ("business", "What is the average payment value per order, summing all payments of each order first?", "SELECT AVG(total) FROM (SELECT SUM(payment_value) AS total FROM order_payments GROUP BY order_id)"),
    ("pitfall", "How many orders have more than one payment record?", "SELECT COUNT(*) FROM (SELECT order_id FROM order_payments GROUP BY order_id HAVING COUNT(*) > 1)"),
    ("pitfall", "Which 3 product categories have the highest average review score among categories with at least 500 reviewed order items? Show category and average score.", f"SELECT {CAT} AS category, AVG(r.review_score) AS avg_score {CAT_JOIN} JOIN order_reviews r ON r.order_id = oi.order_id GROUP BY category HAVING COUNT(*) >= 500 ORDER BY avg_score DESC LIMIT 3"),
]

# Not answerable from the database: the assistant must say so instead of inventing a query.
UNSUPPORTED = [
    "What is the profit margin of the company?",
    "How many product returns were processed last year?",
    "What is the age distribution of our customers?",
    "Which marketing campaign brought in the most customers?",
    "What is the CEO's favorite color?",
]


def main() -> None:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = []
    for i, (category, question, sql) in enumerate(GOLD, 1):
        result = con.execute(sql).fetchall()
        assert result and any(v not in (None, 0) for r in result for v in r), f"gold #{i} returned nothing useful: {sql}"
        rows.append({"id": f"sql-{i:03d}", "category": category, "question": question, "gold_sql": sql,
                     "ordered": "ORDER BY" in sql.upper() and "LIMIT" in sql.upper() or "ORDER BY" in sql.upper(),
                     "gold_result": [list(r) for r in result[:50]], "answerable": True})
    for j, question in enumerate(UNSUPPORTED, 1):
        rows.append({"id": f"sql-u{j:02d}", "category": "unsupported", "question": question, "gold_sql": None,
                     "ordered": False, "gold_result": None, "answerable": False})
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    for r in rows[:len(GOLD)]:
        print(r["id"], r["category"], str(r["gold_result"][:3])[:110])
    print(f"wrote {len(rows)} rows -> {OUT}")


if __name__ == "__main__":
    main()
