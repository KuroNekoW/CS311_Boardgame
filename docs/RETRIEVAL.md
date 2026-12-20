# Hybrid retrieval

The retriever combines dense vector search in Qdrant with local BM25 search over `data/processed/chunks.jsonl`. BM25 indexes the canonical chunk text and metadata in memory on first use. Both methods apply the same optional `game_id`, `edition_id`, and `expansion_id` filters.

Each method returns up to 50 candidates by default. Reciprocal Rank Fusion combines their rankings with `1 / (60 + rank)`, avoiding direct comparison of cosine and BM25 score scales. A cross-encoder (`BAAI/bge-reranker-base`) then scores the top 20 RRF candidates (`RERANKER_CANDIDATE_LIMIT = 20`) against the English query and orders the final results. The reranker loads lazily on first use, uses CUDA when available, and runs batches of 16 (`RERANKER_BATCH_SIZE = 16`). The first run downloads the model. Its score is a relevance logit; use it to order results within that query, not as a probability or across-query confidence.

Adjust the candidate count, RRF constant, reranker model, max input length, batch size, and device in `src/boardgame_rag/config.py`. Results retain `retrieval_score`, dense/BM25 scores and ranks, and add `rerank_score`/`rerank_rank`. Use `--dense-only` to compare vector candidates alone, and `--no-rerank` to inspect the original dense/RRF order.

Try exact terms and paraphrases, then compare outputs:

```powershell
.venv\Scripts\python.exe scripts\retrieve_chunks.py "Can I build a road through an opponent's settlement?" --game-id catan
.venv\Scripts\python.exe scripts\retrieve_chunks.py "Can I build a road through an opponent's settlement?" --game-id catan --dense-only
.venv\Scripts\python.exe scripts\retrieve_chunks.py "Can I build a road through an opponent's settlement?" --game-id catan --no-rerank
```

Inspect `chunk_id`, `retrieval_score`, `rerank_score`, `dense_rank`, and `keyword_rank`, then verify the full text and source metadata. Compare reranked output with `--no-rerank`. Reranking can reorder only the retrieved candidates; it cannot recover a relevant chunk missing from both candidate lists. Use the 100-question evaluation runner in `docs/EVALUATION.md` (`scripts/run_eval.py`) to run systematic ablation comparisons. BM25 is lexical and does not understand synonyms, so translated and preserved game terms should be passed deliberately when the query pipeline is integrated.
