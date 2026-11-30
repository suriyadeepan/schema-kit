# FS-01 — Schema Discovery & Enrichment Journal

## Decisions and facts

- The approved plan targets Python 3.14 for development and execution.
- Canonical outputs remain under ignored `data/index/azraq/`; schemas and golden fixtures are versioned.
- Sensitive columns retain metadata in the full schema, while values, examples, profiles and descriptions are excluded from generated context.
- Structural and profiling outputs are deterministic. LLM descriptions are pinned and cached; cache misses may vary.
- The requirements name `data/raw/azraq-schema.sql` and `data/raw/azraq-relationships.yaml`, but neither input is present in the current checkout. Full live verification depends on their availability.
- `DATABASE_URL` overrides are restricted to local/test databases; remote database access is outside the approved plan scope and R018 requires a local dump load.
- An architect review identified a potential ambiguity in database locality and task lineage. TODO references/acceptance were corrected; a scout model was unavailable, so initial repository inventory was done locally.
- User approved adding the `jsonschema` runtime dependency because P008 requires validation of JSON Schema artifacts; the dependency is now recorded in the approved plan.

## Implementation evidence

Implementation has started. Commands, results, failures, versions and output digests will be appended here as work proceeds.

## Evidence so far

- Python runtime: `.venv` / `uv run` uses CPython 3.14.10. Resolved runtime packages include SQLAlchemy 2.1.9, psycopg 3.3.9, PyYAML 6.0.4, jsonschema 4.26.0 and llama-index-core 0.14.26.
- `uv run schema-kit --help`, `uv run python -m compileall -q src/schema_kit`, `docker-compose -f compose.yaml config --quiet`, `bash -n scripts/load_azraq.sh` and `git diff --check` passed.
- The missing-dump path in `scripts/load_azraq.sh` exits with code 2 and a clear message before starting containers.
- A built wheel includes the packaged JSON Schema resources under `schema_kit/schemas/`.
- Focused tests passed: `uv run pytest tests/test_describe_serialize.py tests/test_config_sensitive.py -q` (8 passed).
- Full automated suite passed: `uv run pytest -q` (8 passed in 84.85s, including ephemeral PostgreSQL integration coverage). The first run exposed an upstream `eval` parser and a Testcontainers/Colima cleanup issue; parser now uses `json.loads`, and the fixture disables Ryuk for compatibility.
- After completing pipeline and golden-output coverage, final suite passed: `uv run pytest -q` (14 passed in 2.87s on CPython 3.14.10). The fixture pipeline built twice with byte-identical canonical outputs and `schema-kit validate` passed without any LLM request.
- `uv lock --check`, `uv build --wheel`, `docker-compose -f compose.yaml config --quiet`, `bash -n scripts/load_azraq.sh`, `uv run python -m compileall -q src/schema_kit` and `git diff --check` passed. The wheel contains packaged JSON Schemas.
- The implementation uses the pinned XiYan description components with a sanitized schema/profile. Upstream `SchemaEngine` was found to sample all columns and whole-table previews; plan amendment is awaiting explicit approval.
- A declared PostgreSQL FK can be `NOT VALID`; the plan currently marks all declared FKs verified. A validation-status check is recommended and awaits explicit approval.
- Final architecture review also found that unique indexes must be included in cardinality inference and that validation must require hashes for every configured input; both fixes and regression tests are now in place.
- Full Azraq verification has not run: the approved dump and relationship YAML are absent from `data/raw/`. `OPENAI_API_KEY` is present in the environment, but `OPENAI_BASE_URL` and `OPENAI_MODEL` are unset, so no live LLM request was made.

## Data-source alignment

- The user supplied the local source data and directed this feature to use it as the source of truth. `data/azraq` now links to `/Users/suriya/repo/triage-sql/data/raw/azraq/` and exposes the 26 CSV files. The SQL and relationship metadata are available at `data/azraq-schema.sql` and `data/azraq-relationships.yaml`.
- The matching adjacent manifests identify snapshot `ba058d581b04d1d75f63ac0a4705d98ea0d8ea54dcf577ee90b58222d082dddc`, PostgreSQL 18.7, schema `azraq_ba058d581b04d1d7`, 26 tables and 99,297,521 rows. A second unrelated schema is present in the database, so application introspection is restricted to the approved schema.
- The source DDL declares no primary or foreign keys. The relationship-validation manifest and YAML agree on 29 external relationships: 27 validated and 2 needing review. The app maps these source statuses to normalized `verified` and `unverified`; all 29 passed endpoint/filter validation, and only the 27 verified relationships are eligible.
- `users.password` is explicitly listed in the sensitive policy using the approved snapshot schema. Its profile, examples and descriptions are excluded.
- The feature now connects read-only to the existing loopback database. It no longer invokes the schema-only dump loader during a build. The requirements and plan were amended to record this user-directed source and snapshot scope.
- Real-database preflight passed: CPython 3.14.10, PostgreSQL 18.7, 26 tables, 125 columns, 29 relationships, 27 eligible, 2 unverified, no rejected relationships, and one configured sensitive column.
- Focused tests first reported 15 passed and one golden-manifest mismatch because the manifest now records `postgresql_schema`; the expected golden manifest was updated. The rerun passed: `uv run pytest tests/test_relationships_profile.py tests/test_config_sensitive.py tests/test_pipeline.py tests/test_describe_serialize.py -q` (16 passed in 3.30s). The full suite passed: `uv run pytest -q` (16 passed in 2.80s).
- `uv run schema-kit build --profile-only --config config/azraq.yaml` completed against the full local snapshot. It profiled 26 tables, 124 non-sensitive columns and 99,297,521 rows using exact metrics; the password column was absent. A cached repeat produced byte-identical output with SHA-256 `ef34ce02644dde1ae8f860a66965d6a0a023bc9cbeab0570cd916fa7bfdd2466`.
- The relationship YAML SHA-256 matched `relationship_metadata_sha256` in the full validation report. Real-database normalization produced 29 relationships: 27 eligible, 2 unverified, none rejected.
- `uv run schema-kit build --config config/azraq.yaml` connected to the snapshot and exited 2 at XiYan generation with the expected missing LLM configuration error. `OPENAI_BASE_URL` and `OPENAI_MODEL` are unset, so no external LLM request was made and no complete canonical artifacts were written.
- `OPENAI_API_KEY` is present, but `OPENAI_BASE_URL` and `OPENAI_MODEL` remain unset, so live description generation and a complete canonical build have not run.
- The user confirmed the intended model and low reasoning effort from `.env`. The app now passes `OPENAI_REASONING_EFFORT` through to XiYan's OpenAI-compatible client, defaults it to `low`, and records it in the description cache key, descriptions, and manifest. The standard OpenAI endpoint was used for a build attempt; the API returned HTTP 429 with “no credits remaining.” The build was stopped after retries and produced no canonical artifacts. The local test suite passed after this configuration change: `uv run pytest -q` (16 passed).
