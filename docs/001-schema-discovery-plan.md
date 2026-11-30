# FS-01 — Schema Discovery & Enrichment Plan

**Feature:** FS-01  
**Branch:** `feat/schema-enrich`  
**Requirements:** `docs/001-schema-discovery-requirements.md`  
**Status:** Approved — implementation in progress.

## 1. Scope

Build an offline, reproducible pipeline that:

1. Connects to the approved, already loaded Azraq snapshot in local PostgreSQL without modifying it.
2. Introspects tables, columns, types, constraints and indexes via SQLAlchemy.
3. Loads external relationship metadata from YAML and normalizes eligibility.
4. Profiles columns and tables with database-native SQL.
5. Excludes sensitive columns from LLM context using an explicit YAML policy.
6. Generates table/column descriptions through a pinned XiYan-DBDescGen.
7. Emits versioned JSON, M-Schema JSON/text and a reproducibility manifest.

Out of scope: SQL generation, question answering, FS-02/FS-03, remote database access, relationship inference heuristics, UI.

## 2. Inputs and Outputs

### Inputs (user-owned source files)

| Path | Purpose |
| --- | --- |
| `data/azraq-schema.sql` | Schema reference and column inventory (R018) |
| `data/azraq-relationships.yaml` | External relationship metadata (R019) |
| `data/azraq/` | Local symlink to the 26 CSV files represented in the approved database snapshot (R023) |
| `config/azraq.yaml` | Pipeline configuration |
| `config/sensitive-columns.yaml` | Explicit sensitive-column policy (R021) |

The source database is local PostgreSQL at `127.0.0.1:55432`, database `azraq`, schema `azraq_ba058d581b04d1d7`. The build is read-only with respect to that database. The snapshot and relationship-validation manifests in the adjacent `triage-sql/data/manifest/` directory identify the same snapshot.

### Outputs (`data/index/azraq/`, configurable)

| File | Content |
| --- | --- |
| `schema.json` | Normalized introspection: tables, columns, constraints, indexes |
| `relationships.json` | Normalized relationships with provenance, validation and eligibility |
| `profile.json` | Table/column statistics and query traceability |
| `enriched-schema.json` | Canonical combined metadata, including sensitive-column flags |
| `mschema.json` | XiYan/M-Schema structured representation |
| `mschema.txt` | LLM-facing M-Schema text with sensitive columns omitted |
| `descriptions.json` | Pinned model/config metadata plus generated descriptions |
| `manifest.json` | Input hashes, tool versions, config hash, output hashes, counts |

Canonical JSON is UTF-8, 2-space indented, sorted keys, trailing newline, no wall-clock timestamp by default (R014). Optional timestamps use `SOURCE_DATE_EPOCH` and are excluded from output digests.

## 3. Implementation Approach

### P001 — Project foundation

- **P001.1** Add dependencies: `SQLAlchemy`, `psycopg[binary]`, `PyYAML`, `jsonschema`, `llama-index-core`, `llama-index-llms-openai-like` (or the narrowest compatible OpenAI adapter), `pytest`, `testcontainers[postgres]`.
- **P001.2** Add `schema_kit.config` with typed config loading/validation and env interpolation for secrets.
- **P001.3** Add `schema_kit.cli` with `build` and `validate` commands wired to `schema-kit`.
- **P001.4** Add `config/azraq.yaml` and `config/sensitive-columns.yaml` templates.
- **P001.5** Keep generated artifacts out of Git except small golden fixtures; `data/index/` is already ignored.

### P002 — Existing local Azraq database

- **P002.1** Connect to the user-provided PostgreSQL instance through a loopback-only `DATABASE_URL`.
- **P002.2** Require the configured snapshot schema to exist and contain the expected table count before profiling; never silently inspect unrelated schemas.
- **P002.3** Do not create, truncate, or reload tables during build.
- **P002.4** Record PostgreSQL version and snapshot schema in `manifest.json`; hash the SQL/YAML/config inputs.

### P003 — SQLAlchemy introspection

- **P003.1** Implement `schema_kit.introspect` using `Inspector` for tables, columns, types, nullability, defaults, comments, primary keys, unique constraints, foreign keys and indexes (R003), scoped to the configured snapshot schema.
- **P003.2** Normalize into immutable dataclasses in `schema_kit.models`: `SchemaModel`, `Table`, `Column`, `Constraint`, `Index`, `ForeignKey`.
- **P003.3** Preserve declared foreign keys as relationships with `origin: declared`, `validation.status: verified`, evidence `postgres_fk_constraint` (R006, R015).
- **P003.4** Preserve schema/table/column ordering from introspection; sort multi-value lists deterministically for serialization.
- **P003.5** Validate the target count (26 tables) and report mismatches without silently dropping tables (R013).

