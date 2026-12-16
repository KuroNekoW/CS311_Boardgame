"""Grounded answer generation and its public contracts."""

from .generator import ANSWER_SCHEMA, ANSWER_SYSTEM_PROMPT, generate_answer
from .llama_cpp_adapter import LocalAnswerAdapter
from .models import GeneratedAnswer

__all__ = ["ANSWER_SCHEMA", "ANSWER_SYSTEM_PROMPT", "GeneratedAnswer", "LocalAnswerAdapter", "generate_answer"]
