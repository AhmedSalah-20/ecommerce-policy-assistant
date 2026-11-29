"""Phase 1 - Verify the real Olist CSV files against the schema planned in README §5/§6.

Read-only: this script never modifies the CSVs and never builds the database.

Usage (from the project root, with the .venv activated):
    python data_prep/verify_schema.py
    python data_prep/verify_schema.py --raw-dir data/raw --report data/processed/schema_verification_report.txt
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Columns as published (README §5.2). The CSV is the source of truth.
EXPECTED_COLUMNS: dict[str, list[str]] = {
    "olist_orders_dataset.csv": [
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ],
    "olist_customers_dataset.csv": [
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state",
    ],
    "olist_order_items_dataset.csv": [
        "order_id", "order_item_id", "product_id", "seller_id",
        "shipping_limit_date", "price", "freight_value",
    ],
    "olist_order_payments_dataset.csv": [
        "order_id", "payment_sequential", "payment_type",
        "payment_installments", "payment_value",
    ],
    "olist_order_reviews_dataset.csv": [
        "review_id", "order_id", "review_score", "review_comment_title",
        "review_comment_message", "review_creation_date", "review_answer_timestamp",
    ],
    "olist_products_dataset.csv": [
        "product_id", "product_category_name", "product_name_lenght",
        "product_description_lenght", "product_photos_qty", "product_weight_g",
        "product_length_cm", "product_height_cm", "product_width_cm",
    ],
    "olist_sellers_dataset.csv": [
        "seller_id", "seller_zip_code_prefix", "seller_city", "seller_state",
    ],
    "product_category_name_translation.csv": [
        "product_category_name", "product_category_name_english",
    ],
    "olist_geolocation_dataset.csv": [
        "geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng",
        "geolocation_city", "geolocation_state",
    ],
}

OPTIONAL_FILES = {"olist_geolocation_dataset.csv"}

# Keys planned in README §6.2
PRIMARY_KEYS: dict[str, list[str]] = {
    "olist_customers_dataset.csv": ["customer_id"],
    "olist_orders_dataset.csv": ["order_id"],
    "olist_sellers_dataset.csv": ["seller_id"],
    "product_category_name_translation.csv": ["product_category_name"],
    "olist_products_dataset.csv": ["product_id"],
    "olist_order_items_dataset.csv": ["order_id", "order_item_id"],
    "olist_order_payments_dataset.csv": ["order_id", "payment_sequential"],
}


class Report:
    """Collects lines, prints them, and can save them to a text file."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)

    def section(self, title: str) -> None:
        self.add()
        self.add("=" * 70)
        self.add(title)
        self.add("=" * 70)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def load_all(raw_dir: Path, rep: Report) -> dict[str, pd.DataFrame]:
    """Load every CSV as strings (no type guessing: keeps zip-code leading zeros)."""
    frames: dict[str, pd.DataFrame] = {}
    rep.section("1. FILES, HEADERS AND ROW COUNTS")
    for fname, expected in EXPECTED_COLUMNS.items():
        path = raw_dir / fname
        if not path.exists():
            tag = "optional, skipped" if fname in OPTIONAL_FILES else "MISSING"
            rep.add(f"[{tag}] {fname}")
            continue
        df = pd.read_csv(path, dtype=str)
        frames[fname] = df
        missing = [c for c in expected if c not in df.columns]
        extra = [c for c in df.columns if c not in expected]
        status = "OK" if not missing and not extra else "DIFFERENT"
        rep.add(f"[{status}] {fname}: {len(df):,} rows, {len(df.columns)} columns")
        if missing:
            rep.add(f"    columns expected but absent: {missing}")
        if extra:
            rep.add(f"    columns present but not in plan: {extra}")
    return frames


