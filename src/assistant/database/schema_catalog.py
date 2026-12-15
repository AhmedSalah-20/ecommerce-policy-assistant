"""Merge the hand-written schema catalog with live, read-only SQLite metadata."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SCHEMA_CATALOG = PROJECT_ROOT / "configs" / "schema_descriptions.yaml"


class SchemaCatalogError(ValueError):
    """The catalog is invalid or does not match the live database schema."""


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SchemaCatalogError(f"{label} must be a mapping.")
    return value


def load_schema_catalog(catalog_path: str | Path = DEFAULT_SCHEMA_CATALOG) -> dict[str, Any]:
    """Load and validate the shape of the YAML schema catalog."""
    path = Path(catalog_path)
    if not path.is_file():
        raise FileNotFoundError(f"Schema catalog not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        catalog = _require_mapping(yaml.safe_load(file), "Schema catalog")

    tables = _require_mapping(catalog.get("tables"), "Catalog tables")
    if not tables:
        raise SchemaCatalogError("Schema catalog must describe at least one table.")

    for table_name, table in tables.items():
        table = _require_mapping(table, f"Catalog table '{table_name}'")
        if not isinstance(table.get("description"), str) or not table["description"].strip():
            raise SchemaCatalogError(f"Table '{table_name}' needs a non-empty description.")
        columns = _require_mapping(table.get("columns"), f"Columns for '{table_name}'")
        for column_name, column in columns.items():
            column = _require_mapping(column, f"Column '{table_name}.{column_name}'")
            if not isinstance(column.get("description"), str) or not column["description"].strip():
                raise SchemaCatalogError(
                    f"Column '{table_name}.{column_name}' needs a non-empty description."
                )
            allowed_values = column.get("allowed_values")
            if allowed_values is not None and (
                not isinstance(allowed_values, list)
                or any(not isinstance(item, (str, int, float)) for item in allowed_values)
            ):
                raise SchemaCatalogError(
                    f"Allowed values for '{table_name}.{column_name}' must be a scalar list."
                )

        relationships = table.get("relationships")
        if not isinstance(relationships, list):
            raise SchemaCatalogError(f"Relationships for '{table_name}' must be a list.")

    for section in ("conventions", "pitfalls"):
        entries = catalog.get(section)
        if not isinstance(entries, list) or any(
            not isinstance(entry, dict)
            or not isinstance(entry.get("name"), str)
            or not isinstance(entry.get("description"), str)
            for entry in entries
        ):
            raise SchemaCatalogError(f"Catalog '{section}' must be a list of named descriptions.")
    return catalog


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def introspect_schema(db_path: str | Path) -> dict[str, dict[str, Any]]:
    """Read table, view, column, primary-key, and foreign-key metadata."""
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database file not found: {path}")

    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        objects = connection.execute(
            "SELECT name, type FROM sqlite_schema "
            "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
        if not objects:
            raise SchemaCatalogError("The database contains no user tables or views.")

        schema: dict[str, dict[str, Any]] = {}
        for name, object_type in objects:
            quoted_name = _quote_identifier(name)
            table_info = connection.execute(f"PRAGMA table_info({quoted_name})").fetchall()
            columns = []
            primary_key = []
            for _, column_name, data_type, not_null, _, primary_key_position in table_info:
                columns.append(
                    {
                        "name": column_name,
                        "type": data_type or "",
                        "nullable": not bool(not_null) and not bool(primary_key_position),
                        "primary_key_position": primary_key_position,
                    }
                )
                if primary_key_position:
                    primary_key.append((primary_key_position, column_name))
            primary_key.sort()

            grouped_foreign_keys: dict[int, list[tuple[int, str, str, str]]] = defaultdict(list)
            for foreign_key in connection.execute(
                f"PRAGMA foreign_key_list({quoted_name})"
            ).fetchall():
                key_id, sequence, target_table, source_column, target_column = foreign_key[:5]
                grouped_foreign_keys[key_id].append(
                    (sequence, source_column, target_table, target_column)
                )

            foreign_keys = []
            for rows in grouped_foreign_keys.values():
                rows.sort()
                foreign_keys.append(
                    {
                        "from_columns": [row[1] for row in rows],
                        "to_table": rows[0][2],
                        "to_columns": [row[3] for row in rows],
                    }
                )
            foreign_keys.sort(
                key=lambda relation: (
                    relation["from_columns"],
                    relation["to_table"],
                    relation["to_columns"],
                )
            )
            schema[name] = {
                "type": object_type,
                "columns": columns,
                "primary_key": [column for _, column in primary_key],
                "foreign_keys": foreign_keys,
            }
        return schema
    finally:
        connection.close()


def _relationship_signature(relationship: dict[str, Any]) -> tuple[Any, ...]:
    from_columns = relationship.get("from_columns")
    to_columns = relationship.get("to_columns")
    if (
        not isinstance(from_columns, list)
        or not from_columns
        or not all(isinstance(item, str) for item in from_columns)
        or not isinstance(to_columns, list)
        or not to_columns
        or not all(isinstance(item, str) for item in to_columns)
        or not isinstance(relationship.get("to_table"), str)
        or not isinstance(relationship.get("description"), str)
        or not relationship["description"].strip()
    ):
        raise SchemaCatalogError("Each catalog relationship needs source/target columns and a description.")
    if len(from_columns) != len(to_columns):
        raise SchemaCatalogError("Catalog relationship source and target key lengths differ.")
    return tuple(from_columns), relationship["to_table"], tuple(to_columns)


def merge_schema_catalog(
    catalog: dict[str, Any],
    live_schema: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate exact catalog coverage and combine descriptions with live metadata."""
    catalog_tables = _require_mapping(catalog.get("tables"), "Catalog tables")
    catalog_names = set(catalog_tables)
    live_names = set(live_schema)
    if catalog_names != live_names:
        missing = sorted(live_names - catalog_names)
        stale = sorted(catalog_names - live_names)
        raise SchemaCatalogError(
            f"Catalog table mismatch; missing descriptions={missing}, unknown catalog tables={stale}."
        )

    merged_tables: dict[str, dict[str, Any]] = {}
    for table_name in sorted(live_schema):
        catalog_table = _require_mapping(catalog_tables[table_name], f"Catalog table '{table_name}'")
        catalog_columns = _require_mapping(
            catalog_table.get("columns"), f"Columns for '{table_name}'"
        )
        live_table = live_schema[table_name]
        live_columns = {column["name"]: column for column in live_table["columns"]}
        if set(catalog_columns) != set(live_columns):
            missing = sorted(set(live_columns) - set(catalog_columns))
            stale = sorted(set(catalog_columns) - set(live_columns))
            raise SchemaCatalogError(
                f"Catalog column mismatch for '{table_name}'; "
                f"missing descriptions={missing}, unknown catalog columns={stale}."
            )

        columns = []
        for column_name, live_column in live_columns.items():
            catalog_column = _require_mapping(
                catalog_columns[column_name], f"Column '{table_name}.{column_name}'"
            )
            description = catalog_column.get("description")
            if not isinstance(description, str) or not description.strip():
                raise SchemaCatalogError(
                    f"Column '{table_name}.{column_name}' needs a non-empty description."
                )
            column = {**live_column, "description": description}
            if "allowed_values" in catalog_column:
                column["allowed_values"] = catalog_column["allowed_values"]
            columns.append(column)

        catalog_relationships = catalog_table.get("relationships")
        if not isinstance(catalog_relationships, list):
            raise SchemaCatalogError(f"Relationships for '{table_name}' must be a list.")
        by_signature = {}
        for relationship in catalog_relationships:
            relationship = _require_mapping(
                relationship, f"Relationship for '{table_name}'"
            )
            signature = _relationship_signature(relationship)
            if signature in by_signature:
                raise SchemaCatalogError(
                    f"Duplicate catalog relationship for '{table_name}': {signature}."
                )
            by_signature[signature] = relationship

        live_foreign_keys = live_table["foreign_keys"]
        live_signatures = {
            (
                tuple(relation["from_columns"]),
                relation["to_table"],
                tuple(relation["to_columns"]),
            )
            for relation in live_foreign_keys
        }
        if set(by_signature) != live_signatures:
            raise SchemaCatalogError(
                f"Catalog relationships do not match live foreign keys for '{table_name}'."
            )
        foreign_keys = [
            {
                **relation,
                "description": by_signature[
                    (
                        tuple(relation["from_columns"]),
                        relation["to_table"],
                        tuple(relation["to_columns"]),
                    )
                ]["description"],
            }
            for relation in live_foreign_keys
        ]
        merged_tables[table_name] = {
            "name": table_name,
            "type": live_table["type"],
            "description": catalog_table["description"],
            "columns": columns,
            "primary_key": live_table["primary_key"],
            "foreign_keys": foreign_keys,
        }

    return {
        "conventions": catalog["conventions"],
        "pitfalls": catalog["pitfalls"],
        "tables": merged_tables,
    }


