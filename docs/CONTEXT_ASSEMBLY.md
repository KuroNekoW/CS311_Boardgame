# Context assembly

`ContextAssembler` in `src/boardgame_rag/context/` converts retrieval hits into a bounded context bundle for a later answer model. It returns `context_text`, a `sources` list keyed by citation IDs (`S1`, `S2`, ...), included/omitted chunk IDs and ranks, character usage, and warnings.

## Selection rules

- Recheck optional game, edition, and expansion filters before context construction. If edition metadata is absent or results span editions, emit a warning and keep edition labels; do not claim one edition applies to all chunks.
- Include retrieved chunks first. Adjacent chunks from the same section can optionally be added (`CONTEXT_NEIGHBOR_WINDOW` is currently `0` by default to reduce latency and noise). Adjacent chunks are resolved from the canonical chunk store.
- Remove repeated chunk content and exact Markdown blocks repeated across overlapping source-line ranges. Never truncate an individual rule chunk to fit the budget; omit it and report its ID instead.
- Rank retrieved chunks by reranker score when present (otherwise use retrieval score), then use source authority tier as a tie-breaker. Adjacent chunks inherit a discounted position from their parent. Preserve source tier, URL, title, rights state, edition, and expansion under a citation ID in the bundle.
- Warn when no publisher/official source is present; source tier is included in every citation header. Retrieval scores are included for manual inspection.
- The default budget is `7,000` characters (`CONTEXT_MAX_CHARS = 7_000` in `src/boardgame_rag/config.py`), tuned for local Qwen3-4B inference latency. Adjust `CONTEXT_MAX_CHARS` in `config.py` or use the CLI override.

Inspect a context bundle from an English query:

```powershell
.venv\Scripts\python.exe scripts\assemble_context.py "Can I build a road through an opponent's settlement?" --game-id catan
```

Use the generated `context_text` as LLM context and instruct the answer model to cite the `S#` labels. This bundle is consumed directly by `scripts/answer_query.py` and `src/api/service.py` using the local `Qwen3-4B-Q4_K_M.gguf` model.
