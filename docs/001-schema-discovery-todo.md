# FS-01 — Schema Discovery & Enrichment TODO

Source: approved [requirements](001-schema-discovery-requirements.md) and [plan](001-schema-discovery-plan.md). Status lives only in this file.

## Tasks

- **T001 — Project foundation.** Add Python 3.14-compatible dependencies, typed configuration, CLI entry points and config templates. Files: `pyproject.toml`, `uv.lock`, `src/schema_kit/config.py`, `src/schema_kit/cli.py`, `config/azraq.yaml`, `config/sensitive-columns.yaml`. Refs: R012, R014, R021; P001. Acceptance: `uv` resolves dependencies on Python 3.14; config rejects invalid/missing values and remote database URLs; CLI exposes build/validate. Depends: —.
- **T002 — Local PostgreSQL loader.** Add pinned PostgreSQL compose service and safe dump loader. Files: `compose.yaml`, `scripts/load_azraq.sh`. Refs: R018; P002. Acceptance: loads only the configured local dump, waits for readiness, fails on missing/invalid dump, and supports `DATABASE_URL` only for local/test databases, consistent with local-only scope. Depends: T001. Note: approved input files are absent from this checkout; actual dump validation waits for their availability.
- **T003 — Schema models and introspection.** Add immutable normalized models and SQLAlchemy inspector. Files: `src/schema_kit/models.py`, `src/schema_kit/introspect.py`. Refs: R001–R003, R013; P003. Acceptance: captures all requested tables/columns/types/constraints/indexes deterministically and reports target-count mismatch. Depends: T001, T002.
- **T004 — Relationship contract and validation.** Parse strict YAML, merge declared and external relationships, preserve provenance/evidence/subtype filters, and enforce JOIN eligibility. Files: `schemas/relationships.schema.json`, `src/schema_kit/relationships.py`. Refs: R005–R007, R015, R017, R019; P004. Acceptance: unverified relationships remain represented but cannot be eligible JOIN paths; malformed endpoints and metadata fail validation. Depends: T003.
- **T005 — Sensitive-column policy.** Load and validate explicit policy; ensure sensitive columns are excluded from profiles and LLM context. Files: `src/schema_kit/sensitive.py`, `config/sensitive-columns.yaml`. Refs: R011, R021; P006. Acceptance: stale policy entries fail; sensitive values/examples/profiles/descriptions never enter generated context. Depends: T003.
- **T006 — Deterministic profiling.** Implement native SQL profiling and traceable metrics. Files: `src/schema_kit/profile.py`, `schemas/profile.schema.json`. Refs: R001, R009, R010, R016; P005. Acceptance: required metrics include method/query/source/schema traceability, deterministic ordering, cache invalidation by schema/config hash, and skip sensitive columns. Depends: T003, T005.
- **T007 — XiYan description generation.** Integrate pinned XiYan code and configured OpenAI-compatible LLM with content-addressed caching. Files: `src/schema_kit/describe.py`, `src/schema_kit/vendor/xiyan_dbdescgen/`, `pyproject.toml`, `uv.lock`. Refs: R001, R008, R020, R021; P007. Acceptance: vendor/license/commit are recorded; Python 3.14 is supported; missing LLM config or generation errors fail the build; cache hits reproduce descriptions; sensitive schema never reaches prompts. Depends: T003, T005.
- **T008 — M-Schema and canonical serialization.** Emit versioned outputs, schemas and reproducibility manifest; validate artifacts. Files: `src/schema_kit/serialize.py`, `schemas/`, `data/index/` (ignored). Refs: R001, R004, R012, R014–R016, R022; P008. Acceptance: pinned M-Schema representation is used; outputs serialize deterministically, validate against schemas, hash all inputs/outputs, include format version, and omit sensitive data from M-Schema text. Depends: T004–T007.
- **T009 — Build/validate orchestration.** Wire ordered pipeline stages and safe logging/error behavior. Files: `src/schema_kit/cli.py`, `src/schema_kit/pipeline.py`, `src/schema_kit/__init__.py`. Refs: R018–R022; P009. Acceptance: complete build fails on each required error condition, development-only skip flags do not produce a complete build, table-count changes require an explicit flag, logs no secrets/sensitive values, and validate works without contacting the LLM. Depends: T002–T008.
- **T010 — Automated test coverage.** Add unit, PostgreSQL integration, fake-LLM, regression and golden-output tests. Files: `tests/`, fixture schemas/SQL. Refs: R003–R017, R020–R022; P010. Acceptance: tests cover lineage in P010.1–P010.5 and run successfully on Python 3.14. Depends: T003–T009.
- **T011 — Documentation and evidence.** Maintain implementation journal and document YAML/output contracts; add tutorial on completion. Files: `docs/001-schema-discovery.md`, `docs/tutorial-001-schema-discovery.md`, `docs/`. Refs: R005, R011, R012, R019, R021, R022; P011. Acceptance: examples match implemented schemas and journal records decisions, commands, failures and evidence. Depends: T004–T009.
- **T012 — Live Azraq verification.** Run full local build and repeatability check against the approved dump and configured LLM endpoint; record versions/digests. Files: `docs/001-schema-discovery.md`, `data/index/azraq/` (ignored). Refs: R002, R013–R016, R020, R022; P002.5, P003.5, P010.6. Acceptance: successful full build reports all 26 tables and columns; manifest records PostgreSQL version and dump hash; validation passes; repeated cached build matches; evidence is recorded. Depends: T009–T011 and availability of both approved `data/raw/` inputs plus LLM configuration.

