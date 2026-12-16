"""Evaluation dataset builder, metrics, and RAG evaluation runner."""

from .evaluator import (
    dummy_baseline_fn,
    evaluate_chatbot,
    format_comparison_table,
    format_eval_summary,
    make_oracle_chatbot_fn,
)
from .metrics import (
    compute_game_context_match,
    compute_verdict_match,
    parse_judge_json,
)
from .rag_adapter import make_local_llama_judge, make_rag_chatbot_fn

__all__ = [
    "compute_game_context_match",
    "compute_verdict_match",
    "dummy_baseline_fn",
    "evaluate_chatbot",
    "format_comparison_table",
    "format_eval_summary",
    "make_local_llama_judge",
    "make_oracle_chatbot_fn",
    "make_rag_chatbot_fn",
    "parse_judge_json",
]
