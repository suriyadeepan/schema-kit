# Vendored XiYan-DBDescGen files

- Upstream: https://github.com/XGenerationLab/XiYan-DBDescGen
- Commit: `c38fb5e3d0a72b8ca7718d9e73ae0ae69bd085fb`
- License: Apache-2.0; see `LICENSE`.
- Vendored files: `components.py`, `default_prompts.py`, `call_llamaindex_llm.py`, `mschema.py`, `type_engine.py`, and `utils.py`.
- Local changes: imports use package-relative paths; LLM failures raise after retries instead of returning empty placeholder text; model response JSON is parsed with `json.loads` instead of `eval`.
- The database-reflecting `SchemaEngine` is intentionally not used. This adapter supplies a sanitized schema/profile context to XiYan description components so sensitive columns never enter prompt construction.
