"""Retrieve English query results and assemble a bounded cited context bundle."""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.context import ContextAssembler
from boardgame_rag.retrieval import Retriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Build LLM context from retrieved board-game rules")
    parser.add_argument("query", help="English query (translate/rewrite Vietnamese first)")
    parser.add_argument("--limit", type=int, default=5, help="Number of retrieval hits to expand")
    parser.add_argument("--game-id")
    parser.add_argument("--edition-id")
    parser.add_argument("--expansion-id")
    parser.add_argument("--max-chars", type=int, default=None)
    parser.add_argument("--no-neighbors", action="store_true")
    parser.add_argument("--dense-only", action="store_true")
    parser.add_argument("--no-rerank", action="store_true", help="Skip cross-encoder reranking")
    args = parser.parse_args()

    retrieved = Retriever().retrieve(
        args.query,
        limit=args.limit,
        game_id=args.game_id,
        edition_id=args.edition_id,
        expansion_id=args.expansion_id,
        dense_only=args.dense_only,
        rerank=not args.no_rerank,
    )
    assembler = (
        ContextAssembler(max_chars=args.max_chars)
        if args.max_chars is not None
        else ContextAssembler()
    )
    bundle = assembler.build(
        retrieved,
        game_id=args.game_id,
        edition_id=args.edition_id,
        expansion_id=args.expansion_id,
        include_neighbors=not args.no_neighbors,
    )
    print(json.dumps(bundle, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
