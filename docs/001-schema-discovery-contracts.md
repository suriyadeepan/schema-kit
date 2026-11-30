# FS-01 Data Contracts

All pipeline commands use Python 3.14 through `uv`. Configuration paths are relative to the repository root.

## Relationship YAML

`data/raw/azraq-relationships.yaml` is the only external relationship source. Declared PostgreSQL foreign keys are read separately by SQLAlchemy. Each external relationship uses this shape:

```yaml
relationships:
  - source:
      schema: public
      table: accounts
      columns: [customer_id]
    target:
      schema: public
      table: customers
      columns: [id]
    cardinality: many_to_one
    provenance: reviewed_business_metadata
    confidence: 0.9
    validation:
      status: verified
      evidence: [manual_review]
    origin: external
    subtype_filters:
      - schema: public
        table: customers
        column: customer_type
        operator: equals
        value: business
```

`origin` is `external` or `inferred`; declared relationships come from database constraints. `validation.status` is `verified`, `unverified` or `rejected`. An inferred relationship needs evidence. Endpoint and filter columns must exist. Invalid endpoints are retained with an effective rejected status. A relationship is an eligible JOIN path only when its effective validation status is verified and it has no validation issues.

## Sensitive-column policy

`config/sensitive-columns.yaml` lists exact `schema.table.column` names. Entries not listed are treated as non-sensitive; name heuristics do not add entries.

```yaml
version: 1
columns:
  - name: public.customers.account_number
    reason: direct account identifier
```

Sensitive columns stay in full schema metadata with a sensitive flag. Their values, examples, descriptions, defaults and column comments are omitted from enriched output; they are omitted from profiles, M-Schema and LLM prompts.

## Output contracts

The complete build writes `schema.json`, `relationships.json`, `profile.json`, `enriched-schema.json`, `descriptions.json`, `mschema.json`, `mschema.txt` and `manifest.json` under `data/index/azraq/`. JSON uses UTF-8, sorted keys, two-space indentation and a trailing newline. Every artifact carries format version `1.0`; the M-Schema text includes version metadata before its schema body.

The manifest hashes all input files and payload artifacts. It does not hash itself recursively; the CLI reports the manifest file's SHA-256 separately. Output directories are ignored by Git. JSON Schema files live in root `schemas/` for review and are packaged under `src/schema_kit/schemas/` for installed CLI use; tests enforce that copies match.

XiYan description generation requires `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `OPENAI_MODEL`. The manifest and `descriptions.json` record the model, endpoint host, temperature, prompt cache key, and upstream commit; credentials are never written to outputs.
