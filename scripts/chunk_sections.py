"""CLI entry point for producing structure-aware retrieval chunks."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.chunking import main


if __name__ == "__main__":
    raise SystemExit(main())
