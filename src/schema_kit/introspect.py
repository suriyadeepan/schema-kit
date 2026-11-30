"""SQLAlchemy-based, deterministic database schema introspection."""

from __future__ import annotations

import json

from sqlalchemy import Engine, inspect
from sqlalchemy.engine.reflection import Inspector

from schema_kit.models import Column, Constraint, ForeignKey, Index, SchemaModel, Table

_SYSTEM_SCHEMAS = {"information_schema", "pg_catalog", "pg_toast"}


def _name(value: str | None) -> str:
    return value or ""


def introspect(engine: Engine, schema_name: str | None = None) -> SchemaModel:
    """Inspect non-system tables, optionally restricted to one source schema."""
    inspector: Inspector = inspect(engine)
    available = set(inspector.get_schema_names())
    if schema_name is not None:
        if schema_name in _SYSTEM_SCHEMAS or schema_name not in available:
            raise ValueError(f"Configured database schema does not exist: {schema_name}")
        schemas = [schema_name]
    else:
        schemas = sorted(schema for schema in available if schema not in _SYSTEM_SCHEMAS)
    tables: list[Table] = []
    for schema in schemas:
        for table_name in sorted(inspector.get_table_names(schema=schema)):
            tables.append(_inspect_table(inspector, schema, table_name))
    return SchemaModel(schemas=tuple(schemas), tables=tuple(tables))


def _inspect_table(inspector: Inspector, schema: str, table_name: str) -> Table:
    pk = inspector.get_pk_constraint(table_name, schema=schema)
    pk_columns = set(pk.get("constrained_columns") or ())
    columns: list[Column] = []
    for ordinal, item in enumerate(inspector.get_columns(table_name, schema=schema), start=1):
        sql_type = item["type"].compile(dialect=inspector.bind.dialect)
        columns.append(
            Column(
                name=item["name"],
                data_type=str(sql_type),
                nullable=bool(item.get("nullable", True)),
                default=None if item.get("default") is None else str(item["default"]),
                comment=item.get("comment"),
                ordinal=ordinal,
                primary_key=item["name"] in pk_columns,
                precision=getattr(item["type"], "precision", None),
                scale=getattr(item["type"], "scale", None),
            )
        )

    constraints: list[Constraint] = []
    if pk_columns:
        constraints.append(
            Constraint(_name(pk.get("name")), "primary_key", tuple(pk.get("constrained_columns") or ()))
        )
    for item in inspector.get_unique_constraints(table_name, schema=schema):
        constraints.append(
            Constraint(_name(item.get("name")), "unique", tuple(item.get("column_names") or ()))
        )
    for item in inspector.get_check_constraints(table_name, schema=schema):
        constraints.append(
            Constraint(_name(item.get("name")), "check", (), item.get("sqltext"))
        )
    constraints.sort(key=lambda x: (x.kind, x.name or "", x.columns, x.definition or ""))

    indexes = [
        Index(
            name=_name(item.get("name")),
            columns=tuple(item.get("column_names") or ()),
            unique=bool(item.get("unique", False)),
            method=item.get("dialect_options", {}).get("postgresql_using"),
            predicate=str(item.get("dialect_options", {}).get("postgresql_where")) if item.get("dialect_options", {}).get("postgresql_where") is not None else None,
            expressions=tuple(item.get("expressions") or ()),
            dialect_options=tuple(
                (key, json.dumps(value, sort_keys=True, default=str))
                for key, value in sorted((item.get("dialect_options") or {}).items())
            ),
        )
        for item in inspector.get_indexes(table_name, schema=schema)
    ]
    indexes.sort(key=lambda x: (x.name or "", x.columns, x.unique))

    foreign_keys = [
        ForeignKey(
            name=_name(item.get("name")),
            columns=tuple(item.get("constrained_columns") or ()),
            referred_schema=item.get("referred_schema") or schema,
            referred_table=item["referred_table"],
            referred_columns=tuple(item.get("referred_columns") or ()),
            on_update=(item.get("options") or {}).get("onupdate"),
            on_delete=(item.get("options") or {}).get("ondelete"),
            match=(item.get("options") or {}).get("match"),
            deferrable=(item.get("options") or {}).get("deferrable"),
            initially=(item.get("options") or {}).get("initially"),
        )
        for item in inspector.get_foreign_keys(table_name, schema=schema)
    ]
    foreign_keys.sort(
        key=lambda x: (x.name or "", x.referred_schema, x.referred_table, x.columns, x.referred_columns)
    )
    return Table(
        schema=schema,
        name=table_name,
        columns=tuple(columns),
        constraints=tuple(constraints),
        indexes=tuple(indexes),
        foreign_keys=tuple(foreign_keys),
        comment=inspector.get_table_comment(table_name, schema=schema).get("text"),
    )
