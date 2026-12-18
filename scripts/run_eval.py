"""Thin CLI wrapper to evaluate baseline, full RAG pipeline, or custom chatbots."""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.config import EVAL_DATA_DIR, EVAL_DATASET_PATH, MANIFEST_PATH
from boardgame_rag.evaluation.evaluator import (
    dummy_baseline_fn,
    evaluate_chatbot,
    format_comparison_table,
    format_eval_summary,
    make_oracle_chatbot_fn,
)
from boardgame_rag.evaluation.metrics import (
    make_gemini_judge,
    make_openai_compatible_judge,
    mock_judge_fn,
)
from boardgame_rag.evaluation.rag_adapter import (
    make_local_llama_judge,
    make_rag_chatbot_fn,
)


def _load_callable(spec: str) -> Callable[[str, str], dict]:
    if ":" not in spec:
        raise ValueError(f"Expected 'module.path:function_name', got: {spec}")
    mod_name, fn_name = spec.split(":", 1)
    mod = importlib.import_module(mod_name)
    fn = getattr(mod, fn_name)
    if not callable(fn):
        raise TypeError(f"{spec} is not callable")
    return fn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate BoardGame Rules chatbot on eval_dataset.jsonl.")
    parser.add_argument("--dataset", type=Path, default=EVAL_DATASET_PATH)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--mode", choices=["mock", "oracle", "rag", "custom"], default="mock")
    parser.add_argument("--chatbot-module", help="Python callable 'module.path:func_name' when --mode custom.")
    parser.add_argument("--system-name", help="System label for saved results JSON.")
    parser.add_argument("--judge", choices=["mock", "openai", "gemini", "local"], default="mock")
    parser.add_argument("--judge-model", help="Optional model override for openai/gemini/local judge.")
    parser.add_argument("--limit", type=int, help="Evaluate only first N items.")
    parser.add_argument("--output-dir", type=Path, default=EVAL_DATA_DIR)
    parser.add_argument("--compare", nargs="+", type=Path, help="Compare multiple results_*.json files.")

    # RAG ablation flags (used when --mode rag)
    parser.add_argument("--dense-only", action="store_true", help="Disable BM25+RRF and use dense retrieval only.")
    parser.add_argument("--no-rerank", action="store_true", help="Disable cross-encoder reranking.")
    parser.add_argument("--no-game-filter", action="store_true", help="Disable game_id filtering (ablation).")
    parser.add_argument("--base-game-only", action="store_true", help="Restrict retrieval to base game docs.")
    parser.add_argument("--use-rewrite", action="store_true", help="Enable LLM query rewrite/translation.")
    parser.add_argument("--limit-k", type=int, default=5, help="Top-k retrieved chunks per query (default: 5).")
    parser.add_argument("--language", default="en", help="Answer language for RAG generator (default: en).")

    args = parser.parse_args(argv)

    if args.compare:
        print(format_comparison_table(args.compare))
        return 0

    if not args.dataset.exists():
        print(f"ERROR: Dataset not found: {args.dataset}", file=sys.stderr)
        return 1

    if args.mode == "mock":
        chatbot_fn = dummy_baseline_fn
        default_name = "mock_baseline"
    elif args.mode == "oracle":
        chatbot_fn = make_oracle_chatbot_fn(args.dataset, args.manifest)
        default_name = "oracle"
    elif args.mode == "rag":
        chatbot_fn = make_rag_chatbot_fn(
            limit=args.limit_k,
            dense_only=args.dense_only,
            rerank=not args.no_rerank,
            language=args.language,
            use_rewrite=args.use_rewrite,
            base_game_only=args.base_game_only,
            use_game_filter=not args.no_game_filter,
        )
        default_name = "rag_dense" if args.dense_only else "rag_hybrid"
        if not args.no_rerank:
            default_name += "_rerank"
    else:
        if not args.chatbot_module:
            print("ERROR: --chatbot-module is required when --mode custom.", file=sys.stderr)
            return 1
        chatbot_fn = _load_callable(args.chatbot_module)
        default_name = "custom_chatbot"

    system_name = args.system_name or default_name

    if args.judge == "mock":
        judge_fn = mock_judge_fn
    elif args.judge == "openai":
        judge_fn = make_openai_compatible_judge(model=args.judge_model)
    elif args.judge == "gemini":
        judge_fn = make_gemini_judge(model=args.judge_model)
    else:
        judge_fn = make_local_llama_judge(model=args.judge_model) if args.judge_model else make_local_llama_judge()

    out_path = args.output_dir / f"results_{system_name}.json"
    results = evaluate_chatbot(
        dataset_path=args.dataset,
        chatbot_fn=chatbot_fn,
        judge_fn=judge_fn,
        limit=args.limit,
        manifest_path=args.manifest,
        system_name=system_name,
        output_path=out_path,
    )
    print(format_eval_summary(results))
    print(f"Saved detailed results to: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
