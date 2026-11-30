# FS-01 — Schema Discovery & Enrichment Requirements

## Objective

**R001** Extract database structure and enrich it with semantic and statistical metadata suitable for LLM-based Text-to-SQL.

## Target

**R002** The initial target is the Azraq banking database, comprising 26 tables.

## References

- SQLAlchemy — https://github.com/sqlalchemy/sqlalchemy (database introspection)
- M-Schema — https://github.com/XGenerationLab/M-Schema (structured schema representation)
- XiYan-DBDescGen — https://github.com/XGenerationLab/XiYan-DBDescGen (automatic table and column descriptions)

## Requirements

**R003** Use SQLAlchemy for database introspection, including:

- **R003.1** Tables.
- **R003.2** Columns and types.
- **R003.3** Constraints.
- **R003.4** Indexes.

**R004** Use M-Schema for structured schema representation.

**R005** Support external relationship metadata and preserve:

- **R005.1** Relationship endpoints.
- **R005.2** Cardinality.
- **R005.3** Provenance.
- **R005.4** Confidence.
- **R005.5** Validation status.
- **R005.6** Subtype filters.

**R006** Distinguish declared, verified, and inferred relationships.

**R007** Never expose unverified relationships as eligible JOIN paths.

**R008** Generate table and column descriptions using XiYan-DBDescGen where compatible.

**R009** Profile columns for:

- **R009.1** NULL counts and percentages.
- **R009.2** Distinct counts and cardinality.
- **R009.3** Representative categorical values and frequencies.
- **R009.4** Date ranges.
- **R009.5** Numeric ranges and precision.
- **R009.6** Table row counts.

**R010** Use database-native SQL and sampling where appropriate.

**R011** Exclude sensitive columns from generated context.

**R012** Store enriched metadata in a versionable, reproducible format.

## Acceptance Criteria

**R013** All target tables and columns are represented.

**R014** Schema and enrichment outputs are deterministic.

**R015** Relationship provenance and validation status are preserved.

**R016** Profiling results are reproducible and traceable.

**R017** No unsupported semantic or relationship assumptions are introduced.

## Resolved Questions

- **Q001 → R018** The schema definition is `data/azraq-schema.sql`; the approved Azraq snapshot is already loaded into the local PostgreSQL database. The pipeline connects to that local database for introspection and profiling.
- **Q002 → R019** External relationship metadata is supplied in `data/azraq-relationships.yaml`, including provenance, confidence, validation status and subtype filters.
- **Q003 → R020** XiYan-DBDescGen is a required pipeline stage. Its LLM is configured through OpenAI-compatible environment variables (`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`).
- **R021** Sensitive columns are declared in an explicit versioned YAML policy; unlisted columns are treated as non-sensitive.
- **R022** Enriched output is versioned JSON plus M-Schema JSON/text, accompanied by a reproducibility manifest.

## Clarifications

- **R018** The pipeline MUST connect only to a local PostgreSQL instance containing the approved Azraq snapshot and MUST NOT require or access a remote database. It MUST NOT reload or modify the source database during build.
- **R019** Relationship YAML MUST be the only external relationship source for the initial release; database-declared foreign keys remain a separate provenance source.
- **R020** Description generation MUST fail the build when XiYan-DBDescGen or its LLM configuration is unavailable; there is no silent placeholder fallback.
- **R021** Sensitive-column policy MUST be explicit and MUST NOT rely solely on name heuristics.
- **R022** Every canonical output MUST carry a format version and be serialized deterministically; generation inputs and model configuration MUST be recorded for reproducibility.

- **R023** The approved snapshot is identified by PostgreSQL schema `azraq_ba058d581b04d1d7`; introspection MUST be scoped to that schema and ignore unrelated schemas in the same database.
- **R023.1** The 26 CSV files under `data/azraq/` and the matching SQL/YAML metadata under `data/` describe the approved snapshot. The pipeline uses the preloaded local database as the query source and these metadata files as build inputs.
- **R023.2** Relationship statuses from the supplied metadata map `validated` to normalized `verified` and `needs_review` to normalized `unverified`; only normalized verified relationships are JOIN-eligible.

## Known Tension

**R008 + R020** require LLM-generated descriptions, while **R014** requires deterministic enrichment. The plan resolves this for structural and profiling outputs, and bounds description drift through pinned model/version, temperature 0, and a content-addressed response cache. Bitwise determinism of a remote LLM response cannot be guaranteed and will be recorded as a residual risk.
