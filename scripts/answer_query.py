"""Retrieve evidence, assemble citations, and generate a grounded answer."""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.context import ContextAssembler
from boardgame_rag.generation import LocalAnswerAdapter, generate_answer
from boardgame_rag.query import (
    LlamaCppTextGenerationAdapter,
    classify_query,
    normalize_and_translate_query,
)
from boardgame_rag.retrieval import Retriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a board-game rules question with citations")
    parser.add_argument("question")
    parser.add_argument("--language", default="vi")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--no-rerank", action="store_true")
    args = parser.parse_args()

    classification = classify_query(args.question)
    rewrite = normalize_and_translate_query(
        args.question,
        LlamaCppTextGenerationAdapter(),
        classification,
    )
    game_id = classification.game_id
    edition_id = classification.edition_hint
    expansion_id = classification.expansion_hint
    hits = Retriever().retrieve(
        rewrite.translated_query,
        limit=args.limit,
        game_id=game_id,
        edition_id=edition_id,
        expansion_id=expansion_id,
        keyword_query=" ".join(rewrite.preserved_terms),
        rerank=not args.no_rerank,
        base_game_only=not expansion_id,
    )
    context = ContextAssembler().build(
        hits,
        game_id=game_id,
        edition_id=edition_id,
        expansion_id=expansion_id,
        base_game_only=not expansion_id,
    )
    answer = generate_answer(rewrite.normalized_query, context, LocalAnswerAdapter(), language=args.language)
    print(json.dumps({"query_rewrite": rewrite.to_dict(), "classification": classification.to_dict(), "answer": answer.to_dict(), "sources": context["sources"], "warnings": context["warnings"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
