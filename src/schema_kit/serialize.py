"""Canonical output assembly, schema validation and reproducibility hashing."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from schema_kit.models import SchemaModel
from schema_kit.relationships import Relationship
from schema_kit.sensitive import SensitiveColumn
from schema_kit.vendor.xiyan_dbdescgen.mschema import MSchema

FORMAT_VERSION = "1.0"


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=str) + "\n").encode("utf-8")


def _hash_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def build_documents(
    dataset: str,
    schema: SchemaModel,
    relationships: list[Relationship],
    profile: dict[str, Any],
    policy: dict[tuple[str, str, str], SensitiveColumn],
    descriptions: dict[str, Any],
) -> dict[str, bytes]:
    schema_document = {"format_version": FORMAT_VERSION, **schema.to_dict()}
    relationship_items = [item.to_dict() for item in relationships]
    relationship_document = {"format_version": FORMAT_VERSION, "relationships": relationship_items}
    profile_document = {"format_version": FORMAT_VERSION, **profile}

    profiles = {
        (table["schema"], table["table"]): table
        for table in profile_document.get("tables", [])
    }
    table_descriptions = descriptions.get("tables", {})
    column_descriptions = descriptions.get("columns", {})
    enriched_tables = []
    for table in schema.tables:
        table_key = f"{table.schema}.{table.name}"
        table_profile = profiles.get((table.schema, table.name), {})
        profile_columns = {column["name"]: column for column in table_profile.get("columns", [])}
        enriched_columns = []
        for column in table.columns:
            sensitive = (table.schema, table.name, column.name) in policy
            col_key = f"{table_key}.{column.name}"
            enriched_columns.append({
                "name": column.name,
                "data_type": column.data_type,
                "nullable": column.nullable,
                "default": None if sensitive else column.default,
                "comment": None if sensitive else column.comment,
                "ordinal": column.ordinal,
                "primary_key": column.primary_key,
                "precision": column.precision,
                "scale": column.scale,
                "sensitive": sensitive,
                "description": None if sensitive else column_descriptions.get(col_key),
                "profile": None if sensitive else profile_columns.get(column.name, {}).get("metrics"),
            })
        enriched_tables.append({
            "schema": table.schema,
            "name": table.name,
            "comment": table.comment,
            "description": table_descriptions.get(table_key),
            "columns": enriched_columns,
            "constraints": [item.__dict__ for item in table.constraints],
            "indexes": [item.__dict__ for item in table.indexes],
            "foreign_keys": [item.__dict__ for item in table.foreign_keys],
        })
    schema_hash = _hash_bytes(_canonical_json(schema_document))
    enriched_document = {
        "format_version": FORMAT_VERSION,
        "dataset": dataset,
        "schema_hash": schema_hash,
        "tables": enriched_tables,
        "relationships": relationship_items,
    }

    mschema = MSchema(db_id=dataset)
    for table in schema.tables:
        table_key = f"{table.schema}.{table.name}"
        mschema.add_table(table_key, comment=table_descriptions.get(table_key, ""))
        table_profile = profiles.get((table.schema, table.name), {})
        profile_columns = {column["name"]: column for column in table_profile.get("columns", [])}
        for column in table.columns:
            if (table.schema, table.name, column.name) in policy:
                continue
            metrics = profile_columns.get(column.name, {}).get("metrics", {})
            examples = [entry["value"] for entry in metrics.get("categorical_values", {}).get("value", [])]
            mschema.add_field(
                table_key,
                column.name,
                field_type=column.data_type,
                primary_key=column.primary_key,
                nullable=column.nullable,
                default=column.default,
                comment=column_descriptions.get(f"{table_key}.{column.name}", ""),
                examples=examples,
            )
    mschema_foreign_keys: set[tuple[str, str, str, str]] = set()
    for relationship in relationships:
        if not relationship.eligible_join:
            continue
        source_table = f"{relationship.source.schema}.{relationship.source.table}"
        target_table = f"{relationship.target.schema}.{relationship.target.table}"
        for source_column, target_column in zip(relationship.source.columns, relationship.target.columns):
            if (relationship.source.schema, relationship.source.table, source_column) in policy:
                continue
            if (relationship.target.schema, relationship.target.table, target_column) in policy:
                continue
            mschema_foreign_keys.add((source_table, source_column, target_table, target_column))
    for source_table, source_column, target_table, target_column in sorted(mschema_foreign_keys):
        mschema.add_foreign_key(source_table, source_column, None, target_table, target_column)

    mschema_document = {"format_version": FORMAT_VERSION, **mschema.dump()}
    mschema_text = mschema.to_mschema()
    mschema_text = mschema_text.replace("【Schema】", f"【Format Version】 {FORMAT_VERSION}\n【Schema】", 1)
    documents = {
        "schema.json": _canonical_json(schema_document),
        "relationships.json": _canonical_json(relationship_document),
        "profile.json": _canonical_json(profile_document),
        "enriched-schema.json": _canonical_json(enriched_document),
        "descriptions.json": _canonical_json({"format_version": FORMAT_VERSION, **descriptions}),
        "mschema.json": _canonical_json(mschema_document),
        "mschema.txt": (mschema_text.rstrip() + "\n").encode("utf-8"),
    }
    return documents


def _schema_path(name: str) -> Path:
    return Path(__file__).parent / "schemas" / name


def validate_documents(documents: dict[str, bytes]) -> None:
    json_artifacts = (
        "schema.json", "relationships.json", "profile.json", "enriched-schema.json",
        "descriptions.json", "mschema.json",
    )
    for filename in json_artifacts:
        document = json.loads(documents[filename])
        if document.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"Unsupported or missing format version in {filename}")
    mapping = {
        "schema.json": "schema.schema.json",
        "relationships.json": "relationships-output.schema.json",
        "profile.json": "profile.schema.json",
        "enriched-schema.json": "enriched-schema.schema.json",
    }
    for filename, schema_filename in mapping.items():
        schema_doc = json.loads(_schema_path(schema_filename).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema_doc)
        Draft202012Validator(schema_doc).validate(json.loads(documents[filename]))
    relationship_doc = json.loads(documents["relationships.json"])
    schema_doc = json.loads(documents["schema.json"])
    known_columns = {
        (table["schema"], table["name"]): {column["name"] for column in table["columns"]}
        for table in schema_doc["tables"]
    }
    for item in relationship_doc["relationships"]:
        if item["eligible_join"] and item["validation"]["effective_status"] != "verified":
            raise ValueError(f"Unverified relationship marked eligible: {item['id']}")
        if item["eligible_join"] and item["validation"]["issues"]:
            raise ValueError(f"Relationship with validation issues marked eligible: {item['id']}")
        if item["eligible_join"]:
            for endpoint in (item["source"], item["target"]):
                if not set(endpoint["columns"]).issubset(known_columns.get((endpoint["schema"], endpoint["table"]), set())):
                    raise ValueError(f"Eligible relationship references a missing endpoint column: {item['id']}")
            if item["origin"] == "inferred" and not item["validation"]["evidence"]:
                raise ValueError(f"Verified inferred relationship lacks evidence: {item['id']}")
    enriched = json.loads(documents["enriched-schema.json"])
    if enriched["relationships"] != relationship_doc["relationships"]:
        raise ValueError("Enriched schema relationships differ from normalized relationship output")
    profiles = json.loads(documents["profile.json"])
    profile_tables = {(item["schema"], item["table"]): item for item in profiles["tables"]}
    descriptions = json.loads(documents["descriptions.json"])
    mschema = json.loads(documents["mschema.json"])
    for table in enriched["tables"]:
        table_profile = profile_tables.get((table["schema"], table["name"]), {})
        profile_column_names = {item["name"] for item in table_profile.get("columns", [])}
        mschema_table = mschema.get("tables", {}).get(f"{table['schema']}.{table['name']}", {})
        mschema_column_names = set(mschema_table.get("fields", {}))
        for column in table["columns"]:
            if column["sensitive"] and (column["description"] is not None or column["profile"] is not None):
                raise ValueError(f"Sensitive column data present in enriched output: {table['schema']}.{table['name']}.{column['name']}")
            if column["sensitive"]:
                sensitive_key = f"{table['schema']}.{table['name']}.{column['name']}"
                if column["default"] is not None or column["comment"] is not None:
                    raise ValueError(f"Sensitive column metadata contains a value or description: {sensitive_key}")
                if column["name"] in profile_column_names or column["name"] in mschema_column_names:
                    raise ValueError(f"Sensitive column appears in generated schema context: {sensitive_key}")
                if sensitive_key in descriptions.get("columns", {}):
                    raise ValueError(f"Sensitive column description present: {sensitive_key}")
    text = documents["mschema.txt"].decode("utf-8")
    for table in enriched["tables"]:
        for column in table["columns"]:
            pattern = rf"^\({re.escape(column['name'])}:"
            if column["sensitive"] and re.search(pattern, text, re.MULTILINE):
                raise ValueError(f"Sensitive column name present in M-Schema text: {column['name']}")
    if f"【Format Version】 {FORMAT_VERSION}" not in text:
        raise ValueError("M-Schema text has no format version")


def build_manifest(
    documents: dict[str, bytes],
    *,
    input_paths: list[str | Path],
    config_path: str | Path,
    postgres_version: str,
    model: str,
    reasoning_effort: str,
    base_url_host: str,
    prompt_version: str,
    database_schema: str,
    table_count: int,
    column_count: int,
) -> tuple[bytes, str]:
    input_hashes: dict[str, str] = {}
    for value in sorted([*map(str, input_paths), str(config_path)]):
        input_hashes[value] = _hash_bytes(Path(value).read_bytes())
    try:
        versions = {package: version(package) for package in ("schema-kit", "SQLAlchemy", "psycopg", "PyYAML", "jsonschema", "llama-index-core", "llama-index-llms-openai-like")}
    except PackageNotFoundError:
        versions = {}
    output_hashes = {name: _hash_bytes(data) for name, data in sorted(documents.items())}
    manifest = {
        "format_version": FORMAT_VERSION,
        "input_hashes": input_hashes,
        "output_hashes": output_hashes,
        "config_hash": input_hashes[str(config_path)],
        "tool_versions": {
            "python": f"{os.sys.version_info.major}.{os.sys.version_info.minor}.{os.sys.version_info.micro}",
            "packages": versions,
            "postgresql": postgres_version,
            "postgresql_schema": database_schema,
            "description_model": model,
            "description_reasoning_effort": reasoning_effort,
            "description_base_url_host": base_url_host,
            "description_temperature": 0,
            "description_prompt_version": prompt_version,
            "xiyan_dbdescgen_commit": "c38fb5e3d0a72b8ca7718d9e73ae0ae69bd085fb",
            "mschema_source": "XiYan MSchema @ c38fb5e3d0a72b8ca7718d9e73ae0ae69bd085fb",
            "mschema_reference_commit": "755751451be841f7a54f8b08c0a1f818b041a1c0",
        },
        "counts": {"tables": table_count, "columns": column_count},
    }
    data = _canonical_json(manifest)
    schema_doc = json.loads(_schema_path("manifest.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema_doc)
    Draft202012Validator(schema_doc).validate(json.loads(data))
    return data, _hash_bytes(data)


def write_documents(output_dir: str | Path, documents: dict[str, bytes], manifest: bytes) -> str:
    """Validate then atomically write canonical outputs; return manifest SHA-256."""
    validate_documents(documents)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    files = {**documents, "manifest.json": manifest}
    for name, data in files.items():
        with tempfile.NamedTemporaryFile("wb", dir=output, delete=False) as temp:
            temp.write(data)
            temp_name = temp.name
        os.replace(temp_name, output / name)
    return _hash_bytes(manifest)
