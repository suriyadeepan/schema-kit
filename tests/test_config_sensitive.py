from __future__ import annotations

import pytest

from schema_kit.config import ConfigError, load_config
from schema_kit.models import Column, SchemaModel, Table
from schema_kit.sensitive import load_sensitive_policy
from pathlib import Path


def _schema() -> SchemaModel:
    return SchemaModel(
        schemas=("public",),
        tables=(Table("public", "customers", (Column("ssn", "VARCHAR", False),), (), (), ()),),
    )


def test_default_config_loads_with_python_target_values():
    config = load_config("config/azraq.yaml")
    assert config.expected_tables == 26
    assert config.database_schema == "azraq_ba058d581b04d1d7"
    assert config.profile.sampling_enabled is False
    assert config.database_url.endswith("/azraq")


def test_config_rejects_remote_database(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        "dataset: test\nschema_dump: schema.sql\nrelationships: rel.yaml\n"
        "sensitive_columns: sensitive.yaml\noutput_dir: out\n"
        "database_url: postgresql+psycopg://user:secret@example.com/db\n"
        "database_schema: public\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="local PostgreSQL"):
        load_config(path)


def test_sensitive_policy_is_explicit_and_rejects_stale_entries(tmp_path):
    path = tmp_path / "sensitive.yaml"
    path.write_text("version: 1\ncolumns:\n  - name: public.customers.ssn\n    reason: direct identifier\n", encoding="utf-8")
    policy = load_sensitive_policy(path, _schema())
    assert ("public", "customers", "ssn") in policy
    path.write_text("version: 1\ncolumns:\n  - name: public.customers.missing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown column"):
        load_sensitive_policy(path, _schema())


def test_packaged_json_schemas_match_project_contracts():
    project_schemas = Path("schemas")
    package_schemas = Path("src/schema_kit/schemas")
    assert {path.name for path in project_schemas.glob("*.json")} == {path.name for path in package_schemas.glob("*.json")}
    for path in project_schemas.glob("*.json"):
        assert path.read_bytes() == (package_schemas / path.name).read_bytes()
