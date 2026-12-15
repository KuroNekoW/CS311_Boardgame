"""Embedding configuration and output record contracts."""

from dataclasses import dataclass
from typing import TypedDict

from ..config import (
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_DEVICE,
    EMBEDDING_DIMENSION,
    EMBEDDING_MAX_SEQUENCE_LENGTH,
    EMBEDDING_MODEL_NAME,
    EMBEDDING_NORMALIZE,
    EMBEDDING_QUERY_PREFIX,
)


@dataclass(frozen=True)
class EmbeddingConfig:
    model_name: str = EMBEDDING_MODEL_NAME
    dimension: int = EMBEDDING_DIMENSION
    max_sequence_length: int = EMBEDDING_MAX_SEQUENCE_LENGTH
    device: str | None = EMBEDDING_DEVICE
    batch_size: int = EMBEDDING_BATCH_SIZE
    normalize: bool = EMBEDDING_NORMALIZE
    query_prefix: str = EMBEDDING_QUERY_PREFIX

    def __post_init__(self) -> None:
        if not self.model_name:
            raise ValueError("model_name must not be empty")
        if self.dimension < 1:
            raise ValueError("dimension must be positive")
        if self.max_sequence_length < 1:
            raise ValueError("max_sequence_length must be positive")
        if self.batch_size < 1:
            raise ValueError("batch_size must be positive")


class VectorPayload(TypedDict, total=False):
    chunk_id: str
    game_id: str
    edition_id: str
    expansion_id: str
