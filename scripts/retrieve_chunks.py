"""Search Qdrant and print matching full chunk records from the chunk store."""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.retrieval import Retriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Retrieve rule chunks using an English query")
    parser.add_argument("query", help="English query (translate/rewrite Vietnamese first)")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--game-id")
    parser.add_argument("--edition-id")
    parser.add_argument("--expansion-id")
    parser.add_argument("--keyword-query", help="Optional English terms to add to BM25 query")
    parser.add_argument("--dense-only", action="store_true", help="Disable BM25 and use Qdrant vectors only")
    parser.add_argument("--no-rerank", action="store_true", help="Return the dense/RRF ranking without cross-encoder reranking")
    args = parser.parse_args()

    records = Retriever().retrieve(
        args.query,
        limit=args.limit,
        game_id=args.game_id,
        edition_id=args.edition_id,
        expansion_id=args.expansion_id,
        keyword_query=args.keyword_query,
        dense_only=args.dense_only,
        rerank=not args.no_rerank,
    )
    print(json.dumps(records, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
