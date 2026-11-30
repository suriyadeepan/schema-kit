# FS-03 — Evaluation & Python Package

**Objective:** Quantify the impact of schema enrichment and context retrieval, and deliver an independently installable Python package.

## References
- [Azraq Text-to-SQL project](https://github.com/suriyadeepan/) — Existing benchmark, database and evaluation infrastructure (adapt the repository URL to the actual project repository).
- [uv](https://github.com/astral-sh/uv) — Package and dependency management.
- [pytest](https://github.com/pytest-dev/pytest) — Testing.

## Evaluation

**Dataset:** Reuse the existing 120-example Azraq Text-to-SQL benchmark, fixed database snapshot and consistent model settings.

**Experiments:**
1. Raw schema.
2. Enriched schema.
3. Enriched schema + question-aware retrieval.

**Metrics:**
- SQL execution accuracy by category and difficulty.
- Component-level improvements through controlled ablations.
- Prompt token usage.
- Retrieval latency.
- Failure categories: schema-context, SQL-reasoning and result-shape.

**Requirements:**
- Make experiments reproducible.
- Report category-wise sample sizes and limitations.
- Document negative results and trade-offs.
- Avoid claiming improvements without measured evidence.

## Python Package

- Publish an independently installable package named `schema-kit`.
- Provide documented APIs for schema discovery, enrichment, profiling and retrieval.
- Provide a CLI for generating and inspecting context packages.
- Support configuration through explicit settings.
- Keep database, retrieval and model integrations modular.
- Include unit and integration tests.
- Document installation, configuration and usage.

## Integration

Install directly into the Text-to-SQL project:

```bash
uv add "schema-kit @ git+https://github.com/<owner>/schema-kit.git"
```

## Acceptance Criteria

- Package installs independently.
- Core functionality works against the Azraq database.
- A separate Text-to-SQL application can consume the package through its public API.
- Evaluation produces reproducible comparisons of raw, enriched and retrieved context.
- Accuracy, token usage and latency results are documented.
