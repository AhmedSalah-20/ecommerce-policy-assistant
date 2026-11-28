"""Phase 2: build data/processed/olist.db from the Olist CSV files.

Usage (from the project root):
    python data_prep/build_database.py

Steps (README 6.4): load -> clean -> create schema -> load with foreign keys ON
-> validate -> build report. The DB is built in a temporary file and only
moved to its final name if every check passes.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# The 2 categories used by products but missing from the translation file (README 5.4).
MISSING_CATEGORIES = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_preparers",
}

# One entry per table, in load order (parents first).
# csv: file name | rename: CSV column -> DB column | strip: text columns to strip
# dates: -> ISO text | reals: -> REAL | ints: -> INTEGER | rows: expected CSV rows (README 5.1)
TABLES = {
    "category_translation": dict(
        csv="product_category_name_translation.csv", rows=71,
        strip=["product_category_name", "product_category_name_english"]),
    "customers": dict(
        csv="olist_customers_dataset.csv", rows=99441,
        strip=["customer_city", "customer_state"]),
    "sellers": dict(
        csv="olist_sellers_dataset.csv", rows=3095,
        strip=["seller_city", "seller_state"]),
    "products": dict(
        csv="olist_products_dataset.csv", rows=32951,
        rename={"product_name_lenght": "product_name_length",
                "product_description_lenght": "product_description_length"},
        strip=["product_category_name"],
        ints=["product_name_length", "product_description_length", "product_photos_qty"],
        reals=["product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]),
    "orders": dict(
        csv="olist_orders_dataset.csv", rows=99441,
        strip=["order_status"],
        dates=["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"]),
    "order_items": dict(
        csv="olist_order_items_dataset.csv", rows=112650,
        dates=["shipping_limit_date"], ints=["order_item_id"], reals=["price", "freight_value"]),
    "order_payments": dict(
        csv="olist_order_payments_dataset.csv", rows=103886,
        strip=["payment_type"],
        ints=["payment_sequential", "payment_installments"], reals=["payment_value"]),
    "order_reviews": dict(
        csv="olist_order_reviews_dataset.csv", rows=99224,
        dates=["review_creation_date", "review_answer_timestamp"], ints=["review_score"]),
}

# Sanity queries with the values verified in Phase 1 (README 5.4).
SANITY_CHECKS = [
    ("delivered orders", "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered'", 96478),
    ("canceled orders", "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled'", 625),
    ("distinct customers (customer_unique_id)",
     "SELECT COUNT(DISTINCT customer_unique_id) FROM customers", 96096),
    ("orders without any order item",
     "SELECT COUNT(*) FROM orders o LEFT JOIN order_items i ON i.order_id = o.order_id "
     "WHERE i.order_id IS NULL", 775),
    ("delivered orders with NULL delivery date",
     "SELECT COUNT(*) FROM orders WHERE order_status = 'delivered' "
     "AND order_delivered_customer_date IS NULL", 8),
    ("products without category",
     "SELECT COUNT(*) FROM products WHERE product_category_name IS NULL", 610),
    ("orders with more than one review",
     "SELECT COUNT(*) FROM (SELECT order_id FROM order_reviews "
     "GROUP BY order_id HAVING COUNT(*) > 1)", 547),
    ("category_translation rows (71 + 2 added)",
     "SELECT COUNT(*) FROM category_translation", 73),
    ("review_score = 5", "SELECT COUNT(*) FROM order_reviews WHERE review_score = 5", 57328),
]

report: list[str] = []
failures: list[str] = []


def log(message: str = "") -> None:
    print(message)
    report.append(message)


def check(label: str, ok: bool, detail: str = "") -> None:
    status = "OK  " if ok else "FAIL"
    log(f"[{status}] {label}" + (f" ({detail})" if detail else ""))
    if not ok:
        failures.append(label)


def read_and_clean(name: str, spec: dict, raw_dir: Path) -> tuple[pd.DataFrame, int, int]:
    """Read one CSV and clean it. Returns (dataframe, csv_rows, dropped_duplicates)."""
    # All columns as strings first: avoids numeric inference on IDs and zip prefixes.
    df = pd.read_csv(raw_dir / spec["csv"], dtype=str, keep_default_na=False, na_values=[""])
    csv_rows = len(df)

    df = df.rename(columns=spec.get("rename", {}))

    for col in spec.get("strip", []):
        df[col] = df[col].str.strip()

    for col in spec.get("dates", []):
        # strict format: raises a clear error if a date does not parse
        df[col] = pd.to_datetime(df[col], format=DATE_FORMAT).dt.strftime(DATE_FORMAT)

    for col in spec.get("reals", []):
        df[col] = pd.to_numeric(df[col]).astype(float)

    for col in spec.get("ints", []):
        df[col] = pd.to_numeric(df[col]).astype("Int64")

    before = len(df)
    df = df.drop_duplicates()  # exact duplicate rows only (README 6.4, step 4)
    return df, csv_rows, before - len(df)


def insert_dataframe(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    """Insert rows using the column order of the real table (so no column is invented)."""
    db_columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
    missing = [c for c in db_columns if c not in df.columns]
    if missing:
        raise ValueError(f"{table}: columns missing in CSV data: {missing}")
    df = df[db_columns].astype(object)
    df = df.where(df.notna(), None)  # NaN / pd.NA / NaT -> NULL
    placeholders = ", ".join("?" for _ in db_columns)
    sql = f"INSERT INTO {table} ({', '.join(db_columns)}) VALUES ({placeholders})"
    conn.executemany(sql, df.itertuples(index=False, name=None))
    return len(df)


def build(raw_dir: Path, db_path: Path, schema_path: Path) -> Path:
    tmp_path = db_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    # ---- 1. Load and clean every CSV ----
    log("== 1. Load and clean CSV files ==")
    frames: dict[str, pd.DataFrame] = {}
    for table, spec in TABLES.items():
        df, csv_rows, dropped = read_and_clean(table, spec, raw_dir)
        frames[table] = df
        spec["csv_rows"], spec["dropped"] = csv_rows, dropped
        log(f"{table:22s} csv_rows={csv_rows:>7,}  exact_duplicates_dropped={dropped}")

    # ---- 2. Missing categories (README 6.4, step 6b) ----
    log("\n== 2. Missing categories ==")
    known = set(frames["category_translation"]["product_category_name"])
    used = set(frames["products"]["product_category_name"].dropna())
    missing = sorted(used - known)
    unexpected = [c for c in missing if c not in MISSING_CATEGORIES]
    check("only the 2 known categories are missing from the translation file",
          not unexpected, f"missing={missing}")
    if unexpected:
        raise SystemExit("Unexpected missing categories: " + ", ".join(unexpected))
    extra = pd.DataFrame(
        [{"product_category_name": c, "product_category_name_english": MISSING_CATEGORIES[c]}
         for c in missing])
    frames["category_translation"] = pd.concat(
        [frames["category_translation"], extra], ignore_index=True)
    for c in missing:
        log(f"added to category_translation: {c} -> {MISSING_CATEGORIES[c]}")

    # ---- 3. Create schema and load with foreign keys ON ----
    log("\n== 3. Create schema and load data (foreign_keys = ON) ==")
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        for table in TABLES:
            with conn:  # one transaction per table
                n = insert_dataframe(conn, table, frames[table])
            log(f"loaded {table:22s} {n:>7,} rows")

        # ---- 4. Validation ----
        log("\n== 4. Validation ==")
        for table, spec in TABLES.items():
            in_db = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            expected = spec["csv_rows"] - spec["dropped"] + (len(missing) if table == "category_translation" else 0)
            check(f"{table}: rows in DB match CSV (minus drops)", in_db == expected,
                  f"db={in_db}, expected={expected}")
            check(f"{table}: CSV rows match README 5.1", spec["csv_rows"] == spec["rows"],
                  f"csv={spec['csv_rows']}, readme={spec['rows']}")

        fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        check("foreign key check", not fk_violations, f"{len(fk_violations)} violations")
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        check("integrity check", integrity == "ok", integrity)

        log("\n== 5. Sanity queries (values verified in Phase 1) ==")
        for label, sql, expected in SANITY_CHECKS:
            value = conn.execute(sql).fetchone()[0]
            check(label, value == expected, f"got={value}, expected={expected}")

        low, high = conn.execute(
            "SELECT MIN(order_purchase_timestamp), MAX(order_purchase_timestamp) FROM orders").fetchone()
        log(f"order_purchase_timestamp range: {low} -> {high}")
        conn.execute("ANALYZE")
        conn.commit()
    finally:
        conn.close()

    return tmp_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Olist SQLite database.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--db-path", type=Path, default=ROOT / "data" / "processed" / "olist.db")
    parser.add_argument("--schema", type=Path, default=ROOT / "data_prep" / "schema.sql")
    args = parser.parse_args()

    args.db_path.parent.mkdir(parents=True, exist_ok=True)
    report_path = args.db_path.parent / "build_report.txt"

    tmp_path = build(args.raw_dir, args.db_path, args.schema)

    log("\n== Result ==")
    if failures:
        log(f"BUILD FAILED: {len(failures)} check(s) failed: {failures}")
        log(f"Partial database kept for inspection: {tmp_path}")
        code = 1
    else:
        os.replace(tmp_path, args.db_path)
        size_mb = args.db_path.stat().st_size / 1_000_000
        log(f"BUILD OK: {args.db_path} ({size_mb:.1f} MB)")
        code = 0
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Report saved to {report_path}")
    return code


if __name__ == "__main__":
    sys.exit(main())