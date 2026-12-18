"""Thin CLI wrapper to crawl or extend verified forum Q&As into data/eval/eval_dataset.jsonl."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from boardgame_rag.evaluation.crawl_forum_qa import main

if __name__ == "__main__":
    raise SystemExit(main())
