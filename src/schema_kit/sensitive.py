"""Explicit sensitive-column policy loading and schema validation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from schema_kit.models import SchemaModel


@dataclass(frozen=True)
class SensitiveColumn:
    schema: str
    table: str
    column: str
    reason: str | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        return self.schema, self.table, self.column


def load_sensitive_policy(path: str | Path, schema: SchemaModel) -> dict[tuple[str, str, str], SensitiveColumn]:
    """Load the explicit allow-unlisted policy and fail on stale names."""
    try:
        document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Cannot read sensitive-column policy: {path}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid sensitive-column YAML: {path}") from exc
    if not isinstance(document, dict) or set(document) != {"version", "columns"}:
        raise ValueError("Sensitive-column policy must contain only version and columns")
    if isinstance(document["version"], bool) or document["version"] != 1 or not isinstance(document["columns"], list):
        raise ValueError("Sensitive-column policy version must be 1 and columns must be a list")

    known = {
        (table.schema, table.name, column.name)
        for table in schema.tables
        for column in table.columns
    }
    result: dict[tuple[str, str, str], SensitiveColumn] = {}
    for item in document["columns"]:
        if not isinstance(item, dict) or not set(item).issubset({"name", "reason"}) or not isinstance(item.get("name"), str) or not item.get("name"):
            raise ValueError("Each sensitive column must have a dotted name and optional reason")
        parts = item["name"].split(".")
        if len(parts) != 3 or any(not part for part in parts):
            raise ValueError(f"Sensitive column name must be schema.table.column: {item['name']}")
        key = tuple(parts)
        if key not in known:
            raise ValueError(f"Sensitive-column policy references unknown column: {item['name']}")
        if key in result:
            raise ValueError(f"Duplicate sensitive-column policy entry: {item['name']}")
        reason = item.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ValueError(f"Sensitive-column reason must be text: {item['name']}")
        result[key] = SensitiveColumn(*key, reason=reason)
    return result


def is_sensitive(policy: dict[tuple[str, str, str], SensitiveColumn], schema: str, table: str, column: str) -> bool:
    return (schema, table, column) in policy