The source DDL declares no primary or foreign keys. The relationship-validation report records 29 external relationships for this snapshot: 27 validated and 2 needing review. No declared-FK validation policy is needed for this dataset.

### P004 — Relationship metadata and eligibility

- **P004.1** Define the YAML contract in `schemas/relationships.schema.json`; load with strict validation.
- **P004.2** Normalize each relationship to: endpoints (schema/table/columns), cardinality, provenance, confidence, `origin` (`declared`, `external`, `inferred`), validation status/evidence, and subtype filters (R005).
- **P004.2a** Accept the supplied source keys `from`, `to`, `status`, and `target_filter`; preserve source evidence and map `validated`/`needs_review` to normalized `verified`/`unverified` respectively (R019, R023.2).
- **P004.3** Validate endpoint existence, column existence, cardinality values, confidence range and filter column references.
- **P004.4** Compute `eligible_join: true` only when `validation.status == verified` (R007). Rejected, unverified or malformed relationships are retained in output but never eligible.
- **P004.5** Merge declared FKs and external relationships by stable ID derived from endpoints + origin; report duplicates/conflicts explicitly.
- **P004.6** Preserve subtype filters verbatim in output; validate that their columns exist but do not evaluate them against data in FS-01.
- **P004.7** Do not infer relationships automatically in FS-01; `origin: inferred` is accepted only if supplied with explicit validation evidence.

### P005 — Profiling

- **P005.1** Implement `schema_kit.profile` with per-column SQL generation and bound parameters.
- **P005.2** Collect table row counts; NULL count/percentage; distinct count; representative categorical values/frequencies; date min/max; numeric min/max and declared precision/scale (R009).
- **P005.3** Default to exact scans for the 26-table target. Optional sampling uses a deterministic order (primary key or all columns) plus a fixed limit, and marks `method: sampled` with sample size.
- **P005.4** Top-N categorical cap and string truncation are configurable and recorded; values are ordered by frequency desc then value asc (R014).
- **P005.5** Store `query_id`, parameterized SQL, method, source row count and schema hash for each metric (R016).
- **P005.6** Skip sensitive columns entirely from profiling (R011, R021).
- **P005.7** Cache profile results by schema hash + config hash; invalidate on change.

### P006 — Sensitive-column policy

- **P006.1** Define `config/sensitive-columns.yaml` with explicit `schema.table.column` entries and optional reason.
- **P006.2** Validate every entry exists; fail on stale entries.
- **P006.3** In canonical `enriched-schema.json`, represent sensitive columns with name/type/constraint metadata but `sensitive: true`, `description: null`, no examples and no profile.
- **P006.4** Exclude sensitive columns and their values from all LLM prompt construction, `mschema.txt`, and description generation (R011).
- **P006.5** Never send row data for sensitive columns to the LLM; sanitize any sampled table previews before generation.

### P007 — XiYan-DBDescGen integration

