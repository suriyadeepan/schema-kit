# FS-01 — Schema Discovery & Enrichment TODO

Source: approved [requirements](001-schema-discovery-requirements.md) and [plan](001-schema-discovery-plan.md). Status lives only in this file.

## Tasks

- **T001 — Project foundation.** Add Python 3.14-compatible dependencies, typed configuration, CLI entry points and config templates. Files: `pyproject.toml`, `uv.lock`, `src/schema_kit/config.py`, `src/schema_kit/cli.py`, `config/azraq.yaml`, `config/sensitive-columns.yaml`. Refs: R012, R014, R021; P001. Acceptance: `uv` resolves dependencies on Python 3.14; config rejects invalid/missing values and remote database URLs; CLI exposes build/validate. Depends: —.
- **T002 — Existing local PostgreSQL source.** Connect read-only to the approved Azraq snapshot database and verify its schema. Files: `config/azraq.yaml`, `src/schema_kit/config.py`, `src/schema_kit/introspect.py`, `src/schema_kit/pipeline.py`. Refs: R018, R023; P002. Acceptance: loopback-only connection, configured snapshot schema must exist, unrelated schemas excluded, and build never reloads or modifies the database. Depends: T001.
- **T003 — Schema models and introspection.** Add immutable normalized models and SQLAlchemy inspector. Files: `src/schema_kit/models.py`, `src/schema_kit/introspect.py`. Refs: R001–R003, R013; P003. Acceptance: captures all requested tables/columns/types/constraints/indexes deterministically and reports target-count mismatch. Depends: T001, T002.
- **T004 — Relationship contract and validation.** Parse strict source YAML, merge declared and external relationships, preserve provenance/evidence/subtype filters, and enforce JOIN eligibility. Files: `schemas/azraq-relationships.schema.json`, `src/schema_kit/relationships.py`. Refs: R005–R007, R015, R017, R019, R023; P004. Acceptance: `validated` maps to verified, `needs_review` maps to unverified; only verified relationships are eligible; malformed endpoints and metadata fail validation. Depends: T003.
- **T005 — Sensitive-column policy.** Load and validate explicit policy; ensure sensitive columns are excluded from profiles and LLM context. Files: `src/schema_kit/sensitive.py`, `config/sensitive-columns.yaml`. Refs: R011, R021; P006. Acceptance: stale policy entries fail; sensitive values/examples/profiles/descriptions never enter generated context. Depends: T003.
- **T006 — Deterministic profiling.** Implement native SQL profiling and traceable metrics. Files: `src/schema_kit/profile.py`, `schemas/profile.schema.json`. Refs: R001, R009, R010, R016; P005. Acceptance: required metrics include method/query/source/schema traceability, deterministic ordering, cache invalidation by schema/config hash, and skip sensitive columns. Depends: T003, T005.
- **T007 — XiYan description generation.** Integrate pinned XiYan code and configured OpenAI-compatible LLM with content-addressed caching. Files: `src/schema_kit/describe.py`, `src/schema_kit/vendor/xiyan_dbdescgen/`, `pyproject.toml`, `uv.lock`. Refs: R001, R008, R020, R021; P007. Acceptance: vendor/license/commit are recorded; Python 3.14 is supported; missing LLM config or generation errors fail the build; cache hits reproduce descriptions; sensitive schema never reaches prompts. Depends: T003, T005.
- **T008 — M-Schema and canonical serialization.** Emit versioned outputs, schemas and reproducibility manifest; validate artifacts. Files: `src/schema_kit/serialize.py`, `schemas/`, `data/index/` (ignored). Refs: R001, R004, R012, R014–R016, R022; P008. Acceptance: pinned M-Schema representation is used; outputs serialize deterministically, validate against schemas, hash all inputs/outputs, include format version, and omit sensitive data from M-Schema text. Depends: T004–T007.
- **T009 — Build/validate orchestration.** Wire ordered pipeline stages and safe logging/error behavior. Files: `src/schema_kit/cli.py`, `src/schema_kit/pipeline.py`, `src/schema_kit/__init__.py`. Refs: R018–R022; P009. Acceptance: complete build fails on each required error condition, development-only skip flags do not produce a complete build, table-count changes require an explicit flag, logs no secrets/sensitive values, and validate works without contacting the LLM. Depends: T002–T008.
- **T010 — Automated test coverage.** Add unit, PostgreSQL integration, fake-LLM, regression and golden-output tests. Files: `tests/`, fixture schemas/SQL. Refs: R003–R017, R020–R022; P010. Acceptance: tests cover lineage in P010.1–P010.5 and run successfully on Python 3.14. Depends: T003–T009.
- **T011 — Documentation and evidence.** Maintain implementation journal and document YAML/output contracts; add tutorial on completion. Files: `docs/001-schema-discovery.md`, `docs/tutorial-001-schema-discovery.md`, `docs/`. Refs: R005, R011, R012, R019, R021, R022; P011. Acceptance: examples match implemented schemas and journal records decisions, commands, failures and evidence. Depends: T004–T009.
- **T012 — Live Azraq verification.** Run the full read-only build and repeatability check against the approved local database and configured LLM endpoint; record versions/digests. Files: `docs/001-schema-discovery.md`, `data/index/azraq/` (ignored). Refs: R002, R013–R016, R020, R022–R023; P002.4, P003.5, P010.6. Acceptance: full build reports all 26 tables and columns; manifest records PostgreSQL version and snapshot schema; validation passes; repeated cached build matches; evidence is recorded. Depends: T009–T011 and LLM configuration.

