"""Crawl and normalize verified boardgame rules Q&As from Board & Card Games Stack Exchange."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import time
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from ..config import EVAL_DATA_DIR, EVAL_DATASET_PATH, GAMES_METADATA_PATH

SE_API_BASE = "https://api.stackexchange.com/2.3"
SE_SITE = "boardgames"
USER_AGENT = "CS311-Academic-RAG-Eval/1.0 (Educational BoardGame Rules Eval)"

DEFAULT_EVAL_GAMES = [
    "catan",
    "dominion",
    "ticket-to-ride",
    "carcassonne",
    "pandemic",
    "7wonders",
    "agricola",
    "uno",
    "bang",
    "exploding-kittens",
    "splendor",
    "gloomhaven",
]

GAME_ID_TO_SE_TAG: dict[str, str] = {
    "7wonders": "7-wonders",
    "avalon": "the-resistance-avalon",
}

EXCLUDED_SE_TAGS = {
    "house-rules",
    "strategy",
    "game-recommendation",
    "game-identification",
    "history",
    "etiquette",
    "components",
    "storage",
    "design",
    "mathematics",
    "probability",
    "variants",
    "terminology",
    "online",
    "software",
    "pnp",
    "game-design",
    "tactics",
}

NON_RULES_TITLE_PATTERNS = [
    re.compile(r"\bhouse\s+rules?\b", re.I),
    re.compile(r"\bbest\s+strategy\b", re.I),
    re.compile(r"\bgood\s+strategy\b", re.I),
    re.compile(r"\bstrategy\b", re.I),
    re.compile(r"\bluck\b", re.I),
    re.compile(r"\bhow\s+do\s+you\s+overcome\b", re.I),
    re.compile(r"\bhow\s+can\s+i\s+beat\b", re.I),
    re.compile(r"\bhow\s+to\s+win\b", re.I),
    re.compile(r"\bwhere\s+can\s+i\s+(?:find|get|buy|download)\b", re.I),
    re.compile(r"\bwhere\s+to\s+(?:find|get|buy|download)\b", re.I),
    re.compile(r"\bwhy\s+did\s+the\s+creators\b", re.I),
    re.compile(r"\bwhy\s+take\s+the\s+extra\s+step\b", re.I),
    re.compile(r"\bpdf\b", re.I),
    re.compile(r"\bobjectionable\b", re.I),
    re.compile(r"\betiquette\b", re.I),
    re.compile(r"\brecommend(?:ation|ations)?\b", re.I),
    re.compile(r"\bmake\s+.+\s+work\s+well\b", re.I),
]

NON_RULES_BODY_PATTERNS = [
    re.compile(r"\bwhat\s+strategies\b", re.I),
    re.compile(r"\bhouse\s+rules\s+needed\b", re.I),
]

IMAGE_DEPENDENT_PATTERNS = [
    re.compile(r"\bas\s+shown\s+in\b", re.I),
    re.compile(r"\bin\s+(?:this|the)\s+(?:picture|photo|image)\b", re.I),
    re.compile(r"\battached\s+(?:image|picture|photo)\b", re.I),
    re.compile(r"\bscreenshot\b", re.I),
    re.compile(r"\bsee\s+(?:the\s+)?(?:image|picture|photo)\b", re.I),
]

MIN_TEXT_LEN = 50
MAX_TEXT_LEN = 2500

_YES_NO_AUX_RE = re.compile(
    r"^(?:can|may|does|do|is|are|must|should|will|would|could|have|has|am)\b",
    re.I,
)
_OPEN_INTERROGATIVE_RE = re.compile(
    r"^(?:how|what|why|when|where|which|who)\b",
    re.I,
)
_VERDICT_PHRASE_RE = re.compile(
    r"\b(?:allowed\s+to|legal\s+to|valid\s+to|possible\s+to|can\s+i\b|can\s+you\b|can\s+a\s+player\b|does\s+a\s+player\b)\b",
    re.I,
)
_LEADING_GAME_PREFIX_RE = re.compile(
    r"^(?:in\s+(?:the\s+game\s+)?[A-Za-z0-9!:'\s-]+,\s*|[A-Za-z0-9!:'\s-]+:\s*)",
    re.I,
)

_CONDITIONAL_RE = re.compile(
    r"\b(?:it\s+depends|depends\s+on|only\s+if)\b"
    r"|^(?:yes|no)[,;]\s*(?:if|unless|provided|as\s+long\s+as|except|but)\b",
    re.I,
)
_YES_RE = re.compile(
    r"^(?:yes\b|correct\b|indeed\b|you\s+can\b|you\s+may\b|it\s+does\b|they\s+do\b"
    r"|that\s+is\s+(?:correct|allowed|legal)\b)",
    re.I,
)
_NO_RE = re.compile(
    r"^(?:no\b|nope\b|not\s+allowed\b|you\s+cannot\b|you\s+can't\b|you\s+may\s+not\b"
    r"|it\s+does\s+not\b|it\s+doesn't\b|they\s+do\s+not\b|never\b|no,)",
    re.I,
)


def load_games_metadata(metadata_path: Path) -> dict[str, dict]:
    """Load crawled game metadata JSONL keyed by game_id."""
    if not metadata_path.exists():
        return {}
    result: dict[str, dict] = {}
    for line in metadata_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        gid = row.get("game_id")
        if gid:
            result[gid] = row
    return result


def has_image_dependency(question_html: str, question_text: str) -> bool:
    """Return True if the question relies on embedded images or visual references."""
    if "<img" in (question_html or "").lower():
        return True
    return any(p.search(question_text or "") for p in IMAGE_DEPENDENT_PATTERNS)


def is_rules_question(tags: list[str], title: str, question_text: str = "") -> bool:
    """Filter out non-rules tags (house-rules, strategy, etc.) and opinion/strategy titles."""
    lowered_tags = {t.lower() for t in (tags or [])}
    if lowered_tags & EXCLUDED_SE_TAGS:
        return False
    clean_title = html_lib.unescape(title or "")
    if any(p.search(clean_title) for p in NON_RULES_TITLE_PATTERNS):
        return False
    if question_text and any(p.search(question_text) for p in NON_RULES_BODY_PATTERNS):
        return False
    return True


def clean_se_html_to_text(raw_html: str) -> str:
    """Convert Stack Exchange HTML body to clean plain text preserving paragraph breaks."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "lxml")
    for tag in soup.select("script, style"):
        tag.decompose()

    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(["p", "li", "blockquote", "h1", "h2", "h3", "h4"]):
        if block.name == "li":
            block.insert_before("\n- ")
        else:
            block.insert_after("\n")

    text = html_lib.unescape(soup.get_text())
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    joined = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def classify_question_type(title: str, question_text: str) -> str:
    """Classify a rules question as 'yes_no_verdict' or 'rule_explanation'."""
    clean_title = html_lib.unescape(title or "").strip()
    stripped = _LEADING_GAME_PREFIX_RE.sub("", clean_title).strip()
    candidate = stripped or clean_title

    if not _OPEN_INTERROGATIVE_RE.search(candidate) and _YES_NO_AUX_RE.search(candidate):
        return "yes_no_verdict"

    combined = f"{clean_title}\n{(question_text or '')[:300]}"
    if not _OPEN_INTERROGATIVE_RE.search(clean_title) and _VERDICT_PHRASE_RE.search(combined):
        return "yes_no_verdict"

    return "rule_explanation"


