from __future__ import annotations

import json

from schema_kit.config import DescriptionConfig
from schema_kit.describe import generate_descriptions
from schema_kit.models import Column, SchemaModel, Table
from schema_kit.relationships import Endpoint, Relationship
from schema_kit.sensitive import SensitiveColumn
from schema_kit.serialize import build_documents, build_manifest, validate_documents


class FakeLLM:
    def __init__(self):
        self.prompts: list[str] = []

    def predict(self, prompt, **kwargs):
        self.prompts.append(prompt.format(**kwargs))
        return "```json\n" + json.dumps({"table_desc": "Customer records", "english_desc": "Customer display name"}) + "\n```"


def _sample():
    schema = SchemaModel(
        schemas=("public",),
        tables=(
            Table(
                "public",
                "customers",
                (
                    Column("id", "INTEGER", False, ordinal=1, primary_key=True),
                    Column("name", "VARCHAR(40)", False, ordinal=2),
                    Column("ssn", "VARCHAR(20)", False, default="'123-45-6789'", comment="identifier 123-45-6789", ordinal=3),
                ),
                (),
                (),
                (),
            ),
        ),
    )
    policy = {("public", "customers", "ssn"): SensitiveColumn("public", "customers", "ssn")}
    profile = {
        "format_version": "1.0",
        "schema_hash": "a" * 64,
        "config_hash": "b" * 64,
        "tables": [{
            "schema": "public", "table": "customers", "row_count": {"value": 1},
            "columns": [
                {"name": "id", "metrics": {"distinct_count": {"value": 1}}},
                {"name": "name", "metrics": {"categorical_values": {"value": [{"value": "Ada", "frequency": 1}]}}},
            ],
        }],
    }
    return schema, policy, profile


def test_xiyan_prompts_and_cache_exclude_sensitive_column_and_value(tmp_path, monkeypatch):
    schema, policy, profile = _sample()
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    config = DescriptionConfig(model="fake-model", base_url="https://example.invalid/v1")
    fake = FakeLLM()
    cache = tmp_path / "descriptions.json"
    result = generate_descriptions(schema, policy, profile, config, cache_file=cache, llm=fake)
    assert "public.customers.ssn" not in result["columns"]
    assert all("ssn" not in prompt and "123-45-6789" not in prompt for prompt in fake.prompts)
    assert result["base_url_host"] == "example.invalid"
    no_call = FakeLLM()
    assert generate_descriptions(schema, policy, profile, config, cache_file=cache, llm=no_call) == result
    assert no_call.prompts == []


def test_serialization_redacts_sensitive_metadata_and_validates():
    schema, policy, profile = _sample()
    relationship = Relationship(
        id="c" * 64,
        source=Endpoint("public", "customers", ("id",)),
        target=Endpoint("public", "customers", ("id",)),
        cardinality="one_to_one",
        provenance="fixture",
        confidence=1.0,
        origin="external",
        validation_status="unverified",
        effective_status="unverified",
        evidence=(),
        subtype_filters=(),
    )
    descriptions = {"format_version": "1.0", "tables": {"public.customers": "Customer records"}, "columns": {"public.customers.name": "Name"}}
    documents = build_documents("azraq", schema, [relationship], profile, policy, descriptions)
    validate_documents(documents)
    enriched = json.loads(documents["enriched-schema.json"])
    sensitive = enriched["tables"][0]["columns"][2]
    assert sensitive["sensitive"] is True
    assert sensitive["default"] is None
    assert sensitive["comment"] is None
    assert sensitive["description"] is None and sensitive["profile"] is None
    assert "ssn" not in documents["mschema.txt"].decode()
    normalized = json.loads(documents["relationships.json"])["relationships"][0]
    assert normalized["eligible_join"] is False


def test_xiyan_response_parser_does_not_evaluate_code():
    from schema_kit.vendor.xiyan_dbdescgen.utils import extract_simple_json_from_qwen

    assert extract_simple_json_from_qwen("```json\n__import__('os').system('touch /tmp/should-not-exist')\n```") == {}


def test_canonical_outputs_match_golden_fixtures():
    from pathlib import Path

    schema, policy, profile = _sample()
    relationship = Relationship(
        id="c" * 64,
        source=Endpoint("public", "customers", ("id",)),
        target=Endpoint("public", "customers", ("id",)),
        cardinality="one_to_one",
        provenance="fixture",
        confidence=1.0,
        origin="external",
        validation_status="unverified",
        effective_status="unverified",
        evidence=(),
        subtype_filters=(),
    )
    descriptions = {"format_version": "1.0", "tables": {"public.customers": "Customer records"}, "columns": {"public.customers.name": "Name"}}
    documents = build_documents("azraq", schema, [relationship], profile, policy, descriptions)
    inputs = Path("tests/fixtures/manifest_inputs")
    manifest, _ = build_manifest(
        documents,
        input_paths=[inputs / "schema.sql", inputs / "relationships.yaml", inputs / "sensitive.yaml"],
        config_path=inputs / "config.yaml",
        postgres_version="17.6",
        model="fake-model",
        reasoning_effort="low",
        base_url_host="example.invalid",
        prompt_version="fixture-prompt-v1",
        database_schema="public",
        table_count=1,
        column_count=3,
    )
    documents["manifest.json"] = manifest
    golden = Path("tests/fixtures/golden")
    assert set(documents) == {path.name for path in golden.iterdir()}
    for name, content in documents.items():
        assert (golden / name).read_bytes() == content
