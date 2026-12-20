# Answer generation

The answer prompt is in `src/boardgame_rag/generation/prompts/answer_system.txt`; the output JSON schema is in `src/boardgame_rag/generation/schemas/answer.schema.json`. The generator loads both files at runtime. It receives the question plus the context bundle created by `ContextAssembler`, answers in Vietnamese by default, and cites source IDs. Its answer-first policy treats missing edition/official-source warnings as caveats when a passage directly answers the question.

Unless the user explicitly names an expansion, interpret the question as about the base game. Expansion-only rules must not be applied as base-game rules; disclose if the retrieved context cannot distinguish the base game from an expansion.

The JSON response fields include `status`, `answer_basis`, `answer`, `claims`, `citations` (source IDs such as `S1`), `caveats`, and nullable `clarification_question`. `answer_basis` labels a direct rule, an interpretation of source text, an optional house-rule suggestion, or insufficient evidence. When official rules do not specify a disputed action, the model may explain that gap and suggest a clearly labeled house rule; it must not present the suggestion as official. The application validates the schema shape and rejects citation IDs absent from the context. This checks citation references, not whether each claim is truly supported; manual evaluation is still needed.

Run the end-to-end local path after Qdrant and the GGUF are available. The command classifies the Vietnamese query, normalizes/translates it with the rewrite LLM, applies game/edition/expansion hints from the query, retrieves and reranks evidence, then generates the answer. No game or edition flags are required:

```powershell
.venv\Scripts\python.exe scripts\answer_query.py "Trong Catan, tôi có thể xây đường xuyên qua khu định cư đối thủ không?"
```

Model path and generation limits are configured in `src/boardgame_rag/config.py`. If the query does not identify a game unambiguously, retrieval runs without a game filter and the answer prompt is instructed to ask for clarification when needed. The current local model is `models/Qwen3-4B-Q4_K_M.gguf` with full GPU offload (`QUERY_REWRITE_GPU_LAYERS = -1`), `n_ctx = 4096`, `ANSWER_GENERATION_MAX_OUTPUT_TOKENS = 768`, and `ANSWER_GENERATION_TEMPERATURE = 0.1`. It is shared as a single in-process instance for both query rewriting and answer generation in `src/api/service.py`.
