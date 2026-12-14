"""Extract heading-based rule sections and heuristic rule markers from corpus Markdown.

This creates a structure-aware intermediate for chunking; it does not chunk or index.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ..config import DATA_ROOT, MANIFEST_PATH, PROCESSED_DATA_DIR, STRUCTURE_REPORT_PATH, STRUCTURED_SECTIONS_PATH


HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```+|~~~+)")
UNORDERED_LIST = re.compile(r"^\s*[-+*]\s+")
ORDERED_LIST = re.compile(r"^\s*\d+[.)]\s+")
MARKERS = {
    "condition": re.compile(
        r"\b(only\s+if|if|when|unless|provided\s+that|as\s+long\s+as|before|after|once)\b",
        re.IGNORECASE,
    ),
    "exception": re.compile(
        r"\b(except(?:ion)?(?:\s+for)?|however|does\s+not\s+apply|do\s+not\s+apply|instead|unless)\b",
        re.IGNORECASE,
    ),
    "restriction": re.compile(r"\b(must\s+not|may\s+not|cannot|can\s+not|not\s+allowed)\b", re.IGNORECASE),
}


def read_jsonl(path: Path) -> list[dict]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        if not isinstance(item, dict):
            raise ValueError(f"{path}:{line_number}: expected a JSON object")
        records.append(item)
    return records


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def parse_frontmatter(lines: list[str], path: Path) -> tuple[int, dict[str, str]]:
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"Missing front matter: {path}")
    closing = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if closing is None:
        raise ValueError(f"Unclosed front matter: {path}")
    values = {}
    for line in lines[1:closing]:
        if ": " not in line:
            continue
        key, value = line.split(": ", 1)
        value = value.strip()
        if value.startswith('"') and value.endswith('"'):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = value[1:-1]
        values[key] = value
    return closing, values


def classify_section(heading: str | None, doc_type: str) -> str:
    text = (heading or "").strip().lower()
    compact = re.sub(r"[^a-z0-9]+", " ", text).strip()
    if doc_type == "faq_errata":
        return "faq_errata"
    patterns = (
        ("components", r"\b(components?|contents?|equipment|game materials|what you need|in the box)\b"),
        ("setup", r"\b(set ?up|setting up|initial setup|preparation|before you begin|build the board)\b"),
        ("objective", r"\b(objective|goal|aim of the game|object of the game)\b"),
        ("turn_order", r"\b(turn(?: order| overview| sequence| structure| end)?|order of play|sequence of play|player'?s turn|round structure|rounds? of play|phases? of the game|phase\s+(?:[ivx]+|\d+))\b"),
        ("game_flow", r"\b(game play|gameplay|playing the game|how to play)\b"),
        ("variant_mode", r"\b(variant|solo play|team play|playing in teams|scenario)\b"),
        ("actions", r"\b(actions?|action phase|on your turn|taking a turn|what to do on your turn|player actions|play|playing|take an action|perform an action)\b"),
        ("scoring", r"\b(scoring|score|points?|victory points?|winning|end of (the )?game|game end|final scoring)\b"),
        ("faq_errata", r"\b(faq|frequently asked|errata|questions and answers)\b"),
    )
    for label, pattern in patterns:
        if re.search(pattern, compact):
            return label
    if doc_type == "tips_strategy":
        return "strategy"
    if doc_type == "overview":
        return "overview"
    if heading is None:
        return "document_intro"
    return "other"


def markdown_features(lines: list[str]) -> list[str]:
    features = set()
    for line in lines:
        if re.match(r"^\s*\|.*\|\s*$", line):
            features.add("table")
        if UNORDERED_LIST.match(line) or ORDERED_LIST.match(line):
            features.add("list")
        if line.lstrip().startswith(">"):
            features.add("blockquote")
        if line.lstrip().startswith(("```", "~~~")):
            features.add("code_block")
        if re.search(r"!\[[^\]]*\]\([^)]*\)", line):
            features.add("image")
    return sorted(features)


def marker_hits(lines: list[str], source_start_line: int) -> list[dict]:
    hits = []
    fenced = False
    fence_char = None
    for offset, line in enumerate(lines):
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)[0]
            if not fenced:
                fenced, fence_char = True, marker
            elif marker == fence_char:
                fenced, fence_char = False, None
            continue
        if fenced or not line.strip():
            continue
        for marker_type, pattern in MARKERS.items():
            match = pattern.search(line)
            if match:
                hits.append(
                    {
                        "type": marker_type,
                        "marker": match.group(0),
                        "line": source_start_line + offset,
                        "excerpt": re.sub(r"\s+", " ", line.strip())[:240],
                    }
                )
    return hits


def extract_document(markdown: str, document: dict) -> list[dict]:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    frontmatter_end, frontmatter = parse_frontmatter(lines, Path(document["file_path"]))
    for field in ("doc_id", "game_id", "game_name", "doc_type", "title", "source_url"):
        if str(frontmatter.get(field, "")) != str(document.get(field, "")):
            raise ValueError(f"{document['doc_id']}: front matter {field!r} differs from manifest")

    body_start = frontmatter_end + 2  # 1-based line number immediately after closing delimiter
    body_lines = lines[frontmatter_end + 1 :]
    sections = []
    stack: list[tuple[int, str]] = []
    current: dict | None = None
    fenced = False
    fence_char = None

    def flush(end_line: int) -> None:
        nonlocal current
        if current is None:
            return
        content_lines = current.pop("_content_lines")
        content = "\n".join(content_lines).strip("\n")
        if not content.strip():
            current = None
            return
        nonblank_offsets = [i for i, line in enumerate(content_lines) if line.strip()]
        content_line_start = current["_body_start_line"] + nonblank_offsets[0]
        content_line_end = current["_body_start_line"] + nonblank_offsets[-1]
        features = markdown_features(content_lines)
        markers = marker_hits(content_lines, current["line_start"] + (1 if current["heading"] else 0))
        ordinal = len(sections) + 1
        section_id = f"{document['doc_id']}::sec{ordinal:04d}"
        raw_bytes = content.encode("utf-8")
        sections.append(
            {
                "schema_version": 1,
                "section_id": section_id,
                "doc_id": document["doc_id"],
                "game_id": document["game_id"],
                "game_name": document["game_name"],
                "title": document["title"],
                "doc_type": document["doc_type"],
                "source_url": document["source_url"],
                "source_name": document["source_name"],
                "source_tier": document["source_tier"],
                "rights_status": document["rights_status"],
                "edition": document.get("edition"),
                "expansion_id": document.get("expansion_id"),
                "edition_id": document.get("edition_id", document.get("edition")),
                "expansion_ids": document.get(
                    "expansion_ids",
                    [document["expansion_id"]] if document.get("expansion_id") else None,
                ),
                "language": document["language"],
                "section_index": ordinal,
                "heading": current["heading"],
                "heading_level": current["heading_level"],
                "heading_path": current["heading_path"],
                "section_type": current["section_type"],
                "line_start": current["line_start"],
                "line_end": max(current["line_start"], end_line),
                "content_line_start": content_line_start,
                "content_line_end": content_line_end,
                "markdown_features": features,
                "heuristic_rule_markers": markers,
                "content_hash": hashlib.sha256(raw_bytes).hexdigest(),
                "markdown_content": content,
            }
        )
        current = None

    for index, line in enumerate(body_lines):
        absolute_line = body_start + index
        fence = FENCE.match(line)
        is_heading = False
        if fence:
            marker = fence.group(1)[0]
            if not fenced:
                fenced, fence_char = True, marker
            elif marker == fence_char:
                fenced, fence_char = False, None
        elif not fenced:
            heading_match = HEADING.match(line)
            if heading_match:
                is_heading = True

        if is_heading:
            flush(absolute_line - 1)
            level = len(heading_match.group(1))
            heading = heading_match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, heading))
            current = {
                "heading": heading,
                "heading_level": level,
                "heading_path": [name for _depth, name in stack],
                "section_type": classify_section(heading, document["doc_type"]),
                "line_start": absolute_line,
                "_body_start_line": absolute_line + 1,
                "_content_lines": [],
            }
        else:
            if current is None:
                current = {
                    "heading": None,
                    "heading_level": 0,
                    "heading_path": [],
                    "section_type": classify_section(None, document["doc_type"]),
                    "line_start": absolute_line,
                    "_body_start_line": absolute_line,
                    "_content_lines": [],
                }
            current["_content_lines"].append(line)

    flush(body_start + len(body_lines) - 1)
    return sections


def main() -> int:
    repo_root = Path(__file__).resolve().parents[3]
    data_root = DATA_ROOT
    processed = PROCESSED_DATA_DIR
    report = json.loads((processed / "crawl_report.json").read_text(encoding="utf-8"))
    if report.get("output_dir") != "data":
        raise ValueError(f"Unexpected crawl output_dir: {report.get('output_dir')!r}")
    manifest = read_jsonl(MANIFEST_PATH)
    if len({item["doc_id"] for item in manifest}) != len(manifest):
        raise ValueError("Duplicate doc_id in active manifest")

    output = []
    counts = Counter()
    docs_without_sections = []
    for document in manifest:
        path = (data_root / document["file_path"]).resolve()
        if not path.is_relative_to(data_root.resolve()) or not path.is_file():
            raise ValueError(f"Missing or unsafe document path for {document['doc_id']}: {document['file_path']}")
        markdown = path.read_text(encoding="utf-8")
        sections = extract_document(markdown, document)
        if not sections:
            docs_without_sections.append(document["doc_id"])
        for section in sections:
            output.append(section)
            counts["type:" + section["section_type"]] += 1
            for feature in section["markdown_features"]:
                counts["feature:" + feature] += 1
            for marker in section["heuristic_rule_markers"]:
                counts["marker:" + marker["type"]] += 1

    out_path = STRUCTURED_SECTIONS_PATH
    payload = "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in output)
    atomic_write(out_path, payload.encode("utf-8"))
    summary = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "documents_processed": len(manifest),
        "sections_extracted": len(output),
        "documents_without_sections": docs_without_sections,
        "counts": dict(sorted(counts.items())),
        "heuristics_notice": "Condition, exception, and restriction markers are candidate text matches, not adjudicated game-rule semantics.",
        "output_file": "processed/structured_sections.jsonl",
    }
    atomic_write(
        STRUCTURE_REPORT_PATH,
        (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )
    print(f"documents={len(manifest)} sections={len(output)} output={out_path.relative_to(repo_root)}")
    print("section_types=" + json.dumps({k[5:]: v for k, v in counts.items() if k.startswith("type:")}, ensure_ascii=False, sort_keys=True))
    print("feature_counts=" + json.dumps({k[8:]: v for k, v in counts.items() if k.startswith("feature:")}, sort_keys=True))
    print("marker_counts=" + json.dumps({k[7:]: v for k, v in counts.items() if k.startswith("marker:")}, sort_keys=True))
    if docs_without_sections:
        print("documents_without_sections=" + ",".join(docs_without_sections))
    return 0


if __name__ == "__main__":
    main()
