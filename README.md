# schema-kit

`schema-kit` builds reproducible database schema artifacts for LLM-based Text-to-SQL. The initial dataset target is the Azraq PostgreSQL database.

The pipeline loads the versioned SQL dump into a local PostgreSQL container, introspects it with SQLAlchemy, validates relationship metadata, profiles non-sensitive columns, generates descriptions with pinned XiYan-DBDescGen, and writes versioned JSON and M-Schema artifacts.

## Local setup

- Python 3.14 (use `uv`)
- Docker and Docker Compose (`docker-compose`)
- `data/raw/azraq-schema.sql`
- `data/raw/azraq-relationships.yaml`
- An explicit `config/sensitive-columns.yaml` policy
- OpenAI-compatible environment variables for the description stage: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`

```bash
uv sync
uv run schema-kit build --config config/azraq.yaml
uv run schema-kit validate --config config/azraq.yaml
uv run pytest
```

The default build starts PostgreSQL on `127.0.0.1:54329`, loads the SQL dump, and writes artifacts under ignored `data/index/azraq/`. The loader skips reloading when the stored dump hash matches and refuses to load over other non-empty databases. `DATABASE_URL` overrides must still point to a local PostgreSQL server.

See [the FS-01 contracts](docs/001-schema-discovery-contracts.md) for relationship YAML, sensitive-column policy and output details.
