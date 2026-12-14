"""CLI entry point for extracting rule structure from the active corpus."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.structure import main


if __name__ == "__main__":
    raise SystemExit(main())
