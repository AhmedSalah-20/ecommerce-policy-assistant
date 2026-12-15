import copy
import sqlite3
from pathlib import Path

import pytest

from assistant.database.schema_catalog import (
    DEFAULT_SCHEMA_CATALOG,
    SchemaCatalogError,
    explain_schema,
    introspect_schema,
    load_schema_catalog,
    merge_schema_catalog,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = PROJECT_ROOT / "data_prep" / "schema.sql"


@pytest.fixture()
def db_path(tmp_path):
    path = tmp_path / "schema.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
    return path


def test_catalog_describes_every_live_table_column_and_relationship(db_path):
    catalog = load_schema_catalog()
    live_schema = introspect_schema(db_path)
    merged = merge_schema_catalog(catalog, live_schema)

    assert set(merged["tables"]) == set(live_schema)
    for table_name, live_table in live_schema.items():
        described_columns = {
            column["name"] for column in merged["tables"][table_name]["columns"]
        }
        assert described_columns == {
            column["name"] for column in live_table["columns"]
        }
        assert merged["tables"][table_name]["description"]


def test_overview_returns_compact_schema_and_business_context(db_path):
    result = explain_schema(db_path)

    assert {table["name"] for table in result["tables"]} == {
        "category_translation",
        "customers",
        "sellers",
        "products",
        "orders",
        "order_items",
        "order_payments",
        "order_reviews",
    }
    orders = next(table for table in result["tables"] if table["name"] == "orders")
    assert orders["columns"] == [
        "order_id",
        "customer_id",
        "order_status",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    assert result["conventions"]
    assert result["pitfalls"]


def test_table_detail_uses_live_types_keys_and_catalog_values(db_path):
    result = explain_schema(db_path, table_name="orders")
    orders = result["table"]
    columns = {column["name"]: column for column in orders["columns"]}

    assert orders["primary_key"] == ["order_id"]
    assert columns["order_id"]["type"] == "TEXT"
    assert columns["order_id"]["nullable"] is False
    assert columns["order_status"]["allowed_values"] == [
        "delivered",
        "shipped",
        "canceled",
        "unavailable",
        "invoiced",
        "processing",
        "created",
        "approved",
    ]
    assert orders["foreign_keys"] == [
        {
            "from_columns": ["customer_id"],
            "to_table": "customers",
            "to_columns": ["customer_id"],
            "description": "Join to the customer row for this order.",
        }
    ]


def test_unknown_table_is_rejected(db_path):
    with pytest.raises(ValueError, match="Unknown table"):
        explain_schema(db_path, table_name="not_a_table")


def test_empty_table_name_is_rejected(db_path):
    with pytest.raises(ValueError, match="table_name"):
        explain_schema(db_path, table_name=" ")


def test_catalog_column_missing_a_live_description_is_rejected(db_path):
    catalog = copy.deepcopy(load_schema_catalog())
    del catalog["tables"]["orders"]["columns"]["order_status"]

    with pytest.raises(SchemaCatalogError, match="Catalog column mismatch"):
        merge_schema_catalog(catalog, introspect_schema(db_path))


def test_stale_catalog_column_is_rejected(db_path):
    catalog = copy.deepcopy(load_schema_catalog())
    catalog["tables"]["orders"]["columns"]["removed_column"] = {
        "description": "A column that is not present in the database."
    }

    with pytest.raises(SchemaCatalogError, match="unknown catalog columns"):
        merge_schema_catalog(catalog, introspect_schema(db_path))


def test_catalog_relationships_must_match_live_foreign_keys(db_path):
    catalog = copy.deepcopy(load_schema_catalog())
    catalog["tables"]["orders"]["relationships"] = []

    with pytest.raises(SchemaCatalogError, match="relationships do not match"):
        merge_schema_catalog(catalog, introspect_schema(db_path))


def test_live_schema_must_match_catalog_tables(db_path):
    live_schema = introspect_schema(db_path)
    del live_schema["sellers"]

    with pytest.raises(SchemaCatalogError, match="Catalog table mismatch"):
        merge_schema_catalog(load_schema_catalog(), live_schema)


def test_missing_database_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="Database file not found"):
        introspect_schema(tmp_path / "missing.db")


def test_missing_catalog_raises(tmp_path, db_path):
    with pytest.raises(FileNotFoundError, match="Schema catalog not found"):
        explain_schema(db_path, tmp_path / "missing.yaml")


def test_default_catalog_is_in_project_configuration():
    assert DEFAULT_SCHEMA_CATALOG == PROJECT_ROOT / "configs" / "schema_descriptions.yaml"
