"""Central defaults and repository paths for the board-game RAG project.

Keep project-wide tunable values here. Feature-specific dataclasses may
validate these defaults, while CLI arguments can override them per run.
"""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
PROCESSED_DATA_DIR = DATA_ROOT / "processed"

STRUCTURED_SECTIONS_PATH = PROCESSED_DATA_DIR / "structured_sections.jsonl"
STRUCTURE_REPORT_PATH = PROCESSED_DATA_DIR / "structure_report.json"
MANIFEST_PATH = PROCESSED_DATA_DIR / "manifest.jsonl"
CHUNKS_PATH = PROCESSED_DATA_DIR / "chunks.jsonl"
CHUNK_REPORT_PATH = PROCESSED_DATA_DIR / "chunk_report.json"

# Chunking uses a temporary character-based estimate until an embedding model
# and its tokenizer are selected.
CHUNK_MAX_TOKENS = 500
CHUNK_OVERLAP_TOKENS = 80
CHUNK_CHARS_PER_TOKEN = 4
CHUNK_MIN_TOKENS = 50