def explain_schema(
    db_path: str | Path,
    catalog_path: str | Path = DEFAULT_SCHEMA_CATALOG,
    table_name: str | None = None,
) -> dict[str, Any]:
    """Return a compact overview or detailed schema for one named table."""
    if table_name is not None and (
        not isinstance(table_name, str) or not table_name.strip()
    ):
        raise ValueError("table_name must be a non-empty string when provided.")

    catalog = load_schema_catalog(catalog_path)
    merged = merge_schema_catalog(catalog, introspect_schema(db_path))
    if table_name is not None:
        normalized_name = table_name.strip()
        if normalized_name not in merged["tables"]:
            raise ValueError(f"Unknown table: {normalized_name}")
        return {
            "table": merged["tables"][normalized_name],
            "conventions": merged["conventions"],
            "pitfalls": merged["pitfalls"],
        }

    overview = []
    for table in merged["tables"].values():
        overview.append(
            {
                "name": table["name"],
                "type": table["type"],
                "description": table["description"],
                "columns": [column["name"] for column in table["columns"]],
                "primary_key": table["primary_key"],
                "foreign_keys": table["foreign_keys"],
            }
        )
    return {
        "tables": overview,
        "conventions": merged["conventions"],
        "pitfalls": merged["pitfalls"],
    }
