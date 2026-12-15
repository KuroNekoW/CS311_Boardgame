"""Normalize a Vietnamese query and translate it for English retrieval."""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.query import LlamaCppTextGenerationAdapter, classify_query, normalize_and_translate_query
from boardgame_rag.config import QUERY_REWRITE_ENABLED, QUERY_REWRITE_MODEL


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Vietnamese question to normalize and translate")
    args = parser.parse_args()
    classification = classify_query(args.query)
    result = normalize_and_translate_query(
        args.query,
        LlamaCppTextGenerationAdapter(),
        classification,
        model=QUERY_REWRITE_MODEL,
        enabled=QUERY_REWRITE_ENABLED,
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
