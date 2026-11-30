from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from schema_kit.config import ProfileConfig
from schema_kit.introspect import introspect
from schema_kit.models import Column, ForeignKey, Index, SchemaModel, Table
from schema_kit.profile import profile_schema
from schema_kit.relationships import load_external_relationships, normalize_relationships
from schema_kit.sensitive import SensitiveColumn


def test_sqlalchemy_introspection_and_profile(postgres_engine, tmp_path):
    schema = introspect(postgres_engine)
    assert len(schema.tables) == 2
    customer = next(table for table in schema.tables if table.name == "customers")
    assert {column.name for column in customer.columns} >= {"id", "name", "ssn", "balance"}
    assert any(constraint.kind == "check" for constraint in customer.constraints)
    accounts = next(table for table in schema.tables if table.name == "accounts")
    assert any(index.name == "account_status_idx" for index in accounts.indexes)
    assert any(fk.referred_table == "customers" for table in schema.tables for fk in table.foreign_keys)

    policy = {("public", "customers", "ssn"): SensitiveColumn("public", "customers", "ssn")}
    profile = profile_schema(postgres_engine, schema, policy, ProfileConfig(), cache_dir=tmp_path / "cache")
    customers = next(table for table in profile["tables"] if table["table"] == "customers")
    assert customers["row_count"]["value"] == 2
    assert "ssn" not in {column["name"] for column in customers["columns"]}
    name = next(column for column in customers["columns"] if column["name"] == "name")
    assert name["metrics"]["null_count"]["value"] == 0
    assert name["metrics"]["distinct_count"]["value"] == 2
    assert {"query_id", "sql", "parameters", "method", "source_row_count", "schema_hash"} <= set(name["metrics"]["distinct_count"])
    created_at = next(column for column in customers["columns"] if column["name"] == "created_at")
    assert created_at["metrics"]["null_count"]["value"] == 1
    assert created_at["metrics"]["date_range"]["value"]["min"] == "2020-01-01"
    balance = next(column for column in customers["columns"] if column["name"] == "balance")
    assert balance["metrics"]["numeric_range"]["value"] == {"min": "10.25", "max": "20.75"}
    assert balance["metrics"]["declared_precision"]["value"] == {"precision": 9, "scale": 2}
    cached = profile_schema(postgres_engine, schema, policy, ProfileConfig(), cache_dir=tmp_path / "cache")
    assert profile == cached
    sampled = profile_schema(
        postgres_engine,
        schema,
        policy,
        ProfileConfig(sample_limit=1, sampling_enabled=True),
        sampling_enabled=True,
    )
    sampled_customers = next(table for table in sampled["tables"] if table["table"] == "customers")
    sampled_name = next(column for column in sampled_customers["columns"] if column["name"] == "name")
    assert sampled_name["metrics"]["distinct_count"]["method"] == "sampled"
    assert sampled_name["metrics"]["distinct_count"]["sample_size"] == 1


def test_relationship_contract_preserves_status_and_blocks_unverified(postgres_engine, tmp_path):
    schema = introspect(postgres_engine)
    relationship_file = tmp_path / "relationships.yaml"
    relationship_file.write_text(
        "relationships:\n"
        "  - source: {schema: public, table: accounts, columns: [customer_id]}\n"
        "    target: {schema: public, table: customers, columns: [id]}\n"
        "    cardinality: many_to_one\n"
        "    provenance: analyst\n"
        "    confidence: 0.8\n"
        "    validation: {status: unverified, evidence: [review_pending]}\n"
        "    origin: external\n",
        encoding="utf-8",
    )
    external = load_external_relationships(relationship_file)
    normalized = normalize_relationships(schema, external)
    external_rel = next(item for item in normalized if item.origin == "external")
    assert external_rel.validation_status == "unverified"
    assert external_rel.eligible_join is False
    assert all(item.origin == "declared" or not item.eligible_join for item in normalized)


