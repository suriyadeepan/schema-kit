"""Build and offline validation orchestration."""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text

from schema_kit.config import BuildConfig
from schema_kit.describe import generate_descriptions
from schema_kit.introspect import introspect
from schema_kit.profile import profile_schema
from schema_kit.relationships import load_external_relationships, normalize_relationships
from schema_kit.sensitive import load_sensitive_policy
from schema_kit.serialize import (
    build_documents,
    build_manifest,
    validate_documents,
    write_documents,
)

logger = logging.getLogger(__name__)


def _load_dump() -> None:
    script = Path(__file__).parents[2] / "scripts" / "load_azraq.sh"
    subprocess.run(["bash", str(script)], check=True)


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_dataset(
    config: BuildConfig,
    *,
    skip_describe: bool = False,
    profile_only: bool = False,
    allow_table_count_change: bool = False,
    load_dump: bool = True,
) -> None:
    if not config.schema_dump.is_file():
        raise ValueError(f"Schema dump not found: {config.schema_dump}")
    if not config.relationships.is_file():
        raise ValueError(f"Relationship metadata not found: {config.relationships}")
    if not config.sensitive_columns.is_file():
        raise ValueError(f"Sensitive-column policy not found: {config.sensitive_columns}")
    if load_dump:
        logger.info("Loading approved schema dump into local PostgreSQL")
        _load_dump()

    engine = create_engine(config.database_url, pool_pre_ping=True)
    try:
        logger.info("Introspecting PostgreSQL schema")
        schema = introspect(engine)
        if len(schema.tables) != config.expected_tables:
            message = f"Expected {config.expected_tables} tables, found {len(schema.tables)}; no tables were omitted"
            if not allow_table_count_change:
                raise ValueError(f"{message}; pass --allow-table-count-change to accept this difference")
            logger.warning("%s (explicitly allowed)", message)
        logger.info("Loading and validating relationship metadata")
        external = load_external_relationships(config.relationships)
        relationships = normalize_relationships(schema, external)
        logger.info("Loading explicit sensitive-column policy")
        policy = load_sensitive_policy(config.sensitive_columns, schema)
        logger.info("Profiling non-sensitive columns")
        profile = profile_schema(
            engine,
            schema,
            policy,
            config.profile,
            cache_dir=config.output_dir / ".profile-cache",
        )
        if profile_only:
            dev_dir = config.output_dir / ".dev"
            dev_dir.mkdir(parents=True, exist_ok=True)
            (dev_dir / "profile.json").write_bytes(_json_bytes(profile))
            logger.info("Development-only profile written to %s", dev_dir / "profile.json")
            return
        if skip_describe:
            partial = {
                "schema.json": _json_bytes({"format_version": "1.0", **schema.to_dict()}),
                "relationships.json": _json_bytes({"format_version": "1.0", "relationships": [r.to_dict() for r in relationships]}),
                "profile.json": _json_bytes({"format_version": "1.0", **profile}),
            }
            dev_dir = config.output_dir / ".dev"
            dev_dir.mkdir(parents=True, exist_ok=True)
            for name, value in partial.items():
                (dev_dir / name).write_bytes(value)
            logger.info("Development-only outputs written to %s; canonical build is incomplete", dev_dir)
            return

        logger.info("Generating descriptions through XiYan-DBDescGen")
        try:
            descriptions = generate_descriptions(
                schema,
                policy,
                profile,
                config.description,
                cache_file=config.output_dir / "descriptions.json",
            )
        except ValueError:
            raise
        except Exception:
            raise RuntimeError("XiYan description generation failed; details withheld to protect prompt data") from None
        documents = build_documents(config.dataset, schema, relationships, profile, policy, descriptions)
        with engine.connect() as connection:
            postgres_version = str(connection.execute(text("SHOW server_version")).scalar_one())
        column_count = sum(len(table.columns) for table in schema.tables)
        input_paths = [config.schema_dump, config.relationships, config.sensitive_columns]
        manifest, _ = build_manifest(
            documents,
            input_paths=input_paths,
            config_path=config.config_path,
            postgres_version=postgres_version,
            model=config.description.model,
            base_url_host=descriptions.get("base_url_host", ""),
            prompt_version=descriptions.get("prompt_version", ""),
            table_count=len(schema.tables),
            column_count=column_count,
        )
        manifest_digest = write_documents(config.output_dir, documents, manifest)
        logger.info("Complete build written to %s (manifest SHA-256 %s)", config.output_dir, manifest_digest)
    finally:
        engine.dispose()


def validate_dataset(config: BuildConfig) -> None:
    output = config.output_dir
    required = (
        "schema.json",
        "relationships.json",
        "profile.json",
        "enriched-schema.json",
        "descriptions.json",
        "mschema.json",
        "mschema.txt",
        "manifest.json",
    )
    missing = [name for name in required if not (output / name).is_file()]
    if missing:
        raise ValueError(f"Canonical output is incomplete; missing: {', '.join(missing)}")
    documents = {name: (output / name).read_bytes() for name in required if name != "manifest.json"}
    validate_documents(documents)
    manifest_bytes = (output / "manifest.json").read_bytes()
    manifest_schema = json.loads((Path(__file__).parent / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(manifest_schema)
    manifest = json.loads(manifest_bytes)
    Draft202012Validator(manifest_schema).validate(manifest)
    if manifest.get("format_version") != "1.0":
        raise ValueError("Unsupported manifest format version")
    expected_inputs = {
        str(config.schema_dump),
        str(config.relationships),
        str(config.sensitive_columns),
        str(config.config_path),
    }
    input_hashes = manifest.get("input_hashes", {})
    if not expected_inputs.issubset(input_hashes):
        missing_inputs = sorted(expected_inputs - set(input_hashes))
        raise ValueError(f"Manifest is missing required input hashes: {', '.join(missing_inputs)}")
    if manifest.get("config_hash") != input_hashes.get(str(config.config_path)):
        raise ValueError("Manifest config_hash does not match the configuration input hash")
    expected_outputs = set(documents)
    if set(manifest.get("output_hashes", {})) != expected_outputs:
        raise ValueError("Manifest output hashes do not cover every canonical payload artifact")
    for name, digest in manifest.get("output_hashes", {}).items():
        if name not in required or name == "manifest.json":
            raise ValueError(f"Manifest contains an unsupported output hash entry: {name}")
        actual = hashlib.sha256((output / name).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Output hash mismatch: {name}")
    for name, digest in input_hashes.items():
        path = Path(name)
        if not path.is_file():
            raise ValueError(f"Manifest input is missing: {name}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Input hash mismatch: {name}")
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    logger.info("Canonical artifacts and manifest hashes are valid (manifest SHA-256 %s)", manifest_digest)
