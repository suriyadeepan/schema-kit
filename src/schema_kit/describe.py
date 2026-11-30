"""Generate XiYan descriptions from a schema sanitized by sensitive policy."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from llama_index.core.llms import LLM
from llama_index.llms.openai_like import OpenAILike

from schema_kit.config import DescriptionConfig
from schema_kit.models import SchemaModel
from schema_kit.sensitive import SensitiveColumn
from schema_kit.vendor.xiyan_dbdescgen.components import generate_column_desc, generate_table_desc
from schema_kit.vendor.xiyan_dbdescgen.default_prompts import (
    DEFAULT_COLUMN_DESC_GEN_ENGLISH_PROMPT,
    DEFAULT_TABLE_DESC_GEN_ENGLISH_PROMPT,
)
from schema_kit.vendor.xiyan_dbdescgen.mschema import MSchema
from schema_kit.vendor.xiyan_dbdescgen.type_engine import TypeEngine

XIYAN_COMMIT = "c38fb5e3d0a72b8ca7718d9e73ae0ae69bd085fb"


def _prompt_text(prompt: Any) -> str:
    return getattr(prompt, "template", str(prompt))


def _cache_key(sanitized_schema: dict[str, Any], config: DescriptionConfig) -> str:
    material = {
        "schema": sanitized_schema,
        "prompts": {
            "table": _prompt_text(DEFAULT_TABLE_DESC_GEN_ENGLISH_PROMPT),
            "column": _prompt_text(DEFAULT_COLUMN_DESC_GEN_ENGLISH_PROMPT),
        },
        "model": config.model,
        "base_url": config.base_url,
        "reasoning_effort": config.reasoning_effort,
        "temperature": 0,
        "upstream_commit": XIYAN_COMMIT,
    }
    data = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _safe_schema(
    schema: SchemaModel,
    policy: dict[tuple[str, str, str], SensitiveColumn],
    profiles: dict[str, Any],
) -> tuple[MSchema, dict[str, Any]]:
    mschema = MSchema(db_id="azraq", type_engine=TypeEngine())
    safe = {"tables": [], "foreign_keys": []}
    profile_tables = {
        (table["schema"], table["table"]): table
        for table in profiles.get("tables", [])
    }
    for table in schema.tables:
        table_key = f"{table.schema}.{table.name}"
        mschema.add_table(table_key, comment="")
        profile = profile_tables.get((table.schema, table.name), {})
        profile_columns = {column["name"]: column for column in profile.get("columns", [])}
        table_entry = {"schema": table.schema, "name": table.name, "columns": []}
        for column in table.columns:
            if (table.schema, table.name, column.name) in policy:
                continue
            column_profile = profile_columns.get(column.name, {}).get("metrics", {})
            categorical = column_profile.get("categorical_values", {}).get("value", [])
            examples = [entry["value"] for entry in categorical]
            description = ""
            mschema.add_field(
                table_key,
                column.name,
                field_type=column.data_type,
                primary_key=column.primary_key,
                nullable=column.nullable,
                default=column.default,
                comment=description,
                examples=examples,
            )
            table_entry["columns"].append({
                "name": column.name,
                "type": column.data_type,
                "nullable": column.nullable,
                "primary_key": column.primary_key,
                "examples": examples,
            })
        safe["tables"].append(table_entry)
    safe["tables"].sort(key=lambda item: (item["schema"], item["name"]))
    return mschema, safe


def generate_descriptions(
    schema: SchemaModel,
    policy: dict[tuple[str, str, str], SensitiveColumn],
    profiles: dict[str, Any],
    config: DescriptionConfig,
    *,
    cache_file: str | Path,
    llm: LLM | None = None,
) -> dict[str, Any]:
    """Generate English descriptions; fail on missing configuration or empty results."""
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key or not config.model or not config.base_url:
        raise ValueError("OPENAI_API_KEY, OPENAI_BASE_URL, and OPENAI_MODEL are required for description generation")
    mschema, safe_schema = _safe_schema(schema, policy, profiles)
    key = _cache_key(safe_schema, config)
    cache_path = Path(cache_file)
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("cache_key") == key:
            return cached
    model = llm or OpenAILike(
        model=config.model,
        api_base=config.base_url,
        api_key=api_key,
        temperature=0,
        reasoning_effort=config.reasoning_effort,
        is_chat_model=True,
    )
    descriptions: dict[str, Any] = {"tables": {}, "columns": {}}
    for table in schema.tables:
        table_key = f"{table.schema}.{table.name}"
        table_mschema = mschema.single_table_mschema(table_key, show_type_detail=True)
        table_description = generate_table_desc(
            table_name=table_key,
            table_mschema=table_mschema,
            llm=model,
            language="EN",
        )
        if not table_description:
            raise RuntimeError(f"XiYan returned an empty description for table {table_key}")
        descriptions["tables"][table_key] = table_description
        for column in table.columns:
            if (table.schema, table.name, column.name) in policy:
                continue
            safe_column = next(
                item for item in safe_schema["tables"]
                if item["schema"] == table.schema and item["name"] == table.name
            )["columns"]
            if not any(item["name"] == column.name for item in safe_column):
                continue
            profile_entry = next(
                (entry for entry in profiles.get("tables", [])
                 if entry["schema"] == table.schema and entry["table"] == table.name),
                {},
            )
            column_entry = next(
                (entry for entry in profile_entry.get("columns", []) if entry["name"] == column.name),
                {},
            )
            metrics = column_entry.get("metrics", {})
            field_info = [
                f"Column: {column.name}",
                f"Type: {column.data_type}",
                f"Nullable: {column.nullable}",
                f"Primary key: {column.primary_key}",
            ]
            for metric in ("null_count", "distinct_count", "numeric_range", "date_range", "categorical_values"):
                if metric in metrics:
                    field_info.append(f"{metric}: {metrics[metric]['value']}")
            column_description = generate_column_desc(
                field_name=column.name,
                field_info_str="\n".join(field_info),
                table_mschema=table_mschema,
                llm=model,
                language="EN",
            )
            if not column_description:
                raise RuntimeError(f"XiYan returned an empty description for column {table_key}.{column.name}")
            descriptions["columns"][f"{table_key}.{column.name}"] = column_description

    base_url = urlsplit(config.base_url)
    result = {
        "format_version": "1.0",
        "cache_key": key,
        "prompt_version": key,
        "upstream_commit": XIYAN_COMMIT,
        "model": config.model,
        "reasoning_effort": config.reasoning_effort,
        "base_url_host": base_url.hostname or "",
        "temperature": 0,
        **descriptions,
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=cache_path.parent, delete=False) as temp:
        json.dump(result, temp, ensure_ascii=False, sort_keys=True, indent=2)
        temp.write("\n")
        temp_name = temp.name
    os.replace(temp_name, cache_path)
    return result