def test_azraq_metadata_statuses_and_filters_are_normalized(postgres_engine, tmp_path):
    schema = introspect(postgres_engine)
    relationship_file = tmp_path / "azraq-relationships.yaml"
    relationship_file.write_text(
        "metadata_version: 2\n"
        "dataset: azraq\n"
        "relationships:\n"
        "  - id: accounts.customer_id__customers.id\n"
        "    from: {table: accounts, column: customer_id}\n"
        "    to: {table: customers, column: id}\n"
        "    target_filter: {column: id, equals: 1}\n"
        "    cardinality: many_to_one\n"
        "    confidence: 0.99\n"
        "    status: validated\n"
        "    evidence: [full_postgresql_validation]\n"
        "  - id: accounts.id__customers.id_review\n"
        "    from: {table: accounts, column: id}\n"
        "    to: {table: customers, column: id}\n"
        "    cardinality: many_to_one\n"
        "    confidence: 0.5\n"
        "    status: needs_review\n"
        "    evidence: [semantic_review_pending]\n",
        encoding="utf-8",
    )
    external = load_external_relationships(relationship_file, default_schema="public")
    normalized = normalize_relationships(schema, external)
    verified = next(item for item in normalized if item.source_id == "accounts.customer_id__customers.id")
    review = next(item for item in normalized if item.source_id == "accounts.id__customers.id_review")
    assert verified.validation_status == "verified"
    assert verified.eligible_join is True
    assert verified.evidence == ("full_postgresql_validation",)
    assert verified.subtype_filters == ({"schema": "public", "table": "customers", "column": "id", "equals": 1},)
    assert review.validation_status == "unverified"
    assert review.eligible_join is False


def test_introspection_can_scope_to_one_schema(postgres_engine):
    with postgres_engine.begin() as connection:
        connection.exec_driver_sql("CREATE SCHEMA unrelated_fixture")
        connection.exec_driver_sql("CREATE TABLE unrelated_fixture.extra (id integer)")
    try:
        schema = introspect(postgres_engine, schema_name="public")
        assert schema.schemas == ("public",)
        assert {table.name for table in schema.tables} == {"accounts", "customers"}
        with pytest.raises(ValueError, match="does not exist"):
            introspect(postgres_engine, schema_name="missing_fixture")
    finally:
        with postgres_engine.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA unrelated_fixture CASCADE")


def test_missing_relationship_endpoint_is_retained_as_rejected(postgres_engine):
    schema = introspect(postgres_engine)
    external = [{
        "source": {"schema": "public", "table": "accounts", "columns": ["missing"]},
        "target": {"schema": "public", "table": "customers", "columns": ["id"]},
        "cardinality": "many_to_one",
        "provenance": "fixture",
        "confidence": 1.0,
        "validation": {"status": "verified", "evidence": ["fixture"]},
        "origin": "inferred",
    }]
    result = normalize_relationships(schema, external)
    rejected = next(item for item in result if item.origin == "inferred")
    assert rejected.validation_status == "verified"
    assert rejected.effective_status == "rejected"
    assert rejected.eligible_join is False


def test_conflicting_duplicate_relationships_are_never_join_eligible():
    schema = SchemaModel(
        ("public",),
        (
            Table("public", "a", (Column("id", "INTEGER", False),), (), (), ()),
            Table("public", "b", (Column("a_id", "INTEGER", False),), (), (), ()),
        ),
    )
    base = {
        "source": {"schema": "public", "table": "b", "columns": ["a_id"]},
        "target": {"schema": "public", "table": "a", "columns": ["id"]},
        "cardinality": "many_to_one",
        "provenance": "source-a",
        "confidence": 0.9,
        "validation": {"status": "verified", "evidence": ["checked"]},
        "origin": "external",
    }
    conflict = {**base, "provenance": "source-b", "confidence": 0.8}
    normalized = normalize_relationships(schema, [base, conflict])
    assert len(normalized) == 2
    assert all(item.eligible_join is False for item in normalized)
    assert all("conflicting duplicate" in item.issues[0] for item in normalized)


def test_unique_index_proves_declared_relationship_cardinality():
    schema = SchemaModel(
        ("public",),
        (
            Table("public", "parent", (Column("id", "INTEGER", False),), (), (), ()),
            Table(
                "public", "child", (Column("parent_id", "INTEGER", False),), (),
                (Index("uq_child_parent", ("parent_id",), True),),
                (ForeignKey("fk_child_parent", ("parent_id",), "public", "parent", ("id",)),),
            ),
        ),
    )
    relationship = normalize_relationships(schema, [])[0]
    assert relationship.cardinality == "one_to_one"