def infer_expected_verdict(answer_text: str, question_type: str) -> tuple[str | None, bool]:
    """Infer YES / NO / CONDITIONAL verdict and whether manual review is recommended."""
    if question_type != "yes_no_verdict":
        return None, False

    lead = re.sub(r"\s+", " ", (answer_text or "")[:250]).strip()
    if not lead:
        return None, True

    if _CONDITIONAL_RE.search(lead):
        return "CONDITIONAL", True
    if _YES_RE.search(lead):
        return "YES", False
    if _NO_RE.search(lead):
        return "NO", False
    return None, True


class StackExchangeQACrawler:
    """Polite, resumable Stack Exchange API v2.3 crawler for verified boardgame rules Q&A."""

    def __init__(
        self,
        output_dir: Path | str = EVAL_DATA_DIR,
        metadata_path: Path | str = GAMES_METADATA_PATH,
        delay_sec: float = 1.0,
        force: bool = False,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.raw_dir = self.output_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_map = load_games_metadata(Path(metadata_path))
        self.delay_sec = delay_sec
        self.force = force

        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self._last_req_ts: float = 0.0

    def _polite_wait(self) -> None:
        if self._last_req_ts <= 0:
            return
        elapsed = time.monotonic() - self._last_req_ts
        remaining = self.delay_sec - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def _api_get(self, endpoint: str, params: dict) -> dict:
        self._polite_wait()
        url = f"{SE_API_BASE}/{endpoint.lstrip('/')}"
        resp = self.session.get(url, params=params, timeout=20)
        self._last_req_ts = time.monotonic()

        if resp.status_code in (403, 429):
            raise RuntimeError(f"Stack Exchange rate-limited/blocked ({resp.status_code}) on {url}")
        resp.raise_for_status()

        payload = resp.json()
        if payload.get("error_id"):
            raise RuntimeError(
                f"Stack Exchange API error {payload.get('error_id')}: {payload.get('error_message')}"
            )
        if payload.get("backoff"):
            time.sleep(float(payload["backoff"]) + 0.5)
        return payload

    def _load_or_fetch_game_raw(self, game_id: str, max_questions_fetch: int) -> tuple[dict, dict]:
        se_tag = GAME_ID_TO_SE_TAG.get(game_id, game_id)
        q_cache = self.raw_dir / f"{game_id}_questions.json"
        a_cache = self.raw_dir / f"{game_id}_answers.json"

        if q_cache.exists() and not self.force:
            q_payload = json.loads(q_cache.read_text(encoding="utf-8"))
        else:
            q_payload = self._api_get(
                "search/advanced",
                {
                    "site": SE_SITE,
                    "tagged": se_tag,
                    "accepted": "True",
                    "sort": "votes",
                    "order": "desc",
                    "pagesize": max_questions_fetch,
                    "filter": "withbody",
                },
            )
            q_cache.write_text(json.dumps(q_payload, indent=2, ensure_ascii=False), encoding="utf-8")

        answer_ids = [
            str(q["accepted_answer_id"])
            for q in q_payload.get("items", [])
            if q.get("accepted_answer_id")
        ]

        if not answer_ids:
            a_payload = {"items": []}
        elif a_cache.exists() and not self.force:
            a_payload = json.loads(a_cache.read_text(encoding="utf-8"))
        else:
            all_answers: list[dict] = []
            for start in range(0, len(answer_ids), 100):
                batch_ids = ";".join(answer_ids[start : start + 100])
                part = self._api_get(
                    f"answers/{batch_ids}",
                    {"site": SE_SITE, "filter": "withbody", "pagesize": 100},
                )
                all_answers.extend(part.get("items", []))
            a_payload = {"items": all_answers}
            a_cache.write_text(json.dumps(a_payload, indent=2, ensure_ascii=False), encoding="utf-8")

        return q_payload, a_payload

    def fetch_game_qa(
        self,
        game_id: str,
        max_questions_fetch: int = 40,
        min_score: int = 2,
    ) -> list[dict]:
        """Fetch, filter, and normalize accepted rules Q&As for a single game_id."""
        q_payload, a_payload = self._load_or_fetch_game_raw(game_id, max_questions_fetch)
        answers_by_id = {a["answer_id"]: a for a in a_payload.get("items", [])}

        meta = self.metadata_map.get(game_id, {})
        game_name = meta.get("game_name") or game_id.replace("-", " ").title()
        if game_id == "gloomhaven" and game_name == "Founders of Gloomhaven":
            game_name = "Gloomhaven"

        candidates: list[dict] = []
        for q in q_payload.get("items", []):
            aid = q.get("accepted_answer_id")
            ans = answers_by_id.get(aid)
            if not ans or not ans.get("is_accepted"):
                continue
            if int(ans.get("score", 0)) < min_score:
                continue

            raw_title = html_lib.unescape(q.get("title", "")).strip()
            q_html = q.get("body", "")
            q_text = clean_se_html_to_text(q_html)
            if not is_rules_question(q.get("tags", []), raw_title, q_text):
                continue

            if has_image_dependency(q_html, q_text):
                continue

            a_text = clean_se_html_to_text(ans.get("body", ""))
            if not (MIN_TEXT_LEN <= len(q_text) <= MAX_TEXT_LEN):
                continue
            if not (MIN_TEXT_LEN <= len(a_text) <= MAX_TEXT_LEN):
                continue

            q_type = classify_question_type(raw_title, q_text)
            expected_verdict, needs_review = infer_expected_verdict(a_text, q_type)

            full_question = f"{raw_title}\n\n{q_text}" if raw_title.lower() not in q_text.lower() else q_text
            candidates.append(
                {
                    "game_id": game_id,
                    "game_name": game_name,
                    "source_url": q.get("link", ""),
                    "question_title": raw_title,
                    "question": full_question,
                    "ground_truth_answer": a_text,
                    "answer_score": int(ans.get("score", 0)),
                    "is_accepted": True,
                    "question_type": q_type,
                    "expected_verdict": expected_verdict,
                    "needs_manual_review": needs_review,
                }
            )

        candidates.sort(key=lambda r: r["answer_score"], reverse=True)
        return candidates

    def build_dataset(
        self,
        game_ids: list[str] | None = None,
        target_count: int = 100,
        per_game_cap: int = 10,
        min_score: int = 2,
        output_path: Path | None = None,
        extend_existing: bool = False,
    ) -> dict:
        """Build balanced eval_dataset.jsonl across selected games and save dataset_summary.json."""
        selected_games = game_ids or DEFAULT_EVAL_GAMES
        out_file = Path(output_path) if output_path else (self.output_dir / "eval_dataset.jsonl")
        out_file.parent.mkdir(parents=True, exist_ok=True)

        existing_records: list[dict] = []
        seen_urls: set[str] = set()
        per_game_counts: Counter[str] = Counter()
        if extend_existing and out_file.exists():
            existing_records = [
                json.loads(line)
                for line in out_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            for rec in existing_records:
                if rec.get("source_url"):
                    seen_urls.add(rec["source_url"])
                if rec.get("game_id"):
                    per_game_counts[rec["game_id"]] += 1

        pools: dict[str, list[dict]] = {}
        for gid in selected_games:
            raw_pool = self.fetch_game_qa(gid, max_questions_fetch=40, min_score=min_score)
            pools[gid] = [c for c in raw_pool if c.get("source_url") not in seen_urls]

        newly_chosen: list[dict] = []
        idx_per_game: dict[str, int] = {gid: 0 for gid in selected_games}

        while len(existing_records) + len(newly_chosen) < target_count:
            progressed = False
            for gid in selected_games:
                if len(existing_records) + len(newly_chosen) >= target_count:
                    break
                if per_game_counts[gid] >= per_game_cap:
                    continue
                pos = idx_per_game[gid]
                if pos < len(pools[gid]):
                    item = pools[gid][pos]
                    idx_per_game[gid] = pos + 1
                    url = item.get("source_url")
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    newly_chosen.append(item)
                    per_game_counts[gid] += 1
                    progressed = True
            if not progressed:
                break

        records: list[dict] = list(existing_records)
        start_idx = len(existing_records) + 1
        for offset, item in enumerate(newly_chosen):
            rec = {"id": f"se_{start_idx + offset:03d}", **item}
            records.append(rec)

        out_file.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else ""),
            encoding="utf-8",
        )

        q_type_counts = Counter(r["question_type"] for r in records)
        verdict_counts = Counter(str(r["expected_verdict"]) for r in records)
        review_count = sum(1 for r in records if r["needs_manual_review"])
        selected_counts = Counter(r["game_id"] for r in records)

        summary = {
            "output_path": str(out_file),
            "existing_items_kept": len(existing_records),
            "new_items_added": len(newly_chosen),
            "total_items": len(records),
            "games_requested": len(selected_games),
            "available_pool_per_game": {gid: len(pools[gid]) for gid in selected_games},
            "selected_per_game": {gid: selected_counts[gid] for gid in selected_games},
            "question_types": dict(q_type_counts),
            "expected_verdicts": dict(verdict_counts),
            "needs_manual_review_count": review_count,
        }
        summary_path = out_file.parent / "dataset_summary.json"
        summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crawl verified Q&A eval set from boardgames.stackexchange.com.")
    parser.add_argument("--games", nargs="+", default=DEFAULT_EVAL_GAMES, help="List of game_id slugs to query.")
    parser.add_argument("--target-count", type=int, default=100, help="Target total questions (default: 100).")
    parser.add_argument("--per-game", type=int, default=10, help="Max questions per game (default: 10).")
    parser.add_argument("--min-score", type=int, default=2, help="Minimum accepted answer score (default: 2).")
    parser.add_argument("--output", type=Path, default=EVAL_DATASET_PATH, help="Output JSONL path.")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay in seconds between API calls.")
    parser.add_argument("--extend", action="store_true", help="Keep existing eval_dataset.jsonl items and append new ones.")
    parser.add_argument("--force", action="store_true", help="Ignore raw API cache and re-fetch.")
    args = parser.parse_args(argv)

    crawler = StackExchangeQACrawler(
        output_dir=args.output.parent,
        delay_sec=args.delay,
        force=args.force,
    )
    summary = crawler.build_dataset(
        game_ids=args.games,
        target_count=args.target_count,
        per_game_cap=args.per_game,
        min_score=args.min_score,
        output_path=args.output,
        extend_existing=args.extend,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["total_items"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
