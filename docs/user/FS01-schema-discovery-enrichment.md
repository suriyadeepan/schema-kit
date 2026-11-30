# FS-01 — Schema Discovery & Enrichment

**Objective:** Extract database structure and enrich it with semantic and statistical metadata suitable for LLM-based Text-to-SQL.

**Initial Target:** Azraq banking database (26 tables).

## References
- [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) — Database introspection.
- [M-Schema](https://github.com/XGenerationLab/M-Schema) — Structured schema representation.
- [XiYan-DBDescGen](https://github.com/XGenerationLab/XiYan-DBDescGen) — Automatic table and column descriptions.

## Requirements

- Use SQLAlchemy for database introspection: tables, columns, types, constraints and indexes.
- Use M-Schema for structured schema representation.
- Support external relationship metadata; preserve endpoints, cardinality, provenance, confidence, validation status and subtype filters.
- Distinguish declared, verified and inferred relationships. Never expose unverified relationships as eligible JOIN paths.
- Generate table and column descriptions using XiYan-DBDescGen where compatible.
- Profile columns for:
  - NULL counts and percentages.
  - Distinct counts and cardinality.
  - Representative categorical values and frequencies.
  - Date ranges.
  - Numeric ranges and precision.
  - Table row counts.
- Use database-native SQL and sampling where appropriate.
- Exclude sensitive columns from generated context.
- Store enriched metadata in a versionable, reproducible format.

## Acceptance Criteria

- All target tables and columns are represented.
- Schema and enrichment outputs are deterministic.
- Relationship provenance and validation status are preserved.
- Profiling results are reproducible and traceable.
- No unsupported semantic or relationship assumptions are introduced.
