"""Public API and data contracts for structure-aware chunking."""

from .chunker import main, pack_section
from .models import ChunkingConfig, ChunkRecord

__all__ = [
    "ChunkingConfig", 
    "ChunkRecord", 
    "main", 
    "pack_section"
]