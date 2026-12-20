# Embedding model decision

## Selected model

Use `BAAI/bge-base-en-v1.5` as the first dense-retrieval model. The corpus is English, and the query pipeline translates Vietnamese questions into English before retrieval, so an English model fits both sides without spending inference time on multilingual capability that the current flow does not use.

The base variant produces 768-dimensional vectors with a 512-token limit and reports an English MTEB retrieval score of 53.25, compared with 51.68 for small (384 dimensions) and 54.29 for large (1024 dimensions). Base is the middle point: stronger reported retrieval than small while remaining far lighter than large. For 8,159 current chunks, raw float32 vectors occupy about 24 MiB; doubling from small adds only about 12 MiB. See the [official base model card](https://huggingface.co/BAAI/bge-base-en-v1.5) and its published variant comparison.

## Encoding contract

- Encode each corpus chunk as a passage without a query prefix.
- Prefix the translated English user query with `Represent this sentence for searching relevant passages: ` before encoding.
- Normalize vectors and use cosine similarity.
- Use batch size 32 and `device=None` initially; Sentence Transformers chooses CUDA when the PyTorch environment provides it and otherwise uses CPU.
- Keep the original Vietnamese query for the answer and conversation; use its English translation only for retrieval embedding.

## GPU setup on Windows

`device=None` uses CUDA only when the installed PyTorch wheel exposes it. Check the active virtual environment:

```powershell
.venv\Scripts\python.exe -c "import torch; print(torch.__version__); print('CUDA runtime:', torch.version.cuda); print('CUDA available:', torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'no CUDA device')"
```

If the version ends in `+cpu`, `torch.version.cuda` is `None`, or availability is false, replace that CPU wheel with the official CUDA wheel. This machine's NVIDIA driver reports CUDA 13.3 support, and PyTorch provides CUDA 13.2 wheels:

```powershell
.venv\Scripts\python.exe -m pip install --upgrade --force-reinstall torch --index-url https://download.pytorch.org/whl/cu132
```

Verify `torch.cuda.is_available()` is true before indexing. Then rerun `scripts/embed_chunks.py --device cuda`; it should report `device=cuda:0`. PyTorch's CUDA runtime wheel is independent of the CUDA backend used by `llama-cpp-python`; installing one does not enable the other. See the [official PyTorch Windows install guidance](https://pytorch.org/get-started/locally/) and [CUDA 13.2 wheel index](https://download.pytorch.org/whl/cu132/torch/).

## Storage and retrieval

`data/processed/chunks.jsonl` is the canonical chunk store: each record keeps `chunk_id`, full text, and provenance/metadata. Qdrant stores only the vector and a compact payload containing `chunk_id`, `game_id`, `edition_id`, and `expansion_id` when available. The extra IDs are small and allow Qdrant to filter candidates before ranking; text and rich metadata are not duplicated there.

Retrieval encodes the translated query, searches Qdrant, and resolves the returned `chunk_id` values against the chunk store in score order. The returned records include their full text and metadata, ready to construct LLM context. Stable point IDs make indexing repeatable; use `--recreate` after removing chunks or changing the model/vector contract because normal upserts do not delete stale points.

Run Qdrant locally with Docker Compose:

```powershell
docker compose up -d qdrant
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\embed_chunks.py
```

Use `--recreate` only when you intend to delete and rebuild the collection. Search an English query with `scripts/retrieve_chunks.py`; the query rewrite step can translate Vietnamese first. Docker data lives in the named `qdrant_storage` volume. `docker compose down -v` deletes that volume and its index.

The Compose server is Qdrant 1.16.x, so `requirements.txt` keeps the Python client within one minor version. If the client reports a compatibility warning, align it with the project requirement using `.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt`; do not suppress the warning. Qdrant documents its client/server version compatibility in the [FAQ](https://qdrant.tech/documentation/faq/#compatibility).

The model's 512-token limit is checked against actual model tokenization. The chunker now uses the same tokenizer with a 480-token target and splits residual overlong blocks, leaving headroom below the model limit. The embedder rejects any remaining over-limit record before writing Qdrant points.

## Current status

The encoder is implemented in `src/boardgame_rag/embedding/`; Qdrant and chunk-store lookup are in `src/boardgame_rag/retrieval/`. Qdrant indexing (8,159 chunks) and end-to-end retrieval have been executed locally. A 100-question evaluation pipeline is available in `src/boardgame_rag/evaluation/` and `docs/EVALUATION.md`; full ablation runs remain in progress. Do not rebuild with a different model or dimension without recreating the collection.
