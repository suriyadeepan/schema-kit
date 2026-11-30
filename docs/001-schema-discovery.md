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
