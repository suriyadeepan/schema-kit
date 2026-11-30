from __future__ import annotations

import json
import pytest

from schema_kit.config import BuildConfig, DescriptionConfig, ProfileConfig
from schema_kit import pipeline


def test_complete_pipeline_build_and_offline_validation(postgres_engine, tmp_path, monkeypatch):
    dump = tmp_path / "azraq-schema.sql"
    dump.write_text("-- fixture dump hash input\n", encoding="utf-8")
    relationships = tmp_path / "relationships.yaml"
    relationships.write_text("relationships: []\n", encoding="utf-8")
    sensitive = tmp_path / "sensitive.yaml"
    sensitive.write_text("version: 1\ncolumns:\n  - name: public.customers.ssn\n", encoding="utf-8")
    config_path = tmp_path / "azraq.yaml"
    config_path.write_text("dataset: fixture\n", encoding="utf-8")
    output = tmp_path / "out"
    config = BuildConfig(
        config_path=config_path,
        dataset="fixture",
        expected_tables=2,
        schema_dump=dump,
        relationships=relationships,
        sensitive_columns=sensitive,
        output_dir=output,
        database_url=postgres_engine.url.render_as_string(hide_password=False),
        profile=ProfileConfig(),
        description=DescriptionConfig("fake-model", "https://example.invalid/v1"),
    )

    def fake_descriptions(schema, policy, profiles, description_config, *, cache_file):
        return {
            "format_version": "1.0",
            "cache_key": "f" * 64,
            "prompt_version": "fake-prompt-v1",
            "upstream_commit": "fixture",
            "model": description_config.model,
            "base_url_host": "example.invalid",
            "temperature": 0,
            "tables": {f"{table.schema}.{table.name}": "Fixture table" for table in schema.tables},
            "columns": {
                f"{table.schema}.{table.name}.{column.name}": "Fixture column"
                for table in schema.tables
                for column in table.columns
                if (table.schema, table.name, column.name) not in policy
            },
        }

    monkeypatch.setattr(pipeline, "generate_descriptions", fake_descriptions)
    pipeline.build_dataset(config, load_dump=False)
    pipeline.validate_dataset(config)
    first_build = {path.name: path.read_bytes() for path in output.iterdir() if path.is_file()}
    pipeline.build_dataset(config, load_dump=False)
    pipeline.validate_dataset(config)
    second_build = {path.name: path.read_bytes() for path in output.iterdir() if path.is_file()}
    assert first_build == second_build
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"] == {"tables": 2, "columns": 8}
    assert "manifest.json" not in manifest["output_hashes"]
    assert set(manifest["output_hashes"]) == {
        "schema.json", "relationships.json", "profile.json", "enriched-schema.json",
        "descriptions.json", "mschema.json", "mschema.txt",
    }
    assert manifest["config_hash"] == manifest["input_hashes"][str(config_path)]
    manifest_path = output / "manifest.json"
    original_manifest = manifest_path.read_bytes()
    manifest["input_hashes"] = {}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="missing required input hashes"):
        pipeline.validate_dataset(config)
    manifest_path.write_bytes(original_manifest)
