"""Central defaults and repository paths for the board-game RAG project.

Keep project-wide tunable values here. Feature-specific dataclasses may
validate these defaults, while CLI arguments can override them per run.
"""

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
PROCESSED_DATA_DIR = DATA_ROOT / "processed"

STRUCTURED_SECTIONS_PATH = PROCESSED_DATA_DIR / "structured_sections.jsonl"
STRUCTURE_REPORT_PATH = PROCESSED_DATA_DIR / "structure_report.json"
MANIFEST_PATH = PROCESSED_DATA_DIR / "manifest.jsonl"
GAMES_METADATA_PATH = PROCESSED_DATA_DIR / "games_metadata.jsonl"
CHUNKS_PATH = PROCESSED_DATA_DIR / "chunks.jsonl"
CHUNK_REPORT_PATH = PROCESSED_DATA_DIR / "chunk_report.json"
SESSIONS_DB_PATH = PROCESSED_DATA_DIR / "sessions.db"
FEEDBACK_LOG_PATH = PROCESSED_DATA_DIR / "feedback_log.jsonl"
EVAL_DATA_DIR = DATA_ROOT / "eval"
EVAL_DATASET_PATH = EVAL_DATA_DIR / "eval_dataset.jsonl"
EVAL_SUMMARY_PATH = EVAL_DATA_DIR / "dataset_summary.json"
QDRANT_URL = "http://localhost:6333"
QDRANT_COLLECTION = "boardgame_chunks"
QDRANT_TIMEOUT_SECONDS = 30
QDRANT_UPSERT_BATCH_SIZE = 128
# Retrieve this many candidates per method before reciprocal-rank fusion.
RETRIEVAL_CANDIDATE_LIMIT = 50
RETRIEVAL_RRF_K = 60
RETRIEVAL_BM25_K1 = 1.5
RETRIEVAL_BM25_B = 0.75
RERANKER_MODEL_NAME = "BAAI/bge-reranker-base"
RERANKER_CANDIDATE_LIMIT = 20
RERANKER_MAX_LENGTH = 512
RERANKER_BATCH_SIZE = 16
RERANKER_DEVICE = None  # Use CUDA when available, otherwise CPU.
# Adaptive / Corrective RAG (at most 1 extra retrieval round).
ADAPTIVE_RAG_ENABLED = True
ADAPTIVE_RERANK_SCORE_THRESHOLD = 0.0
ADAPTIVE_FALLBACK_MAX_SUBQUERIES = 2
CONTEXT_MAX_CHARS = 9_500
CONTEXT_NEIGHBOR_WINDOW = 1
CONTEXT_NEIGHBOR_SCORE_FACTOR = 0.7
# "edges" places the strongest chunk first and the 2nd strongest last to reduce
# lost-in-the-middle effects on small local LLMs; "relevance" keeps strict desc order.
CONTEXT_REORDER_STRATEGY = "edges"

# Session / conversation memory defaults.
SESSION_HISTORY_WINDOW = 6  # max messages (3 user/assistant turns) kept in prompt context

# Basic API guardrails.
API_RATE_LIMIT_REQUESTS = 30
API_RATE_LIMIT_WINDOW_SECONDS = 60

DEFAULT_USER_LANGUAGE = "vi"
DEFAULT_SEARCH_LANGUAGE = "en"
QUERY_GAME_MATCH_MIN_CHARS = 3

# Local GGUF query rewriting through llama-cpp-python. GPU offload is detected
# by the adapter; CPU-only installs remain supported.
QUERY_REWRITE_ENABLED = True
QUERY_REWRITE_MODEL_PATH = Path(
    os.getenv("BOARDGAME_LLM_MODEL_PATH", str(PROJECT_ROOT / "models" / "Qwen3-8B-Q4_K_M.gguf"))
)
QUERY_REWRITE_MODEL = QUERY_REWRITE_MODEL_PATH.name
QUERY_REWRITE_CONTEXT_SIZE = 8192
QUERY_REWRITE_GPU_LAYERS = -1  # Offload all layers; Qwen3-8B Q4_K_M (~5.0 GB) fits on 8 GB+ GPUs.
QUERY_REWRITE_MAX_OUTPUT_TOKENS = 256
QUERY_REWRITE_TEMPERATURE = 0.0
ANSWER_GENERATION_MAX_OUTPUT_TOKENS = 1024
ANSWER_GENERATION_TEMPERATURE = 0.1

# English dense retrieval with a quality/speed balance. Embed English corpus
# chunks directly; prefix translated user queries with the BGE instruction.
EMBEDDING_MODEL_NAME = "BAAI/bge-base-en-v1.5"
EMBEDDING_DIMENSION = 768
EMBEDDING_MAX_SEQUENCE_LENGTH = 512
EMBEDDING_DEVICE = None  # Let Sentence Transformers choose CUDA or CPU.
EMBEDDING_BATCH_SIZE = 32
EMBEDDING_NORMALIZE = True
EMBEDDING_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Chunking uses the selected embedding tokenizer and leaves margin below 512.
CHUNK_MAX_TOKENS = 480
CHUNK_OVERLAP_TOKENS = 80
# Approximation fallback for direct library use before configuring a tokenizer.
CHUNK_CHARS_PER_TOKEN = 4
CHUNK_MIN_TOKENS = 50
