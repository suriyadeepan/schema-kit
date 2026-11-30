"""Database-native, deterministic table and column profiling."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Enum, LargeBinary, MetaData, Numeric, String, Table as SATable, Time
from sqlalchemy import Engine, func, select

from schema_kit.config import ProfileConfig
from schema_kit.models import SchemaModel
from schema_kit.sensitive import SensitiveColumn


def _canonical_hash(value: Any) -> str:
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def _query_trace(statement: Any, dialect: Any, *, schema_hash: str, method: str, row_count: int) -> dict[str, Any]:
    compiled = statement.compile(dialect=dialect)
    sql = str(compiled)
    query_id = hashlib.sha256(sql.encode("utf-8")).hexdigest()[:16]
    return {
        "query_id": query_id,
        "sql": sql,
        "parameters": dict(sorted(compiled.params.items())),
        "method": method,
        "source_row_count": row_count,
        "schema_hash": schema_hash,
    }


def profile_schema(
    engine: Engine,
    schema: SchemaModel,
    policy: dict[tuple[str, str, str], SensitiveColumn],
    config: ProfileConfig,
    *,
    cache_dir: str | Path | None = None,
    sampling_enabled: bool | None = None,
) -> dict[str, Any]:
    """Profile all non-sensitive columns; cache against schema and policy/config hashes."""
    if sampling_enabled is None:
        sampling_enabled = config.sampling_enabled
    schema_hash = _canonical_hash(schema.to_dict())
    config_payload = {
        "categorical_top_n": config.categorical_top_n,
        "string_max_length": config.string_max_length,
        "sample_limit": config.sample_limit,
        "sampling_enabled": sampling_enabled,
        "sensitive_columns": sorted(".".join(key) for key in policy),
    }
    config_hash = _canonical_hash(config_payload)
    cache_key = hashlib.sha256(f"{schema_hash}:{config_hash}".encode()).hexdigest()
    cache_path = Path(cache_dir) / f"{cache_key}.json" if cache_dir is not None else None
    if cache_path is not None and cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if cached.get("schema_hash") == schema_hash and cached.get("config_hash") == config_hash:
            return cached

    table_results: list[dict[str, Any]] = []
    metadata = MetaData()
    with engine.connect() as connection:
        for model in schema.tables:
            reflected = SATable(model.name, metadata, schema=model.schema, autoload_with=connection)
            full_count_stmt = select(func.count()).select_from(reflected)
            table_row_count = int(connection.execute(full_count_stmt).scalar_one())
            full_trace = _query_trace(full_count_stmt, connection.dialect, schema_hash=schema_hash, method="exact", row_count=table_row_count)
            if sampling_enabled and table_row_count > config.sample_limit:
                ordering = [reflected.c[col.name] for col in model.columns if col.primary_key]
                if not ordering:
                    ordering = [reflected.c[col.name] for col in model.columns]
                sample_stmt = select(*reflected.c).order_by(*ordering).limit(config.sample_limit)
                profile_source = sample_stmt.subquery("profile_sample")
                method = "sampled"
            else:
                profile_source = reflected
                method = "exact"

            columns: list[dict[str, Any]] = []
            for model_column in model.columns:
                if (model.schema, model.name, model_column.name) in policy:
                    continue
                source_column = profile_source.c[model_column.name]
                stats_stmt = select(func.count(), func.count(source_column), func.count(func.distinct(source_column))).select_from(profile_source)
                count_rows, non_null_count, distinct_count = connection.execute(stats_stmt).one()
                trace = _query_trace(stats_stmt, connection.dialect, schema_hash=schema_hash, method=method, row_count=table_row_count)
                metric_base = {**trace, "sample_size": int(count_rows) if method == "sampled" else None}
                metrics: dict[str, Any] = {
                    "null_count": {"value": int(count_rows - non_null_count), **metric_base},
                    "null_percent": {"value": (100.0 * (count_rows - non_null_count) / count_rows) if count_rows else 0.0, **metric_base},
                    "distinct_count": {"value": int(distinct_count), **metric_base},
                    "cardinality": {"value": (distinct_count / count_rows) if count_rows else 0.0, **metric_base},
                }
                type_value = reflected.c[model_column.name].type
                if isinstance(type_value, (String, Enum, Boolean)) and not isinstance(type_value, LargeBinary):
                    top_stmt = (
                        select(source_column, func.count().label("frequency"))
                        .where(source_column.is_not(None))
                        .group_by(source_column)
                        .order_by(func.count().desc(), source_column.asc())
                        .limit(config.categorical_top_n)
                    )
                    top_values = []
                    for value, frequency in connection.execute(top_stmt):
                        rendered = _json_value(value)
                        if isinstance(rendered, str):
                            rendered = rendered[: config.string_max_length]
                        top_values.append({"value": rendered, "frequency": int(frequency)})
                    top_trace = _query_trace(top_stmt, connection.dialect, schema_hash=schema_hash, method=method, row_count=table_row_count)
                    metrics["categorical_values"] = {"value": top_values, **top_trace, "sample_size": metric_base["sample_size"]}
                if isinstance(type_value, (Date, DateTime, Time)):
                    range_stmt = select(func.min(source_column), func.max(source_column)).select_from(profile_source)
                    minimum, maximum = connection.execute(range_stmt).one()
                    range_trace = _query_trace(range_stmt, connection.dialect, schema_hash=schema_hash, method=method, row_count=table_row_count)
                    metrics["date_range"] = {"value": {"min": _json_value(minimum), "max": _json_value(maximum)}, **range_trace, "sample_size": metric_base["sample_size"]}
                if isinstance(type_value, Numeric):
                    range_stmt = select(func.min(source_column), func.max(source_column)).select_from(profile_source)
                    minimum, maximum = connection.execute(range_stmt).one()
                    range_trace = _query_trace(range_stmt, connection.dialect, schema_hash=schema_hash, method=method, row_count=table_row_count)
                    metrics["numeric_range"] = {"value": {"min": _json_value(minimum), "max": _json_value(maximum)}, **range_trace, "sample_size": metric_base["sample_size"]}
                    metrics["declared_precision"] = {"value": {"precision": model_column.precision, "scale": model_column.scale}, **metric_base}
                columns.append({"name": model_column.name, "metrics": metrics})

            table_results.append({
                "schema": model.schema,
                "table": model.name,
                "row_count": {"value": table_row_count, **full_trace},
                "columns": columns,
            })

    result = {"format_version": "1.0", "schema_hash": schema_hash, "config_hash": config_hash, "tables": table_results}
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=cache_path.parent, delete=False) as temp:
            json.dump(result, temp, ensure_ascii=False, sort_keys=True, indent=2)
            temp.write("\n")
            temp_name = temp.name
        os.replace(temp_name, cache_path)
    return result