- **P007.1** Vendor XiYan-DBDescGen at commit `c38fb5e3d0a72b8ca7718d9e73ae0ae69bd085fb` under `src/schema_kit/vendor/xiyan_dbdescgen/`, preserving its Apache-2.0 license and recording the upstream URL/commit.
- **P007.2** Adapt vendored imports to package-relative imports. Generate descriptions from the sanitized M-Schema with XiYan's table/column description functions; do not invoke its whole-schema engine or any row-preview path.
- **P007.3** Configure the required LLM through OpenAI-compatible env vars: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` (R020); accept `OPENAI_REASONING_EFFORT` and default it to `low`. Fail fast if required settings are missing.
- **P007.4** Run generation on a sanitized schema (no sensitive columns) and non-sensitive profile metrics; persist `descriptions.json` and the manifest with model name, reasoning effort, base URL host, temperature, prompt version and upstream commit.
- **P007.5** Use temperature 0 and a content-addressed cache keyed by sanitized schema + prompts + model configuration, including reasoning effort. A cache hit must reproduce byte-identical descriptions.
- **P007.6** Merge descriptions back into the full enriched schema by table/column; sensitive columns remain undescribed.
- **P007.7** Do not silently fall back to placeholder descriptions when generation fails (R020).

### P008 — M-Schema and serialization

- **P008.1** Use the pinned M-Schema representation from `XGenerationLab/M-Schema` commit `755751451be841f7a54f8b08c0a1f818b041a1c0` (or the compatible MSchema class vendored with XiYan) for `mschema.json` and `mschema.txt` (R004).
- **P008.2** Emit `mschema.txt` from deterministic table/column ordering; omit sensitive columns.
- **P008.3** Add JSON Schema definitions under `schemas/` for relationships, profile and enriched output; validate before writing.
- **P008.4** Compute SHA-256 for every input and output; write `manifest.json` with format version, tool/package versions, PostgreSQL version, model configuration and counts (R012, R016).
- **P008.5** `schema-kit validate` re-checks schemas, relationship eligibility invariants, sensitive exclusions and manifest hashes without contacting the LLM.

### P009 — CLI orchestration

- **P009.1** `schema-kit build --config config/azraq.yaml` runs: load check → introspect → relationships → profile → describe → serialize → validate.
- **P009.2** Stage flags (`--skip-describe`, `--profile-only`) are for local development only and do not produce a complete canonical build.
- **P009.3** Exit non-zero on missing local snapshot schema, invalid YAML, unverified eligible relationship, missing LLM config, generation failure or validation failure.
- **P009.4** Log stage progress and final output paths; never log secrets or raw sensitive values.

### P010 — Tests and fixtures

- **P010.1** Unit tests: model normalization, deterministic serialization, relationship eligibility, sensitive redaction, profile SQL generation, config validation.
- **P010.2** Integration tests: ephemeral PostgreSQL via Testcontainers, load a small fixture SQL with representative types/constraints/indexes, run introspection + profiling + relationship merge.
- **P010.3** Description tests: inject a deterministic fake llama-index LLM to exercise the XiYan adapter without network; assert sensitive columns never enter prompts.
- **P010.4** Golden-output tests for `schema.json`, `relationships.json`, `profile.json`, `enriched-schema.json`, `mschema.*` and `manifest.json`.
- **P010.5** Regression test for R007: an unverified relationship is present in output but absent from eligible join paths.
- **P010.6** Real-world verification: run a full read-only build against the actual local Azraq snapshot and configured OpenAI-compatible endpoint; record commands, versions and output digests in the journal. Never claim success without this evidence.

### P011 — Documentation and journal

- **P011.1** Maintain `docs/001-schema-discovery.md` with decisions, upstream pins, commands, failures and evidence.
- **P011.2** Add user-facing `docs/tutorial-001-schema-discovery.md` on completion.
- **P011.3** Document the relationship YAML, sensitive policy and output contracts with examples.

## 4. Affected Files and Dependencies

```
config/azraq.yaml
config/sensitive-columns.yaml
schemas/relationships.schema.json
schemas/profile.schema.json
schemas/enriched-schema.schema.json
schemas/schema.schema.json
schemas/relationships-output.schema.json
schemas/manifest.schema.json
src/schema_kit/__init__.py
src/schema_kit/cli.py
src/schema_kit/config.py
src/schema_kit/models.py
src/schema_kit/introspect.py
src/schema_kit/relationships.py
src/schema_kit/profile.py
src/schema_kit/sensitive.py
src/schema_kit/describe.py
src/schema_kit/serialize.py
src/schema_kit/pipeline.py
src/schema_kit/schemas/...
src/schema_kit/vendor/xiyan_dbdescgen/...
tests/...
docs/001-schema-discovery-contracts.md
README.md
```

New runtime dependencies: SQLAlchemy 2.1.x, psycopg 3.3.x, PyYAML 6.0.x, jsonschema 4.x, llama-index-core 0.14.x, an OpenAI-compatible llama-index adapter. Dev: pytest, Testcontainers.

## 5. Architecture Compatibility Matrix

| Concern | Status | Evidence / action |
| --- | --- | --- |
| macOS arm64 host | VERIFIED | `darwin`, arm64; Docker 29.9.3 available. |
| Python target | VERIFIED | Use Python 3.14 for development and execution; `.venv` is CPython 3.14.10. |
| SQLAlchemy on 3.14/arm64 | VERIFIED | SQLAlchemy 2.1.9 installed and imported under CPython 3.14.10. |
| psycopg on 3.14/arm64 | VERIFIED | psycopg and psycopg-binary 3.3.9 installed/imported under CPython 3.14.10. |
| llama-index on 3.14 | VERIFIED (package smoke) | `llama-index-core` 0.14.26 and the OpenAI-like adapter installed/imported; real endpoint generation remains UNKNOWN. |
| XiYan-DBDescGen on 3.14 | VERIFIED (adapter smoke) | Pinned code imports under CPython 3.14.10 and deterministic fake-LLM tests pass; live endpoint generation remains UNKNOWN. |
| PostgreSQL runtime | VERIFIED | The approved Azraq snapshot runs locally on PostgreSQL 18.7 at `127.0.0.1:55432`; Testcontainers PostgreSQL 17.6 integration tests passed. |
| Azraq source | VERIFIED | `data/azraq` links to the 26 source CSVs; schema and relationship metadata are in `data/`; the matching snapshot and validation manifests are in adjacent `triage-sql/data/manifest/`. |
| Snapshot scope | VERIFIED | Schema `azraq_ba058d581b04d1d7` contains 26 tables and 99,297,521 rows; an unrelated two-table schema is also present and must be excluded. |
| Live LLM configuration | PARTIAL | `.env` supplies the key, model and low reasoning effort; the standard OpenAI endpoint returned HTTP 429 because the account has no credits. |
| Offline determinism | PARTIAL | Structural/profile outputs deterministic; LLM output bounded by pinning/cache. Residual risk documented. |
| License compatibility | VERIFIED | XiYan-DBDescGen and M-Schema ship Apache-2.0; preserve notices when vendoring. |

## 6. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| Dump uses extensions/features the pinned PostgreSQL image lacks | Pin a recent PostgreSQL image; fail on load with the exact `psql` error; record version. |
| LLM output drifts despite temperature 0 | Pin model/version; content-addressed cache; record prompts and config; treat descriptions as cached artifacts. |
| R014 determinism conflicts with R008/R020 | Deterministic serialization and cache; document that remote LLM responses are reproducible only via cache. |
| Sensitive values leak into prompts | Allowlist-based sanitized schema; no sensitive profiles/examples; prompt-capture test asserting exclusion. |
| XiYan internals are top-level modules | Vendor under a package namespace and rewrite imports; pin commit; add adapter tests. |
| Python 3.14 incompatibility in llama-index/XiYan | Prove with a smoke test in P001/P007; if blocked, escalate before implementation proceeds. |
| Relationship YAML contains unsupported assumptions | Strict schema validation; preserve provenance; eligibility only for verified; no inference in FS-01. |
| Unrelated schemas in the source database | Restrict introspection to the configured snapshot schema and fail on a table-count mismatch. |
| Profiling is slow or samples are unstable | Default exact scans on the small target; deterministic ordered sampling for large tables; record method. |
| Sensitive policy drifts from schema | Fail build on stale/missing policy entries. |

## 7. Acceptance Criteria and Validation

| Requirement | Validation |
| --- | --- |
| R003, R013 | Integration test plus full build reports 26 tables and every column; `schema.json` validated against JSON Schema. |
| R004 | `mschema.json`/`mschema.txt` generated from pinned M-Schema representation; golden test. |
| R005, R006, R015 | Relationship fixtures cover declared, external verified, external unverified and inferred; all fields preserved in `relationships.json`. |
| R007 | Regression test: unverified relationship retained but `eligible_join: false`; no JOIN path contains it. |
| R008, R020 | Full build fails without LLM config; with a fake LLM adapter test, descriptions are produced; real build recorded in journal. |
| R009, R010, R016 | Profile fixture asserts counts, distincts, frequencies, ranges; every metric carries SQL/method/hash; deterministic ordering test. |
| R011, R021 | Sensitive fixture columns absent from `mschema.txt`, prompts and profiles; present but redacted in enriched JSON. |
| R012, R014 | Two consecutive builds with cached descriptions produce byte-identical canonical outputs and identical `manifest.json` digests. |
| R017 | No inferred relationship is eligible unless explicit validation evidence exists; no invented descriptions on sensitive columns. |

Validation commands (after approval):

```bash
uv sync
uv run pytest
uv run schema-kit build --profile-only --config config/azraq.yaml
uv run schema-kit build --config config/azraq.yaml  # requires LLM environment variables
uv run schema-kit validate --config config/azraq.yaml
git diff --exit-code -- data/index/azraq  # reproducibility check after a second build
```

## 8. Approved Decisions

1. **R014 interpretation:** structural/profile outputs are deterministic; LLM descriptions are pinned and cached. Results may vary on a cache miss because the LLM is external.
2. **Output retention:** canonical outputs stay in ignored `data/index/azraq/`; schemas and golden fixtures are versioned.
3. **Sensitive columns:** retain name/type/constraint metadata in `enriched-schema.json`, but omit values, descriptions, examples and profiles from generated context and outputs as specified in R011/R021.
4. **JSON Schema validation dependency:** use the `jsonschema` package to validate versioned output schemas before writing, as required by P008.3/P008.5. Approved by the user during implementation.
5. **Local Azraq source:** use the user's preloaded loopback PostgreSQL snapshot, scope all introspection to `azraq_ba058d581b04d1d7`, and never reload or mutate it. The matching CSV symlink and SQL/YAML metadata are under `data/`; the adjacent source manifests identify the snapshot.
6. **Relationship status normalization:** map source `validated` to output `verified`, and source `needs_review` to output `unverified`. The matching full validation report records 27 validated relationships and two requiring review.
7. **XiYan prompt safety:** call XiYan's table/column description functions with the sanitized M-Schema and non-sensitive profile metrics. This keeps upstream whole-table row sampling out of the prompt path while preserving XiYan prompts and model configuration.
