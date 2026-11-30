"""Immutable data models shared by the schema discovery pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Column:
    name: str
    data_type: str
    nullable: bool
    default: str | None = None
    comment: str | None = None
    ordinal: int = 0
    primary_key: bool = False
    precision: int | None = None
    scale: int | None = None


@dataclass(frozen=True)
class Constraint:
    name: str | None
    kind: str
    columns: tuple[str, ...]
    definition: str | None = None


@dataclass(frozen=True)
class Index:
    name: str | None
    columns: tuple[str, ...]
    unique: bool
    method: str | None = None
    predicate: str | None = None
    expressions: tuple[str, ...] = ()
    dialect_options: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ForeignKey:
    name: str | None
    columns: tuple[str, ...]
    referred_schema: str
    referred_table: str
    referred_columns: tuple[str, ...]
    on_update: str | None = None
    on_delete: str | None = None
    match: str | None = None
    deferrable: bool | None = None
    initially: str | None = None
    validated: bool | None = None


@dataclass(frozen=True)
class Table:
    schema: str
    name: str
    columns: tuple[Column, ...]
    constraints: tuple[Constraint, ...]
    indexes: tuple[Index, ...]
    foreign_keys: tuple[ForeignKey, ...]
    comment: str | None = None


@dataclass(frozen=True)
class SchemaModel:
    schemas: tuple[str, ...]
    tables: tuple[Table, ...]
    format_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible mapping with tuples represented as lists."""
        return asdict(self)
