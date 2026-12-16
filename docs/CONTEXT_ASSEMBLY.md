# Context assembly

`ContextAssembler` in `src/boardgame_rag/context/` converts retrieval hits into a bounded context bundle for a later answer model. It returns `context_text`, a `sources` list keyed by citation IDs (`S1`, `S2`, ...), included/omitted chunk IDs and ranks, character usage, and warnings.

## Selection rules

- Recheck optional game, edition, and expansion filters before context construction. If edition metadata is absent or results span editions, emit a warning and keep edition labels; do not claim one edition applies to all chunks.
- Include retrieved chunks first. Optionally add up to one preceding and one following chunk from the same section, with a lower context priority. Adjacent chunks are resolved from the canonical chunk store.
- Remove repeated chunk content and exact Markdown blocks repeated across overlapping source-line ranges. Never truncate an individual rule chunk to fit the budget; omit it and report its ID instead.
- Rank retrieved chunks by reranker score when present (otherwise use retrieval score), then use source authority tier as a tie-breaker. Adjacent chunks inherit a discounted position from their parent. Preserve source tier, URL, title, rights state, edition, and expansion under a citation ID in the bundle.
- Warn when no publisher/official source is present; source tier is included in every citation header. Retrieval scores are included for manual inspection.
- The default budget is 12,000 characters, a temporary limit until an answer-generation model and tokenizer are selected. Adjust `CONTEXT_MAX_CHARS` in `config.py` or use the CLI override.

Inspect a context bundle from an English query:

```powershell
.venv\Scripts\python.exe scripts\assemble_context.py "Can I build a road through an opponent's settlement?" --game-id catan
```

Use the generated `context_text` as LLM context and instruct the answer model to cite the `S#` labels. The current project has not selected or integrated the final answer model yet.
