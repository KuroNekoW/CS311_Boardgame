# Hybrid retrieval

The retriever combines dense vector search in Qdrant with local BM25 search over `data/processed/chunks.jsonl`. BM25 indexes the canonical chunk text and metadata in memory on first use. Both methods apply the same optional `game_id`, `edition_id`, and `expansion_id` filters.

Each method returns up to 50 candidates by default. Reciprocal Rank Fusion combines their rankings with `1 / (60 + rank)`, avoiding direct comparison of cosine and BM25 score scales. Adjust the candidate count and RRF constant in `src/boardgame_rag/config.py`. Results expose the fused score and each available method's score/rank for inspection. Use `--dense-only` to compare with vector retrieval alone.

Try exact terms and paraphrases, then compare outputs:

```powershell
.venv\Scripts\python.exe scripts\retrieve_chunks.py "Can I build a road through an opponent's settlement?" --game-id catan
.venv\Scripts\python.exe scripts\retrieve_chunks.py "Can I build a road through an opponent's settlement?" --game-id catan --dense-only
```

Inspect `chunk_id`, `retrieval_score`, `dense_rank`, and `keyword_rank`, then verify the full text and source metadata. A good smoke-test result does not replace an evaluation set with known relevant chunks; systematic recall/precision checks remain a separate roadmap task. BM25 is lexical and does not understand synonyms, so translated and preserved game terms should be passed deliberately when the query pipeline is integrated.
