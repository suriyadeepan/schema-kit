"""Typed configuration loading for schema discovery builds."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.engine import make_url

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class ConfigError(ValueError):
    """Raised when configuration is malformed or unsafe."""


@dataclass(frozen=True)
class ProfileConfig:
    categorical_top_n: int = 20
    string_max_length: int = 256
    sample_limit: int = 10_000
    sampling_enabled: bool = False


@dataclass(frozen=True)
class DescriptionConfig:
    model: str = ""
    base_url: str = ""
    reasoning_effort: str = "low"


@dataclass(frozen=True)
class BuildConfig:
    config_path: Path
    dataset: str
    expected_tables: int
    schema_dump: Path
    relationships: Path
    sensitive_columns: Path
    output_dir: Path
    database_url: str
    database_schema: str
    profile: ProfileConfig
    description: DescriptionConfig


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        def replace(match: re.Match[str]) -> str:
            name, default = match.groups()
            result = os.environ.get(name)
            if result is None:
                result = default
            if result is None:
                raise ConfigError(f"Required environment variable {name} is not set")
            return result

        return _ENV_PATTERN.sub(replace, value)
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    return value


def _positive_int(section: dict[str, Any], key: str, default: int) -> int:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigError(f"{key} must be a positive integer")
    return value


def load_config(path: str | Path) -> BuildConfig:
    """Load and validate a build YAML file, resolving paths from the cwd."""
    config_path = Path(path)
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Cannot read config file: {config_path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in config file: {config_path}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("Config root must be a mapping")
    allowed = {
        "dataset", "expected_tables", "schema_dump", "relationships", "sensitive_columns",
        "output_dir", "database_url", "database_schema", "profile", "description",
    }
    unexpected = set(raw) - allowed
    if unexpected:
        raise ConfigError(f"Unknown config fields: {', '.join(sorted(unexpected))}")
    raw = _expand_env(raw)

    required = (
        "dataset", "schema_dump", "relationships", "sensitive_columns",
        "output_dir", "database_url", "database_schema",
    )
    missing = [key for key in required if not raw.get(key)]
    if missing:
        raise ConfigError(f"Missing config fields: {', '.join(missing)}")
    try:
        db_url = make_url(str(raw["database_url"]))
    except Exception as exc:
        raise ConfigError("database_url is not a valid SQLAlchemy URL") from exc
    if not db_url.drivername.startswith("postgresql"):
        raise ConfigError("database_url must use PostgreSQL")
    if db_url.host not in (None, "localhost", "127.0.0.1", "::1"):
        raise ConfigError("database_url must point to a local PostgreSQL server")
    dataset = raw["dataset"]
    if not isinstance(dataset, str) or not dataset.strip():
        raise ConfigError("dataset must be a non-empty string")
    database_schema = raw["database_schema"]
    if not isinstance(database_schema, str) or not database_schema.strip():
        raise ConfigError("database_schema must be a non-empty string")
    expected_tables = raw.get("expected_tables", 26)
    if isinstance(expected_tables, bool) or not isinstance(expected_tables, int) or expected_tables <= 0:
        raise ConfigError("expected_tables must be a positive integer")

    profile_raw = raw.get("profile", {})
    description_raw = raw.get("description", {})
    if not isinstance(profile_raw, dict) or not isinstance(description_raw, dict):
        raise ConfigError("profile and description must be mappings")
    profile = ProfileConfig(
        categorical_top_n=_positive_int(profile_raw, "categorical_top_n", 20),
        string_max_length=_positive_int(profile_raw, "string_max_length", 256),
        sample_limit=_positive_int(profile_raw, "sample_limit", 10_000),
        sampling_enabled=profile_raw.get("sampling_enabled", False),
    )
    if not isinstance(profile.sampling_enabled, bool):
        raise ConfigError("sampling_enabled must be a boolean")
    for key in ("model", "base_url", "reasoning_effort"):
        if key in description_raw and not isinstance(description_raw[key], str):
            raise ConfigError(f"description.{key} must be text")
    reasoning_effort = str(description_raw.get("reasoning_effort", "low"))
    if reasoning_effort not in {"none", "minimal", "low", "medium", "high", "xhigh"}:
        raise ConfigError("description.reasoning_effort must be one of none, minimal, low, medium, high, xhigh")
    description = DescriptionConfig(
        model=str(description_raw.get("model", "")),
        base_url=str(description_raw.get("base_url", "")),
        reasoning_effort=reasoning_effort,
    )
    return BuildConfig(
        config_path=config_path,
        dataset=dataset,
        expected_tables=expected_tables,
        schema_dump=Path(raw["schema_dump"]),
        relationships=Path(raw["relationships"]),
        sensitive_columns=Path(raw["sensitive_columns"]),
        output_dir=Path(raw["output_dir"]),
        database_url=db_url.render_as_string(hide_password=False),
        database_schema=database_schema,
        profile=profile,
        description=description,
    )