## Execution status

Implementation, automated tests and real-world verification are tracked independently here.

| Task | Implementation | Automated verification | Real-world verification |
| --- | --- | --- | --- |
| T001 | DONE | PASS | Python 3.14.10 environment verified |
| T002 | DONE | PASS: loopback connection and configured schema verified | PASS: preloaded local snapshot available; build is read-only |
| T003 | DONE | PASS: PostgreSQL fixture introspection/profile tests | PASS: actual snapshot has 26 tables and 125 columns |
| T004 | DONE | PASS: source-format parsing, status mapping, filters and JOIN eligibility | PASS: source metadata yields 29 relationships, 27 eligible and 2 needing review |
| T005 | DONE | PASS: explicit policy and redaction tests | PASS: `azraq_ba058d581b04d1d7.users.password` is excluded by policy |
| T006 | DONE | PASS: PostgreSQL profiling, deterministic sampling/cache tests | PASS: exact profile-only run over 99,297,521 rows; 124 profiled columns; repeat hash `ef34ce02644dde1ae8f860a66965d6a0a023bc9cbeab0570cd916fa7bfdd2466` |
| T007 | DONE | PASS: fake-LLM and sensitive prompt exclusion tests | BLOCKED: OpenAI API returned HTTP 429 because the account has no credits |
| T008 | DONE | PASS: schema validation, redaction and golden-output tests | PENDING: complete artifacts require description generation |
| T009 | DONE | PASS: complete fixture pipeline builds twice and offline validation passes | BLOCKED: full build reached description stage and exited 2 because LLM base URL/model are unset |
| T010 | DONE | PASS: `uv run pytest -q` — 16 passed on Python 3.14.10 | N/A |
| T011 | IN PROGRESS: data-contract docs and journal updated; tutorial deferred until feature completion | N/A | PENDING completion |
| T012 | IN PROGRESS: connected to approved snapshot; complete build attempted | PARTIAL: preflight, exact profile, and cached profile repeat passed | BLOCKED for full build: description request to OpenAI returned HTTP 429 because the account has no credits |

## Lineage coverage

- R001–R004 → T003, T006–T008
- R005–R007, R015, R017, R019 → T004
- R008, R020 → T007, T009–T010, T012
- R009–R010, R016 → T006, T008, T010, T012
- R011, R021 → T005–T007, T008, T010–T011
- R012, R014, R022 → T001, T008–T011
- R002, R013, R018 → T002–T003, T009, T012
- R023 → T002–T005, T009, T012