def check_nulls(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("2. NULL RATES (only columns with at least one null)")
    for fname, df in frames.items():
        nulls = df.isna().sum()
        nulls = nulls[nulls > 0]
        rep.add(f"{fname}:")
        if nulls.empty:
            rep.add("    no nulls")
        for col, n in nulls.items():
            rep.add(f"    {col}: {n:,} ({n / len(df):.1%})")


def check_keys(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("3. PRIMARY KEY UNIQUENESS (planned keys, README §6.2)")
    for fname, key in PRIMARY_KEYS.items():
        if fname not in frames:
            continue
        df = frames[fname]
        dup_rows = df.duplicated(subset=key, keep=False).sum()
        exact_dups = df.duplicated(keep="first").sum()
        verdict = "UNIQUE" if dup_rows == 0 else f"NOT UNIQUE ({dup_rows:,} rows share a key)"
        rep.add(f"{fname} key {key}: {verdict}; exact duplicate rows: {exact_dups:,}")


def check_reviews(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("4. REVIEWS KEY DECISION (README §6.3)")
    df = frames.get("olist_order_reviews_dataset.csv")
    if df is None:
        rep.add("reviews file missing")
        return
    by_id = df.duplicated(subset=["review_id"], keep=False).sum()
    by_pair = df.duplicated(subset=["review_id", "order_id"], keep=False).sum()
    rep.add(f"rows sharing a review_id: {by_id:,}")
    rep.add(f"rows sharing (review_id, order_id): {by_pair:,}")
    if by_pair == 0:
        rep.add("-> (review_id, order_id) is unique: use it as composite primary key.")
    else:
        rep.add("-> (review_id, order_id) NOT unique: add a surrogate key review_pk.")
    per_order = df.groupby("order_id").size()
    rep.add(f"orders with more than one review: {(per_order > 1).sum():,}")


def check_categorical(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("5. CATEGORICAL VALUES")
    orders = frames.get("olist_orders_dataset.csv")
    if orders is not None:
        rep.add("order_status:")
        for val, n in orders["order_status"].value_counts(dropna=False).items():
            rep.add(f"    {val!r}: {n:,}")
    pays = frames.get("olist_order_payments_dataset.csv")
    if pays is not None:
        rep.add("payment_type:")
        for val, n in pays["payment_type"].value_counts(dropna=False).items():
            rep.add(f"    {val!r}: {n:,}")
    rev = frames.get("olist_order_reviews_dataset.csv")
    if rev is not None:
        rep.add("review_score:")
        for val, n in rev["review_score"].value_counts(dropna=False).sort_index().items():
            rep.add(f"    {val!r}: {n:,}")


def check_dates(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("6. DATE RANGES")
    orders = frames.get("olist_orders_dataset.csv")
    if orders is None:
        return
    for col in [c for c in EXPECTED_COLUMNS["olist_orders_dataset.csv"] if "date" in c or "timestamp" in c or c.endswith("_at")]:
        parsed = pd.to_datetime(orders[col], errors="coerce")
        bad = parsed.isna().sum() - orders[col].isna().sum()
        rep.add(f"{col}: min={parsed.min()}, max={parsed.max()}, unparseable={bad}")


def check_categories(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("7. PRODUCT CATEGORIES vs TRANSLATION FILE")
    products = frames.get("olist_products_dataset.csv")
    trans = frames.get("product_category_name_translation.csv")
    if products is None or trans is None:
        rep.add("products or translation file missing")
        return
    null_cat = products["product_category_name"].isna().sum()
    rep.add(f"products with NULL category: {null_cat:,}")
    used = set(products["product_category_name"].dropna().unique())
    known = set(trans["product_category_name"].dropna().unique())
    missing = sorted(used - known)
    rep.add(f"categories used by products but absent from translation: {len(missing)}")
    for cat in missing:
        rep.add(f"    {cat}")


def check_orphans(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("8. ORPHAN ROWS (foreign keys without a parent)")
    checks = [
        ("olist_orders_dataset.csv", "customer_id", "olist_customers_dataset.csv", "customer_id"),
        ("olist_order_items_dataset.csv", "order_id", "olist_orders_dataset.csv", "order_id"),
        ("olist_order_items_dataset.csv", "product_id", "olist_products_dataset.csv", "product_id"),
        ("olist_order_items_dataset.csv", "seller_id", "olist_sellers_dataset.csv", "seller_id"),
        ("olist_order_payments_dataset.csv", "order_id", "olist_orders_dataset.csv", "order_id"),
        ("olist_order_reviews_dataset.csv", "order_id", "olist_orders_dataset.csv", "order_id"),
    ]
    for child, ccol, parent, pcol in checks:
        if child not in frames or parent not in frames:
            rep.add(f"skipped {child}.{ccol} -> {parent}.{pcol} (file missing)")
            continue
        parent_vals = set(frames[parent][pcol].dropna())
        orphans = (~frames[child][ccol].isin(parent_vals) & frames[child][ccol].notna()).sum()
        rep.add(f"{child}.{ccol} -> {parent}.{pcol}: {orphans:,} orphan rows")


def check_other(frames: dict[str, pd.DataFrame], rep: Report) -> None:
    rep.section("9. OTHER USEFUL FACTS")
    cust = frames.get("olist_customers_dataset.csv")
    if cust is not None:
        rep.add(f"customers: {cust['customer_id'].nunique():,} customer_id, "
                f"{cust['customer_unique_id'].nunique():,} customer_unique_id")
    orders = frames.get("olist_orders_dataset.csv")
    if orders is not None:
        no_items = set(orders["order_id"]) - set(
            frames.get("olist_order_items_dataset.csv", pd.DataFrame({"order_id": []}))["order_id"]
        )
        rep.add(f"orders without any order item: {len(no_items):,}")
        delivered_null = orders[(orders["order_status"] == "delivered")
                                & orders["order_delivered_customer_date"].isna()]
        rep.add(f"delivered orders with NULL delivery date: {len(delivered_null):,}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Olist CSVs against the planned schema.")
    parser.add_argument("--raw-dir", type=Path, default=PROJECT_ROOT / "data" / "raw")
    parser.add_argument("--report", type=Path,
                        default=PROJECT_ROOT / "data" / "processed" / "schema_verification_report.txt")
    args = parser.parse_args()

    rep = Report()
    rep.add(f"Olist schema verification - raw dir: {args.raw_dir}")
    frames = load_all(args.raw_dir, rep)
    if not frames:
        rep.add("\nNo CSV found. Download the dataset into the raw directory first.")
        return
    check_nulls(frames, rep)
    check_keys(frames, rep)
    check_reviews(frames, rep)
    check_categorical(frames, rep)
    check_dates(frames, rep)
    check_categories(frames, rep)
    check_orphans(frames, rep)
    check_other(frames, rep)
    rep.save(args.report)
    print(f"\nReport saved to {args.report}")


if __name__ == "__main__":
    main()