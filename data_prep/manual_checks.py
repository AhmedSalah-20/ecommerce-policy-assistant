"""Phase 2 manual check: 10 queries computed with SQL (olist.db) and with pandas (raw CSV)."""
import math
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
conn = sqlite3.connect(f"file:{ROOT / 'data' / 'processed' / 'olist.db'}?mode=ro", uri=True)


def csv(name):
    return pd.read_csv(RAW / name)


def sql_value(query):
    return conn.execute(query).fetchone()[0]


def sql_dict(query):
    return dict(conn.execute(query).fetchall())


def compare(label, from_sql, from_pandas):
    if isinstance(from_sql, float):
        ok = math.isclose(from_sql, float(from_pandas), rel_tol=1e-9)
    else:
        ok = from_sql == from_pandas
    print(f"[{'OK  ' if ok else 'FAIL'}] {label}")
    if not ok:
        print("   sql   :", from_sql)
        print("   pandas:", from_pandas)


orders = csv("olist_orders_dataset.csv")
items = csv("olist_order_items_dataset.csv")
payments = csv("olist_order_payments_dataset.csv")
reviews = csv("olist_order_reviews_dataset.csv")
customers = csv("olist_customers_dataset.csv")
products = csv("olist_products_dataset.csv")
sellers = csv("olist_sellers_dataset.csv")

# 1. orders per status
compare("1. orders per status",
        sql_dict("SELECT order_status, COUNT(*) FROM orders GROUP BY 1"),
        orders["order_status"].value_counts().to_dict())

# 2. payments per type
compare("2. payments per payment_type",
        sql_dict("SELECT payment_type, COUNT(*) FROM order_payments GROUP BY 1"),
        payments["payment_type"].value_counts().to_dict())

# 3. reviews per score
compare("3. reviews per review_score",
        sql_dict("SELECT review_score, COUNT(*) FROM order_reviews GROUP BY 1"),
        reviews["review_score"].value_counts().to_dict())

# 4. total price
compare("4. SUM(price)", sql_value("SELECT SUM(price) FROM order_items"), items["price"].sum())

# 5. total freight
compare("5. SUM(freight_value)", sql_value("SELECT SUM(freight_value) FROM order_items"),
        items["freight_value"].sum())

# 6. total payment value
compare("6. SUM(payment_value)", sql_value("SELECT SUM(payment_value) FROM order_payments"),
        payments["payment_value"].sum())

# 7. average review score
compare("7. AVG(review_score)", sql_value("SELECT AVG(review_score) FROM order_reviews"),
        reviews["review_score"].mean())

# 8. customers per state
compare("8. customers per state",
        sql_dict("SELECT customer_state, COUNT(*) FROM customers GROUP BY 1"),
        customers["customer_state"].value_counts().to_dict())

# 9. late delivered orders (tests the ISO date conversion)
delivered = orders[orders["order_status"] == "delivered"].dropna(subset=["order_delivered_customer_date"])
late = (pd.to_datetime(delivered["order_delivered_customer_date"])
        > pd.to_datetime(delivered["order_estimated_delivery_date"])).sum()
compare("9. delivered late",
        sql_value("SELECT COUNT(*) FROM orders WHERE order_status = 'delivered' "
                  "AND order_delivered_customer_date IS NOT NULL "
                  "AND order_delivered_customer_date > order_estimated_delivery_date"),
        int(late))

# 10. products per category (NULL category excluded)
compare("10. products per category",
        sql_dict("SELECT product_category_name, COUNT(*) FROM products "
                 "WHERE product_category_name IS NOT NULL GROUP BY 1"),
        products["product_category_name"].value_counts().to_dict())

conn.close()