## Execution status

Implementation, automated tests and real-world verification are tracked independently here.

| Task | Implementation | Automated verification | Real-world verification |
| --- | --- | --- | --- |
| T001 | DONE | PASS | Python 3.14.10 environment verified |
| T002 | DONE | PASS: compose config, shell syntax, missing-input fail-fast | BLOCKED: Azraq dump is absent |
| T003 | DONE | PASS: PostgreSQL fixture introspection/profile tests | BLOCKED: Azraq dump is absent, so 26-table result is unverified |
| T004 | IN PROGRESS: FK validation policy awaiting approval | PASS: relationship eligibility/endpoint tests | BLOCKED: Azraq relationship input is absent |
| T005 | DONE | PASS: explicit policy and redaction tests | BLOCKED: full Azraq build unavailable |
| T006 | DONE | PASS: PostgreSQL profiling, deterministic sampling/cache tests | BLOCKED: full Azraq profile unavailable |
| T007 | IN PROGRESS: sanitized XiYan adapter approach awaiting approval | PASS: fake-LLM, sensitive prompt exclusion and cache tests | BLOCKED: Azraq inputs are absent; `OPENAI_BASE_URL` and `OPENAI_MODEL` are unset (the API key is set but has not been tested) |
| T008 | DONE | PASS: schema validation, redaction and golden-output tests | BLOCKED: full Azraq outputs unavailable |
| T009 | DONE | PASS: complete fixture pipeline builds twice and offline validation passes | BLOCKED: full Azraq inputs and live LLM configuration are absent |
| T010 | DONE | PASS: `uv run pytest -q` — 14 passed on Python 3.14.10 | BLOCKED: real Azraq build belongs to T012 |
| T011 | IN PROGRESS: data-contract docs and journal updated; tutorial deferred until feature completion | N/A | PENDING completion |
| T012 | BLOCKED: required inputs/configuration absent | NOT RUN | BLOCKED: `data/raw/azraq-schema.sql` and `data/raw/azraq-relationships.yaml` are missing; `OPENAI_BASE_URL` and `OPENAI_MODEL` are unset |

## Lineage coverage

- R001–R004 → T003, T006–T008
- R005–R007, R015, R017, R019 → T004
- R008, R020 → T007, T009–T010, T012
- R009–R010, R016 → T006, T008, T010, T012
- R011, R021 → T005–T007, T008, T010–T011
- R012, R014, R022 → T001, T008–T011
- R002, R013, R018 → T002–T003, T009, T012
