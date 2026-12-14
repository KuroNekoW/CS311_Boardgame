"""Configuration and data contracts for retrieval chunks."""

from dataclasses import dataclass
from typing import TypedDict

from ..config import CHUNK_MAX_TOKENS, CHUNK_MIN_TOKENS, CHUNK_OVERLAP_TOKENS


@dataclass(frozen=True)
class ChunkingConfig:
    max_tokens: int = CHUNK_MAX_TOKENS
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS

    def __post_init__(self) -> None:
        if self.max_tokens < CHUNK_MIN_TOKENS:
            raise ValueError(f"max_tokens must be at least {CHUNK_MIN_TOKENS}")
        if not 0 <= self.overlap_tokens < self.max_tokens:
            raise ValueError("overlap_tokens must be non-negative and smaller than max_tokens")


class ChunkRecord(TypedDict, total=False):
    schema_version: int
    chunk_id: str
    section_id: str
    doc_id: str
    game_id: str
    section_type: str
    heading_path: list[str]
    source_url: str
    edition_id: str | None
    expansion_id: str | None
    source_line_start: int | None
    source_line_end: int | None
    text: str
    markdown_content: str
    token_estimate: int
    max_tokens: int
    oversize: bool
    content_hash: str
