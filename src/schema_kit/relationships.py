"""Relationship loading, normalization and JOIN eligibility checks."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from schema_kit.models import SchemaModel


@dataclass(frozen=True)
class Endpoint:
    schema: str
    table: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class Relationship:
    id: str
    source: Endpoint
    target: Endpoint
    cardinality: str
    provenance: str
    confidence: float
    origin: str
    validation_status: str
    effective_status: str
    evidence: tuple[str, ...]
    subtype_filters: tuple[dict[str, Any], ...]
    issues: tuple[str, ...] = ()
    source_id: str | None = None

    @property
    def eligible_join(self) -> bool:
        return self.effective_status == "verified" and not self.issues

    def to_dict(self) -> dict[str, Any]:
        result = {
            "id": self.id,
            "source": asdict(self.source),
            "target": asdict(self.target),
            "cardinality": self.cardinality,
            "provenance": self.provenance,
            "confidence": self.confidence,
            "origin": self.origin,
            "validation": {
                "status": self.validation_status,
                "effective_status": self.effective_status,
                "evidence": list(self.evidence),
                "issues": list(self.issues),
            },
            "subtype_filters": [dict(value) for value in self.subtype_filters],
            "eligible_join": self.eligible_join,
        }
        if self.source_id is not None:
            result["source_id"] = self.source_id
        return result


def _stable_id(source: Endpoint, target: Endpoint, origin: str) -> str:
    material = json.dumps(
        {"source": asdict(source), "target": asdict(target), "origin": origin},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(material).hexdigest()


def load_external_relationships(
    path: str | Path, *, default_schema: str = "public"
) -> list[dict[str, Any]]:
    try:
        document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Cannot read relationship YAML: {path}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid relationship YAML: {path}") from exc
    if isinstance(document, dict) and "metadata_version" in document:
        validator = Draft202012Validator(_azraq_relationship_schema())
        errors = sorted(validator.iter_errors(document), key=lambda err: list(err.absolute_path))
        if errors:
            details = "; ".join(f"{list(err.absolute_path)}: {err.message}" for err in errors)
            raise ValueError(f"Azraq relationship YAML does not match its schema: {details}")
        statuses = {"validated": "verified", "needs_review": "unverified", "rejected": "rejected"}
        normalized = []
        for item in document["relationships"]:
            source = Endpoint(default_schema, item["from"]["table"], (item["from"]["column"],))
            target = Endpoint(default_schema, item["to"]["table"], (item["to"]["column"],))
            filter_item = item.get("target_filter")
            filters = ()
            if filter_item:
                filters = ({
                    "schema": default_schema,
                    "table": target.table,
                    "column": filter_item["column"],
                    "equals": filter_item["equals"],
                },)
            normalized.append({
                "source": asdict(source),
                "target": asdict(target),
                "cardinality": item["cardinality"],
                "provenance": item.get("provenance") or f"{document['dataset']}:external_relationship_yaml",
                "confidence": item["confidence"],
                "validation": {
                    "status": statuses[item["status"]],
                    "evidence": item["evidence"],
                },
                "origin": "external",
                "subtype_filters": list(filters),
                "source_id": item["id"],
            })
        return normalized

    validator = Draft202012Validator(_relationship_schema())
    errors = sorted(validator.iter_errors(document), key=lambda err: list(err.absolute_path))
    if errors:
        details = "; ".join(f"{list(err.absolute_path)}: {err.message}" for err in errors)
        raise ValueError(f"Relationship YAML does not match its schema: {details}")
    return document["relationships"]


def _relationship_schema() -> dict[str, Any]:
    path = Path(__file__).parent / "schemas" / "relationships.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _azraq_relationship_schema() -> dict[str, Any]:
    path = Path(__file__).parent / "schemas" / "azraq-relationships.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_relationships(
    schema: SchemaModel, external: list[dict[str, Any]]
) -> list[Relationship]:
    """Combine declared foreign keys and external metadata without unsafe JOIN paths."""
    known = {
        (table.schema, table.name): {column.name for column in table.columns}
        for table in schema.tables
    }
    relationships: list[Relationship] = []

    for table in schema.tables:
        unique_sets = [
            set(constraint.columns)
            for constraint in table.constraints
            if constraint.kind in {"primary_key", "unique"} and constraint.columns
        ]
        unique_sets.extend(
            set(index.columns)
            for index in table.indexes
            if index.unique and index.columns
        )
        for fk in table.foreign_keys:
            target = Endpoint(fk.referred_schema, fk.referred_table, fk.referred_columns)
            source = Endpoint(table.schema, table.name, fk.columns)
            target_columns = known.get((target.schema, target.table), set())
            issues = [] if set(target.columns).issubset(target_columns) else ["declared foreign key references missing columns"]
            relationships.append(
                Relationship(
                    id=_stable_id(source, target, "declared"),
                    source=source,
                    target=target,
                    cardinality="one_to_one" if set(fk.columns) in unique_sets else "many_to_one",
                    provenance="postgres_fk_constraint",
                    confidence=1.0,
                    origin="declared",
                    validation_status="verified" if not issues else "rejected",
                    effective_status="verified" if not issues else "rejected",
                    evidence=(f"postgres_fk_constraint:{fk.name}",) if fk.name else ("postgres_fk_constraint",),
                    subtype_filters=(),
                    issues=tuple(issues),
                )
            )

    seen: dict[str, Relationship] = {rel.id: rel for rel in relationships}
    for item in external:
        source = _endpoint(item["source"])
        target = _endpoint(item["target"])
        origin = item["origin"]
        validation = item["validation"]
        status = validation["status"]
        evidence = tuple(validation.get("evidence", ()))
        issues = _endpoint_issues(source, known) + _endpoint_issues(target, known)
        if len(source.columns) != len(target.columns):
            issues.append("relationship endpoints must have the same number of columns")
        filters = tuple(dict(value) for value in item.get("subtype_filters", ()))
        for filter_item in filters:
            key = (filter_item["schema"], filter_item["table"])
            if filter_item["column"] not in known.get(key, set()):
                issues.append(f"subtype filter references missing column {key[0]}.{key[1]}.{filter_item['column']}")
        if origin == "inferred" and not evidence:
            issues.append("inferred relationship requires validation evidence")
        effective_status = "rejected" if issues else status
        relationship = Relationship(
            id=_stable_id(source, target, origin),
            source=source,
            target=target,
            cardinality=item["cardinality"],
            provenance=item["provenance"],
            confidence=float(item["confidence"]),
            origin=origin,
            validation_status=status,
            effective_status=effective_status,
            evidence=evidence,
            subtype_filters=filters,
            issues=tuple(issues),
                    source_id=item.get("source_id"),
        )
        previous = seen.get(relationship.id)
        if previous is None:
            seen[relationship.id] = relationship
            relationships.append(relationship)
        elif previous == relationship:
            duplicate = replace(
                relationship,
                effective_status="rejected",
                issues=relationship.issues + ("duplicate relationship id",),
            )
            relationships.append(duplicate)
        elif previous != relationship:
            conflict_issue = "conflicting duplicate relationship id"
            rejected_previous = replace(
                previous,
                effective_status="rejected",
                issues=previous.issues + (conflict_issue,),
            )
            relationships = [rejected_previous if item.id == relationship.id else item for item in relationships]
            seen[relationship.id] = rejected_previous
            conflict = replace(
                relationship,
                effective_status="rejected",
                issues=relationship.issues + (conflict_issue,),
            )
            relationships.append(conflict)
    return sorted(relationships, key=lambda rel: (rel.id, rel.origin, rel.provenance))


def _endpoint(raw: dict[str, Any]) -> Endpoint:
    return Endpoint(raw["schema"], raw["table"], tuple(raw["columns"]))


def _endpoint_issues(endpoint: Endpoint, known: dict[tuple[str, str], set[str]]) -> list[str]:
    key = (endpoint.schema, endpoint.table)
    if key not in known:
        return [f"relationship endpoint table does not exist: {endpoint.schema}.{endpoint.table}"]
    missing = sorted(set(endpoint.columns) - known[key])
    return [f"relationship endpoint column does not exist: {endpoint.schema}.{endpoint.table}.{column}" for column in missing]
