# FS-02 — Question-Aware Context Retrieval

**Objective:** Retrieve compact, relevant database context for natural-language questions to improve Text-to-SQL generation.

## References
- [nse-rag](https://github.com/suriyadeepan/nse-rag) — Existing retrieval, ranking and metadata components to reuse.
- [CHESS](https://github.com/ShayanTalaei/CHESS) — Context retrieval and schema selection architecture.
- [Sentence Transformers](https://github.com/UKPLab/sentence-transformers) — Dense embeddings.
- [Chroma](https://github.com/chroma-core/chroma) — Vector storage.
- [rank_bm25](https://github.com/dorianbrown/rank_bm25) — BM25 retrieval.
- [Cohere Rerank](https://docs.cohere.com/docs/rerank) — Optional reranking.

## Requirements

- Reuse/adapt nse-rag components:
  - Dense retrieval: SentenceTransformers + Chroma.
  - Keyword retrieval: BM25.
  - Fusion: Reciprocal Rank Fusion (RRF).
  - Optional reranking: Cohere Rerank.
- Index enriched schema metadata, descriptions, representative values and validated relationships.
- Retrieve relevant tables, columns, descriptions, values and eligible JOIN paths for each question.
- Preserve subtype-aware JOIN conditions.
- Enforce configurable context/token budgets.
- Return compact, structured, LLM-ready context.
- Support independently exercising dense, keyword and hybrid retrieval.
- Expose a documented Python API and CLI for context retrieval.
- Keep retrieval components modular and independently configurable.

## Acceptance Criteria

- Relevant schema context is retrieved for natural-language questions.
- Only validated relationships are supplied as eligible JOIN paths.
- Retrieval respects configured context budgets.
- Retrieval methods can be independently evaluated.
- Context output is consumable by external Text-to-SQL applications.

## Deferred

- Validated SQL-example retrieval.
- Advanced reranking and retrieval optimization.
