# FS-01 Data Contracts

All pipeline commands use Python 3.14 through `uv`. Configuration paths are relative to the repository root.

## Relationship YAML

`data/azraq-relationships.yaml` is the external relationship source. Its source format uses `from`/`to`, `status`, and optional `target_filter` fields:

```yaml
metadata_version: 2
dataset: azraq
relationships:
  - id: groups_members.group_id__clients.id
    from: {table: groups_members, column: group_id}
    to: {table: clients, column: id}
    target_filter: {column: type, equals: Group}
    cardinality: many_to_one
    confidence: 0.99
    status: validated
    evidence: [full_postgresql_validation, manual_semantic_review]
```

The source statuses `validated`, `needs_review`, and `rejected` normalize to `verified`, `unverified`, and `rejected`. Only verified relationships without validation issues are eligible JOIN paths. The current source metadata has 29 relationships: 27 validated and 2 needing review. Target filters are retained with the target schema and table. The SQL source declares no PostgreSQL primary or foreign keys.

The build connects read-only to the local PostgreSQL database and inspects only schema `azraq_ba058d581b04d1d7`; this prevents unrelated schemas in that database from entering the output.

## Sensitive-column policy

`config/sensitive-columns.yaml` lists exact `schema.table.column` names. Entries not listed are treated as non-sensitive; name heuristics do not add entries.

```yaml
version: 1
columns:
  - name: azraq_ba058d581b04d1d7.users.password
    reason: credential field identified in the supplied Azraq metadata
```

Sensitive columns stay in full schema metadata with a sensitive flag. Their values, examples, descriptions, defaults and column comments are omitted from enriched output; they are omitted from profiles, M-Schema and LLM prompts.

## Output contracts

The complete build writes `schema.json`, `relationships.json`, `profile.json`, `enriched-schema.json`, `descriptions.json`, `mschema.json`, `mschema.txt` and `manifest.json` under `data/index/azraq/`. JSON uses UTF-8, sorted keys, two-space indentation and a trailing newline. Every artifact carries format version `1.0`; the M-Schema text includes version metadata before its schema body.

The manifest hashes the SQL/YAML/config inputs and payload artifacts, and records the PostgreSQL snapshot schema alongside the server version. The schema name carries the approved snapshot identifier. It does not hash itself recursively; the CLI reports the manifest file's SHA-256 separately. Output directories are ignored by Git. JSON Schema files live in root `schemas/` for review and are packaged under `src/schema_kit/schemas/` for installed CLI use; tests enforce that copies match.

XiYan description generation requires `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `OPENAI_MODEL`. `OPENAI_REASONING_EFFORT` configures reasoning effort and defaults to `low`. The manifest and `descriptions.json` record the model, reasoning effort, endpoint host, temperature, prompt cache key, and upstream commit; credentials are never written to outputs.
